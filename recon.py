# Copyright 2026 PLE-Apex Contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Phase 0 zero-token deterministic workspace & toolchain reconnaissance.

Runs one fast read-only shell probe inside the task container before Turn 1 so
the model immediately sees:
  1. Complete categorized project tree (with revision/correspondence flags)
  2. Installed engineering libraries & CLI utilities in the task container
  3. Baseline filesystem snapshot saved to `/tmp/ple_baseline_snapshot.json`
     inside the task container (zero WebSocket overhead, never truncates on
     large multi-thousand-file worlds, zero `/app` or `/filesystem` pollution)
"""

from __future__ import annotations

import base64
import json
from typing import Any

import taskbridge

RECON_SCRIPT = r"""
import email, email.policy, json, os, re, shutil, time

workdir = os.getcwd()
raw_roots = []
for candidate in [workdir, "/app", "/filesystem"]:
    if os.path.isdir(candidate):
        real = os.path.realpath(candidate)
        raw_roots.append((real, candidate))

# Deduplicate nested roots (e.g. /app/files inside /app) so files are walked once
roots = []
for real, cand in sorted(raw_roots, key=lambda x: len(x[0])):
    if any(real == r_real or real.startswith(r_real.rstrip("/") + "/") for r_real, _ in roots):
        continue
    roots.append((real, cand))
root_paths = [cand for _, cand in roots]

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".cache", "site-packages", ".apps_data"}
REV_PAT = re.compile(r"(task\.md|readme\.md|rev[\s._-]*\d+|addend|supersed|correspond|email|comment|markup|rfi|submittal|final|issued|revision|\.eml$)", re.I)
SUPERSEDED_PAT = re.compile(r"(supersed|cancel+ed|obsolete|void(?:ed)?|archive[ds]?|do[\s._-]*not[\s._-]*use)", re.I)
CORPUS_EXTS = {".pdf", ".docx", ".doc", ".xlsx", ".xlsm", ".xls", ".csv", ".dxf", ".dwg", ".fcstd", ".eml", ".md", ".txt", ".json", ".yaml", ".yml", ".xml", ".html", ".htm", ".pptx", ".ifc", ".sec", ".cc", ".idf", ".inp", ".png", ".jpg", ".jpeg", ".gif", ".webp"}

files = []
snapshot = {}
active_corpus = []
superseded_files = []
scanned_pdfs = []
template_files = []
brief_files = []
seen_real = set()
ext_counts = {}
flagged_files = []
eml_index = []
baseline_ts = int(time.time())

for root in root_paths:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".ple"))
        for fname in sorted(filenames):
            if fname.startswith(".~lock"):
                continue
            fpath = os.path.join(dirpath, fname)
            try:
                rpath = os.path.realpath(fpath)
                if rpath in seen_real:
                    continue
                seen_real.add(rpath)
                st = os.lstat(fpath)
                size = st.st_size
                mtime = int(st.st_mtime)
            except OSError:
                continue
            snapshot[rpath] = [size, mtime]
            ext = os.path.splitext(fname)[1].lower() or "(noext)"
            ext_counts[ext] = ext_counts.get(ext, 0) + 1
            if len(files) < 360:
                files.append((fpath, size))
            norm_fp = fpath.replace("\\", "/").lower()
            if ("/templates/" in norm_fp or "/template/" in norm_fp) and ext in (".xlsx", ".xlsm", ".json", ".dxf", ".csv") and len(template_files) < 25:
                template_files.append(fpath)
            if re.match(r"^(?:task|instruction[s_a-z0-9-]*|readme)\.md$", fname, re.I) and "/output/" not in norm_fp and len(brief_files) < 12:
                brief_files.append(fpath)
            if ext in CORPUS_EXTS and "/output/" not in norm_fp and "/.helpers_cache/" not in norm_fp:
                if SUPERSEDED_PAT.search(fpath):
                    if len(superseded_files) < 100:
                        superseded_files.append(fpath)
                else:
                    if len(active_corpus) < 350:
                        active_corpus.append(fpath)
            if REV_PAT.search(fpath) and len(flagged_files) < 60:
                flagged_files.append(fpath)
            if ext == ".eml" and len(eml_index) < 35:
                try:
                    with open(fpath, "rb") as ef:
                        msg = email.message_from_binary_file(ef, policy=email.policy.default)
                    eml_index.append({
                        "path": fpath,
                        "date": str(msg.get("Date") or "")[:40],
                        "from": str(msg.get("From") or "")[:50],
                        "subject": str(msg.get("Subject") or "")[:90],
                    })
                except Exception:
                    pass

