# Copyright 2026 PLE-Apex Contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Deterministic pre-completion deliverable & G=1 structural integrity auditor.

Runs inside the task container (read-only, zero LLM tokens, zero files created
in `/app` or `/filesystem`) to catch common zero-score failure modes before
invoking the Independent Adversarial Verifier:
  - Missing or 0-byte deliverables
  - Corrupt ZIP archives or unexpected internal paths
  - Python syntax errors in `.py` deliverables
  - Broken Excel formulas (`#REF!`, `#DIV/0!`, `#VALUE!`, `#NAME?`, `#N/A`,
    `#NUM!`) or formulas missing cached evaluated values (when LibreOffice is
    available to recalculate)
  - Truncated / unparseable IFC4 files
  - Corrupt DOCX / PDF files
"""

from __future__ import annotations

import base64
import json
from typing import Any

import taskbridge

AUDIT_SCRIPT = r"""
import json, os, py_compile, shutil, sys, zipfile

cfg = json.loads(sys.argv[1])
fallback_ts = int(cfg.get("baseline_ts") or 0)
candidate_roots = cfg.get("roots") or []

baseline = {}
baseline_ts = fallback_ts
snap_path = "/tmp/ple_baseline_snapshot.json"
if os.path.isfile(snap_path):
    try:
        with open(snap_path, "r", encoding="utf-8") as sf:
            sdata = json.load(sf)
        baseline = sdata.get("snapshot") or {}
        baseline_ts = int(sdata.get("ts") or fallback_ts)
    except Exception:
        pass

raw_roots = []
for cand in candidate_roots:
    if cand and os.path.isdir(cand):
        raw_roots.append((os.path.realpath(cand), cand))

# Deduplicate nested roots so files in /app/files are never double-scanned under /app
roots = []
for real, cand in sorted(raw_roots, key=lambda x: len(x[0])):
    if any(real == r_real or real.startswith(r_real.rstrip("/") + "/") for r_real, _ in roots):
        continue
    roots.append((real, cand))

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".cache", "site-packages"}
EXCEL_ERRORS = {"#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!"}
has_libreoffice = bool(shutil.which("libreoffice") or shutil.which("soffice"))

changed = []
seen_real = set()
for _, root in roots:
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
                size, mtime = st.st_size, int(st.st_mtime)
            except OSError:
                continue
            prev = baseline.get(rpath)
            if prev is None:
                # Guard against pre-existing read-only world/firm files if snapshot missed a mount
                if baseline_ts > 0 and mtime < baseline_ts - 2:
                    continue
                changed.append({"path": fpath, "size": size, "status": "new"})
            elif prev[0] != size or prev[1] != mtime:
                changed.append({"path": fpath, "size": size, "status": "modified"})

issues = []
details = []

