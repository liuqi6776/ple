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

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".cache", "site-packages"}
REV_PAT = re.compile(r"(task\.md|readme\.md|rev[\s._-]*\d+|addend|supersed|correspond|email|comment|markup|rfi|submittal|final|issued|revision|\.eml$)", re.I)

files = []
snapshot = {}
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
            if len(files) < 260:
                files.append((fpath, size))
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

try:
    with open("/tmp/ple_baseline_snapshot.json", "w", encoding="utf-8") as sf:
        json.dump({"ts": baseline_ts, "roots": root_paths, "snapshot": snapshot}, sf)
except Exception:
    pass

py_pkgs = {}
for pkg in [
    "numpy", "scipy", "pandas", "sympy", "openpyxl", "docx", "fitz",
    "pdfplumber", "pypdf", "PIL", "matplotlib", "ezdxf", "ifcopenshell",
    "shapely", "trimesh", "networkx", "cvxpy", "pulp", "ortools", "pint",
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
  eml_index: list[dict[str, str]] = data.get("eml_index") or []
  py_pkgs: list[str] = data.get("py_pkgs") or []
  cli_tools: list[str] = data.get("cli_tools") or []

  lines = [
      "## Phase 0 Workspace Manifest (Auto-Discovered Before Turn 1)",
      f"- **Workdir**: `{data.get('workdir', session.workdir)}` | **Scanned Roots**: `{', '.join(data.get('roots') or [])}` | **Total Files**: `{total_files}`",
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
  if tool_hints:
    lines.append("- **Recommended Specialized Tools**: " + " ".join(tool_hints))
  if eml_index:
    lines.append(
        f"- **Email Correspondence Index (`.eml`, {len(eml_index)} indexed — check latest dates/directives!)**:"
    )
    for em in eml_index[:25]:
      lines.append(
          f"  - `{em['path']}` | Date: `{em['date']}` | From: `{em['from']}` | Subject: {em['subject']}"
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