# Detect scanned / image-only PDFs up front (via fitz OR pdftotext fallback!) so neither text search nor text-only models miss them!
_fitz = None
try:
    import fitz as _fitz
except Exception:
    pass
_pdftotext = shutil.which("pdftotext")
_pdfinfo = shutil.which("pdfinfo")
for pdf_p in active_corpus[:80]:
    if not pdf_p.lower().endswith(".pdf") or len(scanned_pdfs) >= 25:
        continue
    try:
        if os.path.getsize(pdf_p) > 25 * 1024 * 1024:
            continue
        if _fitz is not None:
            doc = _fitz.open(pdf_p)
            n_pg = len(doc)
            chars = sum(len((doc[i].get_text("text") or "").strip()) for i in range(min(n_pg, 4)))
            doc.close()
            if n_pg > 0 and chars < 40:
                scanned_pdfs.append(f"{pdf_p} ({n_pg}p)")
        elif _pdftotext:
            import subprocess
            out = subprocess.run(
                [_pdftotext, "-f", "1", "-l", "4", pdf_p, "-"],
                capture_output=True, text=True, timeout=8,
            ).stdout or ""
            if len(out.strip()) < 40:
                n_pg_s = "?p"
                if _pdfinfo:
                    inf = subprocess.run([_pdfinfo, pdf_p], capture_output=True, text=True, timeout=5).stdout or ""
                    for ln in inf.splitlines():
                        if ln.lower().startswith("pages:"):
                            n_pg_s = f"{ln.split(':', 1)[1].strip()}p"
                            break
                scanned_pdfs.append(f"{pdf_p} ({n_pg_s})")
    except Exception:
        pass

corpus_dirs = {}
for cp in active_corpus:
    dname = os.path.dirname(cp) or "/"
    corpus_dirs[dname] = corpus_dirs.get(dname, 0) + 1


def _extract_json_tpl(obj, depth=0):
    if depth > 3 or not isinstance(obj, dict):
        return {}
    out = {}
    for k, v in obj.items():
        ks = str(k)
        if ks.startswith("<") or ks.startswith("_"):
            continue
        if isinstance(v, dict):
            has_dyn = any(str( ck ).startswith("<") for ck in v.keys())
            out[ks] = {"_kind": "dyn_dict" if has_dyn else "dict", "children": _extract_json_tpl(v, depth + 1)}
        elif isinstance(v, list):
            out[ks] = {"_kind": "list"}
        else:
            meta = {"_kind": "scalar"}
            if isinstance(v, str):
                vs = v.strip()
                if (vs.startswith("<") and vs.endswith(">")) or " or " in vs.lower():
                    meta["_placeholder"] = vs
            out[ks] = meta
    return out