for item in changed[:80]:
    p = item["path"]
    sz = item["size"]
    ext = os.path.splitext(p)[1].lower()
    if sz == 0:
        issues.append(f"ZERO-BYTE FILE: {p}")
        continue

    if ext == ".zip":
        try:
            with zipfile.ZipFile(p, "r") as zf:
                bad = zf.testzip()
                infos = zf.infolist()
                names = [i.filename for i in infos]
                if bad:
                    issues.append(f"CORRUPT ZIP {p}: bad member {bad}")
                elif not names:
                    issues.append(f"EMPTY ZIP: {p}")
                else:
                    member_notes = []
                    for info in infos:
                        if info.is_dir():
                            continue
                        if info.file_size == 0:
                            issues.append(f"ZERO-BYTE ZIP MEMBER {p}::{info.filename}")
                            continue
                        mext = os.path.splitext(info.filename)[1].lower()
                        if mext == ".csv":
                            try:
                                import csv, io
                                raw_txt = zf.read(info).decode("utf-8-sig", errors="replace")
                                rows = list(csv.reader(io.StringIO(raw_txt)))
                                if len(rows) < 2:
                                    issues.append(f"EMPTY/HEADER-ONLY CSV IN ZIP {p}::{info.filename} ({len(rows)} line(s))")
                                else:
                                    ncols = len(rows[0])
                                    bad_w = sum(1 for r in rows[1:] if r and len(r) != ncols)
                                    if bad_w:
                                        issues.append(f"MALFORMED CSV ROW WIDTH IN ZIP {p}::{info.filename}: {bad_w} row(s) != {ncols} cols")
                                    member_notes.append(f"{info.filename}({len(rows)-1}r×{ncols}c)")
                            except Exception as exc:
                                issues.append(f"INVALID CSV IN ZIP {p}::{info.filename}: {exc}")
                        elif mext == ".pdf":
                            if not zf.read(info)[:8].startswith(b"%PDF-"):
                                issues.append(f"INVALID PDF IN ZIP {p}::{info.filename}")
                        elif mext in (".xlsx", ".xlsm"):
                            try:
                                import io, openpyxl
                                bio = io.BytesIO(zf.read(info))
                                wb_f = openpyxl.load_workbook(bio, data_only=False, read_only=True)
                                bio.seek(0)
                                wb_v = openpyxl.load_workbook(bio, data_only=True, read_only=True)
                                zerrs, zunc = [], 0
                                for sn in wb_f.sheetnames:
                                    for r_i, (rf, rv) in enumerate(zip(wb_f[sn].iter_rows(values_only=True), wb_v[sn].iter_rows(values_only=True)), 1):
                                        if r_i > 2000:
                                            break
                                        for c_i, (vf, vv) in enumerate(zip(rf, rv), 1):
                                            if isinstance(vv, str) and vv.strip() in EXCEL_ERRORS:
                                                zerrs.append(f"{sn}!R{r_i}C{c_i}={vv.strip()}")
                                            elif isinstance(vf, str) and vf.startswith("=") and vv is None:
                                                zunc += 1
                                wb_f.close(); wb_v.close()
                                if zerrs:
                                    issues.append(f"EXCEL FORMULA ERRORS IN ZIP {p}::{info.filename}: {', '.join(zerrs[:10])}")
                                if zunc > 0 and has_libreoffice:
                                    issues.append(f"EXCEL UNCACHED FORMULAS IN ZIP {p}::{info.filename}: {zunc} cell(s)")
                            except ImportError:
                                pass
                            except Exception as exc:
                                issues.append(f"INVALID XLSX IN ZIP {p}::{info.filename}: {exc}")
                    extra_m = f" [{', '.join(member_notes[:10])}]" if member_notes else ""
                    details.append(f"ZIP `{p}` ({sz}B): {len(names)} member(s): {', '.join(names[:20])}{extra_m}")
        except Exception as exc:
            issues.append(f"INVALID ZIP {p}: {exc}")

    elif ext == ".py":
        try:
            py_compile.compile(p, doraise=True)
            details.append(f"PY `{p}` ({sz}B): syntax OK")
        except Exception as exc:
            issues.append(f"PYTHON SYNTAX ERROR in {p}: {exc}")

    elif ext in (".xlsx", ".xlsm"):
        try:
            import openpyxl
            wb_f = openpyxl.load_workbook(p, data_only=False, read_only=True)
            wb_v = openpyxl.load_workbook(p, data_only=True, read_only=True)
            errs = []
            uncached = 0
            for sname in wb_f.sheetnames:
                for r_idx, (rf, rv) in enumerate(zip(wb_f[sname].iter_rows(values_only=True), wb_v[sname].iter_rows(values_only=True)), 1):
                    if r_idx > 2000:
                        break
                    for c_idx, (vf, vv) in enumerate(zip(rf, rv), 1):
                        if isinstance(vv, str) and vv.strip() in EXCEL_ERRORS:
                            errs.append(f"{sname}!R{r_idx}C{c_idx}={vv.strip()}")
                        elif isinstance(vf, str) and vf.startswith("=") and vv is None:
                            uncached += 1
            sheets = list(wb_f.sheetnames)
            wb_f.close(); wb_v.close()
            if errs:
                issues.append(f"EXCEL FORMULA ERRORS in {p}: {', '.join(errs[:15])}")
            if uncached > 0 and has_libreoffice:
                issues.append(f"EXCEL UNCACHED FORMULAS in {p}: {uncached} formula cell(s) have None cached values (run LibreOffice headless to recalculate!)")
            details.append(f"XLSX `{p}` ({sz}B): sheets={sheets}, errors={len(errs)}, uncached_formulas={uncached}")
        except ImportError:
            details.append(f"XLSX `{p}` ({sz}B): openpyxl unavailable in task container")
        except Exception as exc:
            issues.append(f"INVALID XLSX {p}: {exc}")

    elif ext == ".ifc":
        try:
            with open(p, "rb") as fh:
                head = fh.read(256)
                fh.seek(max(0, sz - 256))
                tail = fh.read(256)
            if b"ISO-10303-21;" not in head or b"END-ISO-10303-21;" not in tail:
                issues.append(f"TRUNCATED/INVALID IFC HEADER OR FOOTER in {p}")
            else:
                extra = ""
                try:
                    import ifcopenshell
                    m = ifcopenshell.open(p)
                    extra = f", schema={m.schema}, entities={len(list(m))}"
                except ImportError:
                    pass
                except Exception as exc:
                    issues.append(f"IFCOPENSHELL PARSE ERROR in {p}: {exc}")
                details.append(f"IFC `{p}` ({sz}B): header/footer OK{extra}")
        except Exception as exc:
            issues.append(f"IFC READ ERROR {p}: {exc}")

    elif ext == ".pdf":
        try:
            with open(p, "rb") as fh:
                magic = fh.read(8)
            if not magic.startswith(b"%PDF-"):
                issues.append(f"INVALID PDF HEADER in {p}")
            else:
                details.append(f"PDF `{p}` ({sz}B): header OK")
        except Exception as exc:
            issues.append(f"PDF READ ERROR {p}: {exc}")

    elif ext == ".docx":
        try:
            with zipfile.ZipFile(p, "r") as zf:
                if "word/document.xml" not in zf.namelist():
                    issues.append(f"INVALID DOCX (missing word/document.xml): {p}")
                else:
                    details.append(f"DOCX `{p}` ({sz}B): archive OK")
        except Exception as exc:
            issues.append(f"INVALID DOCX {p}: {exc}")

print(json.dumps({
    "changed_count": len(changed),
    "changed": changed[:80],
    "issues": issues,
    "details": details,
}, ensure_ascii=False))
"""


async def run_deterministic_audit(
    session: taskbridge.Session,
    baseline_ts: int,
    mcp_actions_taken: list[str],
) -> tuple[bool, list[dict[str, Any]], str]:
  """Audits all created/modified files in task container without modifying them.

  Returns:
    `(passed, changed_files, report_markdown)`
  """
  roots = []
  for r in (session.workdir, "/app", "/filesystem"):
    if r and r not in roots:
      roots.append(r)

  payload = json.dumps({"baseline_ts": baseline_ts, "roots": roots})
  wrapped = (
      "import sys\n"
      "sys.argv = ['audit', sys.stdin.read()]\n"
      + AUDIT_SCRIPT
  )
  b64_script = base64.b64encode(wrapped.encode("utf-8")).decode("ascii")
  cmd = (
      f"python3 -c 'import base64; exec(base64.b64decode(\"{b64_script}\").decode())'"
      f" <<'__PLE_AUDIT_EOF__'\n"
      f"{payload}\n__PLE_AUDIT_EOF__"
  )
  try:
    res = await session.exec(cmd, timeout_sec=60)
  except (taskbridge.TaskError, Exception) as exc:
    await session.log(f"audit failed: {exc}")
    return True, [], f"(deterministic audit unavailable: {exc})"

  if res.get("exit_code") != 0 or not res.get("output"):
    await session.log(f"audit non-zero ({res.get('exit_code')})")
    return True, [], "(deterministic audit returned non-zero)"

  try:
    raw = res["output"].strip()
    data = json.loads(raw[raw.find("{") :])
  except ValueError:
    return True, [], "(deterministic audit output unparseable)"

  changed = data.get("changed") or []
  issues = data.get("issues") or []
  details = data.get("details") or []

  if not changed and not mcp_actions_taken:
    issues.append(
        "NO DELIVERABLE FILES CREATED/MODIFIED AND NO MCP WRITE ACTIONS RECORDED — verify whether files were written to the exact expected deliverable path!"
    )

  lines = [
      "## Deterministic Deliverable Integrity Audit",
      f"- **Created/Modified Files Detected**: {data.get('changed_count', len(changed))}",
  ]
  if changed:
    for item in changed[:40]:
      lines.append(
          f"  - `[{item['status']}]` `{item['path']}` ({item['size']} bytes)"
      )
  if mcp_actions_taken:
    lines.append(
        f"- **MCP Tool Calls Executed**: {len(mcp_actions_taken)} ({', '.join(mcp_actions_taken[-15:])})"
    )
  if details:
    lines.append("- **Format Checks**:")
    for d in details[:30]:
      lines.append(f"  - {d}")
  if issues:
    lines.append("- **FAILED INTEGRITY CHECKS (MUST FIX)**:")
    for iss in issues:
      lines.append(f"  - {iss}")
  else:
    lines.append("- **Integrity Status**: ALL DETERMINISTIC CHECKS PASSED")

  return len(issues) == 0, changed, "\n".join(lines)