template_schemas = {}
for tf in template_files:
    try:
        tbase = os.path.basename(tf)
        tstem, text = os.path.splitext(tbase)
        norm_key = re.sub(r"[\s._-]*template$", "", tstem, flags=re.I).lower() + text.lower()
        if text.lower() in (".xlsx", ".xlsm"):
            import openpyxl
            wb = openpyxl.load_workbook(tf, data_only=True, read_only=True)
            sh_map = {}
            for sn in wb.sheetnames:
                rows = list(wb[sn].iter_rows(values_only=True))
                r1 = [str(c).strip() for c in (rows[0] if rows else []) if c is not None and str(c).strip() != ""]
                c1_keys = []
                for rr in rows[1:35]:
                    if rr and rr[0] is not None:
                        v0 = str(rr[0]).strip()
                        tail_vals = list(rr[1:len(r1)]) + [None] * max(0, len(r1) - len(rr))
                        if (
                            v0
                            and len(r1) >= 2
                            and not v0.startswith(("<", "(", "["))
                            and not re.match(r"^(?:e\.?g\.?\b|example\b|sample\b|placeholder\b|tbd\b)", v0, re.I)
                            and any(x is None or str(x).strip() == "" for x in tail_vals)
                        ):
                            c1_keys.append(v0)
                sh_map[sn] = {"headers": r1, "col1_keys": c1_keys}
            wb.close()
            template_schemas[norm_key] = {"type": "xlsx", "path": tf, "sheets": sh_map}
        elif text.lower() == ".json":
            jobj = json.loads(open(tf, "r", encoding="utf-8").read())
            if isinstance(jobj, dict):
                template_schemas[norm_key] = {"type": "json", "path": tf, "schema": _extract_json_tpl(jobj)}
        elif text.lower() == ".dxf":
            import ezdxf
            ddoc = ezdxf.readfile(tf)
            lyrs = sorted({
                ly.dxf.name for ly in ddoc.layers
                if ly.dxf.name and ly.dxf.name.upper() not in ("0", "DEFPOINTS")
            })
            if lyrs:
                template_schemas[norm_key] = {"type": "dxf", "path": tf, "layers": lyrs}
    except Exception:
        pass

try:
    with open("/tmp/ple_baseline_snapshot.json", "w", encoding="utf-8") as sf:
        json.dump({
            "ts": baseline_ts,
            "roots": root_paths,
            "snapshot": snapshot,
            "active_corpus": active_corpus,
            "superseded_files": superseded_files,
            "scanned_pdfs": scanned_pdfs,
            "template_schemas": template_schemas,
        }, sf)
except Exception:
    pass

py_pkgs = {}
for pkg in [
    "numpy", "scipy", "pandas", "sympy", "openpyxl", "docx", "pptx", "fitz",
    "pdfplumber", "pypdf", "PIL", "matplotlib", "ezdxf", "ifcopenshell", "FreeCAD",
    "shapely", "trimesh", "networkx", "cvxpy", "pulp", "ortools", "pint", "bs4", "lxml", "yaml",
]:
    try:
        __import__(pkg)
        py_pkgs[pkg] = True
    except Exception:
        pass

cli_tools = {}
for tool in [
    "python3", "libreoffice", "soffice", "pdftoppm", "pdftotext", "pdfinfo",
    "gs", "zip", "unzip", "gcc", "g++", "gmsh", "octave", "openfoam",
    "freecadcmd", "freecad", "dwg2dxf", "dwgread", "odafileconverter", "openscad",
]:
    p = shutil.which(tool)
    if p:
        cli_tools[tool] = p

print(json.dumps({
    "workdir": workdir,
    "roots": root_paths,
    "baseline_ts": baseline_ts,
    "total_files": len(snapshot),
    "ext_counts": dict(sorted(ext_counts.items(), key=lambda kv: -kv[1])[:20]),
    "files": files,
    "active_corpus_count": len(active_corpus),
    "corpus_dirs": dict(sorted(corpus_dirs.items(), key=lambda kv: -kv[1])[:12]),
    "superseded_files": superseded_files,
    "scanned_pdfs": scanned_pdfs,
    "brief_files": brief_files,
    "template_schemas": template_schemas,
    "flagged_files": flagged_files,
    "eml_index": eml_index,
    "py_pkgs": sorted(py_pkgs.keys()),
    "cli_tools": sorted(cli_tools.keys()),
}, ensure_ascii=False))
"""


def _human_size(n: int) -> str:
  for unit in ("B", "KB", "MB", "GB"):
    if n < 1024 or unit == "GB":
      return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
    n /= 1024
  return f"{n:.1f}GB"


async def run_recon(
    session: taskbridge.Session, mcp_summary: str
) -> tuple[str, int, int]:
  """Runs read-only Phase 0 recon and writes `/tmp/ple_baseline_snapshot.json`.

  Returns:
    `(manifest_markdown, baseline_ts, total_file_count)`
  """
  b64 = base64.b64encode(RECON_SCRIPT.encode("utf-8")).decode("ascii")
  cmd = f"python3 -c 'import base64; exec(base64.b64decode(\"{b64}\").decode())'"
  try:
    res = await session.exec(cmd, timeout_sec=45)
  except (taskbridge.TaskError, Exception) as exc:
    await session.log(f"recon failed: {exc}")
    return "", 0, 0

  if res.get("exit_code") != 0 or not res.get("output"):
    await session.log(f"recon non-zero ({res.get('exit_code')})")
    return "", 0, 0

  try:
    raw = res["output"].strip()
    start = raw.find("{")
    data: dict[str, Any] = json.loads(raw[start:] if start >= 0 else raw)
  except ValueError as exc:
    await session.log(f"recon JSON parse error: {exc}")
    return "", 0, 0

  baseline_ts: int = int(data.get("baseline_ts") or 0)
  total_files: int = int(data.get("total_files") or 0)
  files: list[list[Any]] = data.get("files") or []
  ext_counts: dict[str, int] = data.get("ext_counts") or {}
  flagged: list[str] = data.get("flagged_files") or []
  superseded: list[str] = data.get("superseded_files") or []
  scanned_pdfs: list[str] = data.get("scanned_pdfs") or []
  brief_files: list[str] = data.get("brief_files") or []
  corpus_dirs: dict[str, int] = data.get("corpus_dirs") or {}
  active_corpus_count: int = int(data.get("active_corpus_count") or 0)
  template_schemas: dict[str, Any] = data.get("template_schemas") or {}
  eml_index: list[dict[str, str]] = data.get("eml_index") or []
  py_pkgs: list[str] = data.get("py_pkgs") or []
  cli_tools: list[str] = data.get("cli_tools") or []

  lines = [
      "## Phase 0 Workspace Manifest (Auto-Discovered Before Turn 1)",
      f"- **Workdir**: `{data.get('workdir', session.workdir)}` | **Scanned Roots**: `{', '.join(data.get('roots') or [])}` | **Total Files**: `{total_files}` | **Active Engineering Docs**: `{active_corpus_count}`",
  ]
  if ext_counts:
    ext_str = ", ".join(f"{k}:{v}" for k, v in ext_counts.items())
    lines.append(f"- **File Types**: {ext_str}")
  if py_pkgs:
    lines.append(f"- **Task Container Python Packages**: `{', '.join(py_pkgs)}`")
  if cli_tools:
    lines.append(f"- **Task Container CLI Tools**: `{', '.join(cli_tools)}`")
  if mcp_summary:
    lines.append(f"- **MCP Servers**: {mcp_summary}")
  tool_hints = []
  if ".ifc" in ext_counts or "ifcopenshell" in py_pkgs:
    tool_hints.append(
        "Use `inspect_ifc(path, clearance_mm=...)` to audit 3D world-coord Z-elevation bands, solid clashes, and stacked-MEP clearances."
    )
  if ".pdf" in ext_counts:
    tool_hints.append(
        "Use `search_documents(query)` + `inspect_pdf_vectors(path, page)` to extract exact `[x0,y0,x1,y1]` text/table/redline boxes before cropping with `inspect_pdf_pages`."
    )
  if ".dwg" in ext_counts:
    tool_hints.append(
        "For AutoCAD `.dwg` binaries, convert via `dwg2dxf`/`odafileconverter`/`dwgread` if installed in CLI tools, or cross-check companion plotted PDFs/DXFs."
    )
  if ".fcstd" in ext_counts or "freecadcmd" in cli_tools or "FreeCAD" in py_pkgs:
    tool_hints.append(
        "For FreeCAD `.FCStd` 3D models, run headless `freecadcmd` / `FreeCAD` Python scripts calling `doc.recompute()` before `doc.saveAs(...)` so BRep `.brp` shapes populate inside the `.FCStd` archive."
    )
  if tool_hints:
    lines.append("- **Recommended Specialized Tools**: " + " ".join(tool_hints))
  if brief_files:
    lines.append(
        "- **📋 Authoritative Workspace Brief(s) (READ ON TURN 1 FOR EXACT DELIVERABLE SCHEMA, HEADERS, LIVE-FORMULA & REGISTER RULES!)**: "
        + ", ".join(f"`{bp}`" for bp in brief_files[:8])
    )
  if eml_index:
    lines.append(
        f"- **Email Correspondence Index (`.eml`, {len(eml_index)} indexed — check latest dates/directives!)**:"
    )
    for em in eml_index[:25]:
      lines.append(
          f"  - `{em['path']}` | Date: `{em['date']}` | From: `{em['from']}` | Subject: {em['subject']}"
      )
  if superseded:
    lines.append(
        f"- **Superseded / Cancelled / Archive Paths ({len(superseded)} — DO NOT cite as active requirements!)**:"
    )
    for p in superseded[:20]:
      lines.append(f"  - `{p}`")
  if scanned_pdfs:
    lines.append(
        f"- **⚠️ Scanned / Image-Only PDFs ({len(scanned_pdfs)} — `pdftotext` returns empty; MUST inspect via `inspect_pdf_pages(..., ocr=True)` which provides offline OCR + visual frames!)**:"
    )
    for p in scanned_pdfs[:20]:
      lines.append(f"  - `{p}`")
  if template_schemas:
    lines.append(
        f"- **📐 Deliverable Template Schemas (`templates/`, {len(template_schemas)} detected — PRESERVE EXACT SHEET NAMES, LEADING COLUMN HEADERS, JSON KEYS & DXF LAYERS!)**:"
    )
    for tkey, tinfo in sorted(template_schemas.items())[:12]:
      ttype = tinfo.get("type")
      if ttype == "xlsx":
        sh_desc = "; ".join(
            f"`{sn}`({', '.join(sv.get('headers') or [])})"
            for sn, sv in list((tinfo.get("sheets") or {}).items())[:10]
        )
        lines.append(f"  - `{tinfo.get('path')}` -> target `{tkey}`: {sh_desc}")
      elif ttype == "json":
        jkeys = ", ".join(f"`{k}`" for k in list((tinfo.get("schema") or {}).keys())[:15])
        lines.append(f"  - `{tinfo.get('path')}` -> target `{tkey}` keys: {jkeys}")
      elif ttype == "dxf":
        lyrs = ", ".join(f"`{l}`" for l in (tinfo.get("layers") or [])[:15])
        lines.append(f"  - `{tinfo.get('path')}` -> target `{tkey}` layers: {lyrs}")
  if active_corpus_count >= 12 and corpus_dirs:
    dir_summary = ", ".join(f"`{d}` ({c} files)" for d, c in list(corpus_dirs.items())[:8])
    lines.append(
        f"- **⚡ Large Active Corpus (`{active_corpus_count}` active files across {dir_summary})**: "
        "**MANDATORY TURN-1 PARALLEL DISCOVERY** — call `delegate_subagents` on Turn 1 with 3–4 parallel read-only specialists partitioned across these folders (including `inspect_pdf_pages` on any scanned PDFs above!) so 100% of active documents, governing clauses, schedules, and revisions are extracted before writing solver code!"
    )
  if flagged:
    lines.append(
        "- **Revision / Correspondence / Review-Flagged Paths** (check timestamps & latest authority!):"
    )
    for p in flagged[:25]:
      lines.append(f"  - `{p}`")
  if files:
    lines.append(
        f"- **Workspace Files** (showing {len(files)} of {total_files}):"
    )
    for fpath, fsize in files[:160]:
      lines.append(f"  - `{fpath}` ({_human_size(int(fsize))})")
    if len(files) > 160:
      lines.append(
          f"  - ... ({total_files - 160} more files; inspect with `find` / `bash`)"
      )
  else:
    lines.append("- **Workspace Files**: (empty directory)")

  return "\n".join(lines), baseline_ts, total_files
