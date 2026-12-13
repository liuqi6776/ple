# Copyright 2026 PLE-Apex Contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Deterministic pre-completion deliverable & G=1 structural integrity auditor.

Runs inside the task container. A declared IFC generator gets a temporary
working directory and a fresh output path. The checks run before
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
import re
import uuid
import posixpath
import zlib

from ifc_spatial import SPATIAL_CHECKS
from schedule_checks import SCHEDULE_CHECKS
from typing import Any

import taskbridge

_WRITE_PATH_RE = re.compile(
    r"(?:write|save|deliver|place|put|store|package|export|output)[^.\n]{0,80}?"
    r"((?:/filesystem|/app)/[A-Za-z0-9_.\-/]+\.(?:zip|docx|xlsx|xlsm|pptx|pdf|ifc|dxf|fcstd|json|csv|md|html|htm|yaml|yml|xml|py|txt))",
    re.I,
)
_INPUT_PATH_HINTS = ("/project/", "/library/", "/standards/", "/templates/", "template", "/archive/", "/superseded/")


def extract_expected_deliverables(instruction: str, workdir: str = '') -> list[str]:
  """Resolve explicit outputs, including a named script relative to the task root."""
  if not instruction:
    return []
  found: list[str] = []
  seen: set[str] = set()
  for m in _WRITE_PATH_RE.finditer(instruction):
    path = m.group(1).rstrip(".,;:)`'\"")
    low = path.lower()
    if any(h in low for h in _INPUT_PATH_HINTS):
      continue
    if path not in seen:
      seen.add(path)
      found.append(path)
  if isinstance(workdir, str) and workdir.startswith("/") and workdir != "/":
    # Anchor at the instruction, never at a filename in a source or optional example.
    relative = re.compile(
        r"\b(?:script|generator|program|submit|deliver|write|provide|save|return)"
        r"(?:\s+(?:as|at|in|to|named|called|the|file|one|your|a|python|script)){0,6}"
        r"\s+[\x60'\x22]?(?:\./)?((?:output|out|deliverables)/[\w./-]+\.py)\b", re.I)
    for m in relative.finditer(instruction):
      before = instruction[max(0,m.start()-80):m.start()].split("\n")[-1].split(". ")[-1]
      if re.search(r"\b(?:optional(?:ly)?|may|example|default|do not|don't|never|instead of|e\.g)\b", before, re.I):
        continue
      if ".." in m[1].split("/"):
        continue
      path = posixpath.normpath(posixpath.join(workdir, m[1]))
      if path not in seen:
        seen.add(path)
        found.append(path)
  return found[:10]


def _ifc_contract(instruction, expected_paths):
  """Only run the named deliverable when the brief specifies an IFC output argument."""
  scripts = [p for p in expected_paths if p.lower().endswith(".py")]
  if len(scripts) != 1:
    return {}
  text = " ".join(instruction.replace(chr(96), "").split())
  target = re.search(
      r"\b(?:writ(?:e|es|ing)|export(?:s|ing)?|sav(?:e|es|ing)|produc(?:e|es|ing))\b"
      r"[^.;]{0,60}?\bIFC(?:[24][a-z0-9_]*)?\b[^.;]{0,60}?"
      r"(?:\bto|\bat|\bvia|\busing)\s+(?:(?:the|path|specified|by|in|its|argument|given|as)\s+)*"
      r"(sys\.argv\[\s*1\s*\]|--output\b|-o\b|first (?:positional |command.line )?argument\b)",
      text, re.I)
  if not target:
    return {}
  flag = target[1] if target[1] in ("--output", "-o") else ""
  limits = {float(x) for x in re.findall(
      r"\b(?:overlap(?:s|ping)?|penetration|clash(?:es)?)[^.;]{0,52}?"
      r"(?:>|more than|greater than|exceeding)\s*(\d{1,4}(?:\.\d+)?)\s*mm\b", text, re.I)}
  return {"script": scripts[0], "flag": flag,
          "tolerance_mm": next(iter(limits)) if len(limits) == 1 else 2.0}



def _delivery_issue(instruction, expected_paths, confirmed_writes, answer):
  """Assess an empty workspace delta without treating reads as side effects."""
  # A requested file still matters in a mixed file + app + answer task.
  requested = re.sub(
      r"\b(?:do not|don't|never|no need to)\s+(?:create|write|send|save|modify|attach)\b[^.\n]*",
      "", instruction, flags=re.I,
  )
  file_required = expected_paths or re.search(
      r"\b(?:create|write|deliver|save|provide|submit|export|attach|modify|update|return)"
      r"\b[^.\n]{0,100}(?:\b(?:files?|workbook|spreadsheet|pdf|zip|docx|xlsx|csv|dxf|ifc)\b"
      r"|/(?:app|filesystem)/|\.(?:docx|pdf|zip|xlsx|json|csv|ifc|dxf|md)\b)", requested, re.I,
  )
  if file_required:
    return "NO DELIVERABLE FILES CREATED/MODIFIED. Verify the required files at the requested paths."
  if confirmed_writes:
    return ""
  text_requested = re.search(
      r"\b(?:final (?:answer|response|message|reply)|(?:answer|reply|respond) (?:only|in|with|directly)"
      r"|(?:no|without) (?:output |additional )?files?\b|text[- ]only)\b", instruction, re.I,
  )
  app_required = re.search(
      r"\b(?:send|post|schedule|publish|upload|file a|create (?:a |an )?(?:draft|ticket|event|record))\b",
      requested, re.I,
  )
  if text_requested and not app_required and isinstance(answer, str) and answer.strip():
    return ""
  return "NO DELIVERABLE FILES CREATED/MODIFIED AND NO CONFIRMED MCP WRITES. Verify the requested delivery."


AUDIT_SCRIPT = r"""
import csv, glob, io, json, math, os, re, shutil, subprocess, sys, tempfile, xml.etree.ElementTree as ET, zipfile

cfg = json.loads(sys.argv[1])
fallback_ts = int(cfg.get("baseline_ts") or 0)
candidate_roots = cfg.get("roots") or []
expected_paths = cfg.get("expected_paths") or []
read_tokens = set(str(x).lower() for x in (cfg.get("read_files") or []) if x)
has_8num_rule = bool(cfg.get("has_8num_rule", False))
no_row_cap = bool(cfg.get("no_row_cap", False))
require_live_formulas = bool(cfg.get("require_live_formulas", False))
allow_uncached_formulas = bool(cfg.get("allow_uncached_formulas", False))

baseline = {}
baseline_ts = fallback_ts
active_corpus = []
template_schemas = dict(cfg.get("template_schemas") or {})
snap_path = "/tmp/ple_baseline_snapshot.json"
if os.path.isfile(snap_path):
    try:
        with open(snap_path, "r", encoding="utf-8") as sf:
            sdata = json.load(sf)
        baseline = sdata.get("snapshot") or {}
        baseline_ts = int(sdata.get("ts") or fallback_ts)
        active_corpus = sdata.get("active_corpus") or []
        if not template_schemas:
            template_schemas = sdata.get("template_schemas") or {}
    except Exception:
        pass


def _norm_tpl_key(label):
    bname = os.path.basename(str(label).split("::")[-1])
    stem, ext = os.path.splitext(bname)
    return re.sub(r"[\s._-]*template$", "", stem, flags=re.I).lower() + ext.lower()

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

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".cache", "site-packages", ".apps_data", ".helpers_cache"}
EXCEL_ERRORS = {"#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!"}
FATAL_PLACEHOLDERS = {"tbd", "tba", "to be determined", "to be advised", "nan", "inf", "-inf", "+inf", "xxx", "<fill in>", "<placeholder>"}
has_libreoffice = bool(shutil.which("libreoffice") or shutil.which("soffice"))

# Also check any workspace task.md for explicit 8-number, row-cap, or live-formula rules!
for _, _rdir in roots:
    for _dp, _dns, _fns in os.walk(_rdir):
        _dns[:] = [d for d in _dns if d not in SKIP_DIRS and not d.startswith(".ple")]
        for _fn in _fns:
            if _fn.lower() == "task.md" and "/output/" not in _dp.replace("\\", "/").lower():
                try:
                    _tmd = open(os.path.join(_dp, _fn), "r", encoding="utf-8", errors="ignore").read(60000)
                    if re.search(r"(?:at\s+most|more\s+than)\s+(?:eight|8)\s+numbers", _tmd, re.I):
                        has_8num_rule = True
                    if re.search(r"no\s+(?:required|minimum\s+or\s+maximum)\s+number\s+of.*rows", _tmd, re.I):
                        no_row_cap = True
                    if re.search(r"(?:must\s+be\s+(?:a\s+)?formulas?|###\s*live\s+formulas)", _tmd, re.I):
                        require_live_formulas = True
                    if re.search(r"(?:without\s+cached\s+values\s+is\s+acceptable|evaluates\s+the\s+formulas\s+itself)", _tmd, re.I):
                        allow_uncached_formulas = True
                except Exception:
                    pass


def _to_float(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return None if (math.isnan(v) or math.isinf(v)) else float(v)
    s = str(v).strip().replace(",", "")
    m = re.match(r"^[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?$", s)
    return float(s) if m else None


def _audit_tabular_physics_and_placeholders(raw_headers, data_rows, label, check_placeholders=True):
    t_errs = []
    if not raw_headers or not data_rows:
        return t_errs
    hnorm = [re.sub(r"[^a-z0-9]+", "_", str(h or "").strip().lower()).strip("_") for h in raw_headers]

    if check_placeholders:
        bad_ph = []
        for idx_r, row in enumerate(data_rows[:600], 2):
            for c_i, val in enumerate(row[:len(raw_headers)]):
                if val is None or isinstance(val, bool):
                    continue
                if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
                    bad_ph.append(f"R{idx_r}C{c_i+1}=NaN/Inf")
                else:
                    sv = str(val).strip()
                    if sv.lower() in FATAL_PLACEHOLDERS:
                        bad_ph.append(f"R{idx_r}C{c_i+1}=`{sv}`")
                if len(bad_ph) >= 8:
                    break
            if len(bad_ph) >= 8:
                break
        if bad_ph:
            t_errs.append(
                f"FATAL PLACEHOLDER / NaN / Inf VALUE(S) in {label} ({', '.join(bad_ph[:6])}): cells reading `TBD`, `TBA`, `NaN`, `Inf`, `XXX`, or `<fill in>` can zero the entire package — replace with valid computed numbers or `NONE`/`N/A`/blank where non-applicable!"
            )

    # 1. Consecutive polyline segment continuity (`route` + `seg_no`)
    if "route" in hnorm and "seg_no" in hnorm:
        rt_i = hnorm.index("route")
        sg_i = hnorm.index("seg_no")
        id_i = hnorm.index("item_id") if "item_id" in hnorm else (hnorm.index("circuit_id") if "circuit_id" in hnorm else -1)
        by_item = {}
        for row in data_rows:
            if max(rt_i, sg_i) >= len(row):
                continue
            sg_v = _to_float(row[sg_i])
            rt_s = str(row[rt_i] or "").strip()
            if sg_v is None or ";" not in rt_s:
                continue
            pts = []
            for tok in rt_s.split(";"):
                xy = [p.strip() for p in tok.strip().split(",")]
                if len(xy) >= 2:
                    px, py = _to_float(xy[0]), _to_float(xy[1])
                    if px is not None and py is not None:
                        pts.append((px, py))
            if len(pts) >= 2:
                ikey = str(row[id_i]).strip() if (id_i >= 0 and id_i < len(row) and row[id_i] is not None) else "route"
                by_item.setdefault(ikey, []).append((int(round(sg_v)), pts[0], pts[-1]))
        gaps = []
        for ikey, segs in sorted(by_item.items()):
            segs.sort(key=lambda x: x[0])
            for i in range(len(segs) - 1):
                s1, _, e1 = segs[i]
                s2, b2, _ = segs[i + 1]
                if s2 == s1 + 1 and math.hypot(e1[0] - b2[0], e1[1] - b2[1]) > 0.05:
                    gaps.append(f"{ikey} seg {s1} end {e1} != seg {s2} start {b2}")
        if gaps:
            t_errs.append(
                f"DISCONNECTED ROUTE POLYLINE SEGMENT GAP(S) in {label}: {'; '.join(gaps[:5])} — consecutive segments of an item MUST share exact endpoint coordinates!"
            )

    # 2. Identical `chord_force` vs `collector_force` cloning check
    chord_c = next((i for i, h in enumerate(hnorm) if "chord" in h and "force" in h), -1)
    coll_c = next((i for i, h in enumerate(hnorm) if "collector" in h and "force" in h), -1)
    if chord_c >= 0 and coll_c >= 0:
        tot_cc = same_cc = 0
        for row in data_rows:
            if max(chord_c, coll_c) >= len(row):
                continue
            v1, v2 = _to_float(row[chord_c]), _to_float(row[coll_c])
            if v1 is not None and v2 is not None and (abs(v1) > 1e-6 or abs(v2) > 1e-6):
                tot_cc += 1
                if abs(v1 - v2) <= 1e-5:
                    same_cc += 1
        if tot_cc >= 3 and same_cc / tot_cc >= 0.75:
            t_errs.append(
                f"SUSPICIOUS IDENTICAL CHORD vs COLLECTOR FORCES in {label} ({same_cc}/{tot_cc} rows have `chord_force == collector_force`): perimeter chord tension (`M_max / B`) and interior frame-line collector drag force (integrated diaphragm shear minus frame reaction along the line) follow distinct mechanics — compute each independently!"
            )

    # 3. Directional `band_from` -> `band_to` outward-normal check
    face_c = hnorm.index("face") if "face" in hnorm else -1
    bfrom_c = next((i for i, h in enumerate(hnorm) if h.startswith("band_from")), -1)
    bto_c = next((i for i, h in enumerate(hnorm) if h.startswith("band_to")), -1)
    if face_c >= 0 and bfrom_c >= 0 and bto_c >= 0:
        by_f = {}
        for row in data_rows:
            if max(face_c, bfrom_c, bto_c) >= len(row):
                continue
            fc = str(row[face_c] or "").strip().upper()[:1]
            vf, vt = _to_float(row[bfrom_c]), _to_float(row[bto_c])
            if fc in ("N", "S", "E", "W") and vf is not None and vt is not None and abs(vt - vf) > 1e-4:
                by_f.setdefault(fc, []).append((vf, vt))
        ew_sorted = ("E" in by_f and "W" in by_f and all(vt > vf for vf, vt in by_f["E"] + by_f["W"]))
        ns_sorted = ("N" in by_f and "S" in by_f and all(vt > vf for vf, vt in by_f["N"] + by_f["S"]))
        if ew_sorted or ns_sorted:
            t_errs.append(
                f"SORTED [MIN, MAX] INSTEAD OF DIRECTIONAL FACE->OUTWARD BAND COORDINATES in {label}: opposing faces (`E`/`W` or `N`/`S`) both have `band_from < band_to`! `band_from` MUST be the coordinate AT the face and `band_to` the coordinate running OUTWARDS normal to that face (so `-x` West or `-y` South outward coordinates decrease from `band_from` to `band_to`)!"
            )

    # 4. Multi-stage bypassed vs unbypassed hydraulic copy-paste check
    stg_c = hnorm.index("stage") if "stage" in hnorm else -1
    flw_c = next((i for i, h in enumerate(hnorm) if h in ("flow_gpm", "flow")), -1)
    hd_c = next((i for i, h in enumerate(hnorm) if h.startswith("required_head")), -1)
    prt_c = hnorm.index("protection") if "protection" in hnorm else -1
    cid_c = hnorm.index("circuit_id") if "circuit_id" in hnorm else (hnorm.index("circuit") if "circuit" in hnorm else -1)
    if stg_c >= 0 and flw_c >= 0 and hd_c >= 0 and prt_c >= 0 and cid_c >= 0:
        flush_ref = {}
        for row in data_rows:
            if max(stg_c, flw_c, hd_c, prt_c, cid_c) >= len(row):
                continue
            stg = str(row[stg_c] or "").strip().upper()
            prt = str(row[prt_c] or "").strip().lower()
            flw, hd = _to_float(row[flw_c]), _to_float(row[hd_c])
            cid = str(row[cid_c] or "").strip()
            if stg in ("INITIAL_FLUSH", "FLUSH") and flw is not None and hd is not None:
                if "bypass" in prt and not re.search(r"\b(?:no|without|zero)\s+bypass", prt):
                    flush_ref[cid] = (flw, hd)
        bad_hyd = []
        for row in data_rows:
            if max(stg_c, flw_c, hd_c, prt_c, cid_c) >= len(row):
                continue
            stg = str(row[stg_c] or "").strip().upper()
            prt = str(row[prt_c] or "").strip().lower()
            flw, hd = _to_float(row[flw_c]), _to_float(row[hd_c])
            cid = str(row[cid_c] or "").strip()
            if stg in ("PASSIVATE", "FINAL_FILL") and cid in flush_ref and flw is not None and hd is not None:
                if "bypass" in prt and re.search(r"removed|reinstated|returned|in\s+(?:the\s+)?(?:flow\s+)?path", prt):
                    f0, h0 = flush_ref[cid]
                    if abs(flw - f0) < 1e-3 and abs(hd - h0) < 1e-3:
                        bad_hyd.append(f"{cid}:{stg}(flow={flw},head={hd} identical to bypassed flush)")
        if bad_hyd:
            t_errs.append(
                f"BYPASS-REMOVED HYDRAULIC CONTRADICTION in {label} ({', '.join(bad_hyd[:5])}): row text states bypass spools are removed / equipment is in the flow path, yet numeric `flow_gpm` and `required_head_ft` were copy-pasted unchanged from bypassed `INITIAL_FLUSH` — recompute the pump-system operating point with equipment pressure drops in series!"
            )

    return t_errs


""" + SPATIAL_CHECKS + SCHEDULE_CHECKS + r"""

def _inspect_model(path, label, tolerance=2.0):
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        head = fh.read(256)
        fh.seek(max(0, size - 256))
        tail = fh.read(256)
    if b"ISO-10303-21;" not in head or b"END-ISO-10303-21;" not in tail:
        return "invalid IFC envelope", [f"TRUNCATED/INVALID IFC HEADER OR FOOTER in {label}"]
    note, errors = _check_ifc_geometry(path, tolerance)
    if note.startswith("INCOMPLETE:"):
        incomplete.append(f"{label}: {note[:450]}")
    return note, [msg.replace(str(path), label) for msg in errors]


def _exercise_ifc_generator(path, source, spec):
    # Only a changed, explicitly requested program under the task root is eligible.
    # No discovery via --help: a positional writer could create a file named --help.
    if os.path.islink(path) or not os.path.isfile(path):
        return "", [f"Expected a regular generator script: {path}"]
    with tempfile.TemporaryDirectory(prefix="ple_ifc_check_") as scratch:
        script = os.path.join(scratch, os.path.basename(path))
        target = os.path.join(scratch, "proof.ifc")
        with open(script, "xb") as fh:
            fh.write(source)
        command = [sys.executable, "-I", "-B", script]
        if spec.get("flag") in ("--output", "-o"):
            command.append(spec["flag"])
        command.append(target)
        # Restrict relative outputs to scratch and do not pass the host's environment.
        # The task sandbox is the execution boundary, not Python isolated mode.
        env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "LANG", "LD_LIBRARY_PATH") if k in os.environ}
        env.update(HOME=scratch, TMPDIR=scratch, TMP=scratch, TEMP=scratch, OPENBLAS_NUM_THREADS="1")
        with tempfile.TemporaryFile() as log:
            try:
                run = subprocess.run(command, cwd=scratch, env=env, stdin=subprocess.DEVNULL,
                                     stdout=log, stderr=subprocess.STDOUT, timeout=35)
            except subprocess.TimeoutExpired:
                incomplete.append(f"{path}: generator exceeded the 35s audit budget; check runtime independently")
                return "IFC runtime unverified", []
            if run.returncode:
                log.seek(max(0, log.tell()-600))
                tail = log.read(600).decode("utf-8", "replace").strip()
                if "ModuleNotFoundError:" in tail and "ifcopenshell" in tail.split("ModuleNotFoundError:")[-1]:
                    incomplete.append(f"{path}: IFC dependency unavailable in audit interpreter")
                    return "IFC execution unverified", []
                return "", [f"IFC GENERATOR SCRIPT FAILED ({path}): rc={run.returncode} {tail}"]
        if os.path.islink(target) or not os.path.isfile(target) or not os.path.getsize(target):
            return "", [f"IFC GENERATOR DID NOT WRITE A NONEMPTY FILE at the supplied output argument: {path}"]
        note, errs = _inspect_model(target, path, spec.get("tolerance_mm", 2.0))
        return "fresh CLI output | " + note, errs


def _audit_xlsx(source, label):
    # Universal Excel formula, cached-value, and compliance-register structural audit.
    try:
        import openpyxl
    except ImportError:
        return f"XLSX `{label}`: openpyxl unavailable", []
    errs = []
    try:
        if isinstance(source, (bytes, bytearray)):
            bio1 = io.BytesIO(source)
            bio2 = io.BytesIO(source)
            wb_f = openpyxl.load_workbook(bio1, data_only=False, read_only=True)
            wb_v = openpyxl.load_workbook(bio2, data_only=True, read_only=True)
        else:
            wb_f = openpyxl.load_workbook(source, data_only=False, read_only=True)
            wb_v = openpyxl.load_workbook(source, data_only=True, read_only=True)
    except Exception as exc:
        return "", [f"INVALID XLSX {label}: {exc}"]

    formula_errs = []
    formula_cnt = 0
    uncached = 0
    reg_notes = []
    sheets = list(wb_f.sheetnames)
    is_reg_file = "register" in os.path.basename(str(label).split("::")[-1]).lower()
    tpl = template_schemas.get(_norm_tpl_key(label))
    tpl_sheets = (tpl.get("sheets") or {}) if (tpl and tpl.get("type") == "xlsx") else {}
    if tpl_sheets:
        sheets_low_map = {s.strip().lower(): s for s in sheets}
        missing_sh = [ts for ts in tpl_sheets if ts.strip().lower() not in sheets_low_map]
        if missing_sh:
            errs.append(
                f"MISSING TEMPLATE WORKSHEET(S) in {label}: missing {missing_sh} required by `{tpl.get('path')}`!"
            )

    for sn in sheets:
        ws_f = wb_f[sn]
        ws_v = wb_v[sn]
        headers = None
        raw_headers = []
        sn_low = sn.strip().lower()
        tpl_sh_info = None
        for tsn, tsv in tpl_sheets.items():
            if tsn.strip().lower() == sn_low:
                tpl_sh_info = tsv
                break
        tpl_col1_low = {str(k).strip().lower() for k in ((tpl_sh_info or {}).get("col1_keys") or [])}
        seen_col1_low = set()
        check_reg = False
        doc_col = clause_col = val_col = -1
        reg_rows = 0
        data_row_cnt = 0
        distinct_docs = set()
        blank_doc = []
        blank_clause = []
        superseded_rows = []
        over8_rows = []
        over3_cl_rows = []
        total_pollution_rows = []
        prose_footer_rows = []
        stacked_subtable_rows = []
        sheet_data_rows = []
        saw_blank_after_data = False
        is_freeform_sheet = (
            tpl_sh_info is None
            and sn_low in ("basis", "notes", "summary", "readme", "instructions", "findings", "cover", "toc", "overview", "calc", "calcs", "calculations", "analysis")
        )

        for r_i, (rf, rv) in enumerate(zip(ws_f.iter_rows(values_only=True), ws_v.iter_rows(values_only=True)), 1):
            if r_i > 2000:
                break
            if r_i == 1:
                raw_headers = [str(x).strip() if x is not None else "" for x in rv]
                headers = [h.lower() for h in raw_headers]
                if tpl_sh_info and tpl_sh_info.get("headers"):
                    req_h = list(tpl_sh_info["headers"])
                    req_norm = [re.sub(r"\s+", " ", h.strip().lower()) for h in req_h]
                    act_nonempty = [h for h in raw_headers if h]
                    act_norm = [re.sub(r"\s+", " ", h.strip().lower()) for h in act_nonempty]
                    if len(req_norm) >= 2 and act_norm[:len(req_norm)] != req_norm:
                        errs.append(
                            f"TEMPLATE COLUMN HEADER MISMATCH in {label}::{sn}: template `{tpl.get('path')}` requires leading columns {req_h}, got {act_nonempty[:len(req_h)]} — preserve exact template column names and order!"
                        )
                if (
                    ("document" in headers and "clause" in headers)
                    and not any(k in sn_low for k in ("instruction", "note", "reject", "exclud", "finding"))
                ):
                    check_reg = True
                    doc_col = headers.index("document")
                    clause_col = headers.index("clause")
                    if "value" in headers:
                        val_col = headers.index("value")
            for c_i, (vf, vv) in enumerate(zip(rf, rv), 1):
                if isinstance(vv, str) and vv.strip() in EXCEL_ERRORS:
                    formula_errs.append(f"{sn}!R{r_i}C{c_i}={vv.strip()}")
                elif isinstance(vf, str) and vf.startswith("="):
                    formula_cnt += 1
                    if vv is None:
                        uncached += 1
            if r_i > 1 and r_i <= 800:
                non_empty = [str(x).strip() for x in rv if x is not None and str(x).strip() != ""]
                if not non_empty:
                    if data_row_cnt >= 2:
                        saw_blank_after_data = True
                    continue
                data_row_cnt += 1
                sheet_data_rows.append(rv)
                c0_str = str(rv[0]).strip() if rv and rv[0] is not None else ""
                if c0_str:
                    seen_col1_low.add(c0_str.lower())
                if check_reg:
                    reg_rows += 1
                    dval = str(rv[doc_col]).strip() if doc_col < len(rv) and rv[doc_col] is not None else ""
                    cval = str(rv[clause_col]).strip() if clause_col < len(rv) and rv[clause_col] is not None else ""
                    vval = str(rv[val_col]).strip() if val_col >= 0 and val_col < len(rv) and rv[val_col] is not None else ""
                    if not dval:
                        blank_doc.append(r_i)
                    else:
                        distinct_docs.add(dval)
                        if re.search(r"\b(?:superseded|cancel+ed|obsolete|adjacent\s+parcel|other\s+building|for\s+information)\b", dval, re.I) or re.search(r"\b(?:not\s+the\s+basis|not\s+used\s+as|excluded\s+from\s+basis)\b", vval, re.I):
                            superseded_rows.append(f"R{r_i}:{dval[:40]}")
                    if not cval:
                        blank_clause.append(r_i)
                    else:
                        cl_parts = [p for p in re.split(r"[,;&]+", cval) if p.strip()]
                        if len(cl_parts) > 3:
                            over3_cl_rows.append(r_i)
                    row_txt = " ".join(non_empty)
                    if len(re.findall(r"\d+(?:\.\d+)?", row_txt)) > 8:
                        over8_rows.append(r_i)
                elif not is_freeform_sheet:
                    n_hdrs = len([h for h in (headers or []) if h])
                    if n_hdrs >= 3:
                        if saw_blank_after_data and len(non_empty) >= 2:
                            stacked_subtable_rows.append(f"R{r_i}:`{(c0_str or non_empty[0])[:35]}`")
                        if c0_str:
                            blank_mid = sum(1 for x in rv[1:n_hdrs] if x is None or str(x).strip() == "")
                            if "total" not in tpl_col1_low and (
                                re.match(r"^\s*(?:total(?:\s+|$)|grand\s+total|subtotal|whole[\s_-]*building)\b", c0_str, re.I)
                                or (
                                    n_hdrs >= 4
                                    and blank_mid >= max(2, n_hdrs - 2)
                                    and re.search(r"\b(?:total|subtotal|whole[\s_-]*building|installed\s+cost)\b", c0_str, re.I)
                                )
                            ):
                                total_pollution_rows.append(f"R{r_i}:`{c0_str[:40]}`")
                            elif len(c0_str) > 90 and blank_mid == (n_hdrs - 1):
                                prose_footer_rows.append(f"R{r_i}:`{c0_str[:45]}...`")

        if tpl_sh_info and tpl_sh_info.get("col1_keys"):
            miss_k = [k for k in tpl_sh_info["col1_keys"] if k.strip().lower() not in seen_col1_low]
            if miss_k:
                errs.append(
                    f"MISSING TEMPLATE ROW KEY(S) in {label}::{sn}: missing {miss_k[:10]} required by `{tpl.get('path')}`!"
                )

        if not check_reg and data_row_cnt >= 2:
            if total_pollution_rows:
                errs.append(
                    f"SUMMARY/TOTAL ROW POLLUTION in {label}::{sn} ({', '.join(total_pollution_rows[:4])}): structured one-record-per-item sheets (Cost, BOM, Photometric, schedules) are summed/iterated programmatically across ALL rows — remove summary/TOTAL rows so sums are not doubled!"
                )
            if stacked_subtable_rows:
                errs.append(
                    f"STACKED SUB-TABLE / POST-BLANK ROWS IN STRUCTURED SHEET {label}::{sn} ({', '.join(stacked_subtable_rows[:4])}): keep strictly ONE contiguous rectangular table per structured worksheet (move secondary schedules or breakdowns to separate extra sheets or `design_basis.md`, NEVER stack multiple tables below blank rows in a data sheet!)"
                )
            if prose_footer_rows:
                errs.append(
                    f"PROSE FOOTNOTE ROW IN STRUCTURED TABLE {label}::{sn} ({', '.join(prose_footer_rows[:4])}): move narrative notes to `design_basis.md` or a `NOTE` column instead of appending blank-column prose rows!"
                )
            errs.extend(
                _audit_tabular_physics_and_placeholders(
                    raw_headers,
                    sheet_data_rows,
                    f"{label}::{sn}",
                    check_placeholders=(not is_freeform_sheet),
                )
            )

        if check_reg:
            if blank_doc:
                errs.append(f"BLANK DOCUMENT CELL(S) in register {label}::{sn}: rows {blank_doc[:10]}")
            if blank_clause:
                errs.append(f"BLANK CLAUSE CELL(S) in register {label}::{sn}: rows {blank_clause[:10]}")
            if superseded_rows:
                errs.append(
                    f"SUPERSEDED OR NON-GOVERNING DOCUMENT IN REGISTER {label}::{sn}: {', '.join(superseded_rows[:8])} — Register must list ONLY active governing requirements applied (put rejected/superseded exclusions in `design_basis.md` or `Findings`, NEVER in `Register`!)"
                )
            if not no_row_cap and is_reg_file and reg_rows > 150:
                errs.append(
                    f"REGISTER EXCEEDS 150-ROW READER CAP in {label}::{sn} ({reg_rows} rows): graders read at most the first 150 rows, silently truncating rows 151+! Consolidate sub-clauses (up to 3 clauses/row) and place ALL hard governing criteria first so total rows <= 145!"
                )
            rn = f"reg[{sn}]:rows={reg_rows},docs={len(distinct_docs)}"
            if has_8num_rule and over8_rows:
                errs.append(
                    f"REGISTER EXCEEDS <=8 NUMBERS PER ROW RULE in {label}::{sn}: {len(over8_rows)} row(s) exceed 8 numeric tokens (rows {over8_rows[:12]}) — shorten numeric prose so EVERY row has <= 8 numbers!"
                )
            if has_8num_rule and over3_cl_rows:
                errs.append(
                    f"REGISTER EXCEEDS <=3 CLAUSES PER ROW RULE in {label}::{sn}: {len(over3_cl_rows)} row(s) cite >3 clauses (rows {over3_cl_rows[:12]})!"
                )
            if is_reg_file and reg_rows < 20:
                rn += ",WARN_sparse_register"
            reg_notes.append(rn)

    wb_f.close()
    wb_v.close()
    if formula_errs:
        errs.append(f"EXCEL FORMULA ERRORS in {label}: {', '.join(formula_errs[:12])}")
    if require_live_formulas and not is_reg_file and len(sheets) >= 3 and formula_cnt == 0:
        errs.append(
            f"MISSING REQUIRED LIVE EXCEL FORMULAS in {label}: task brief explicitly requires live `=` Excel formulas (e.g. `SUM`, `SUMIFS`, `IF`, markup/rate roll-ups) — write live `=` formulas referencing source cells rather than static hardcoded numbers!"
        )
    if uncached > 0:
        if has_libreoffice:
            errs.append(
                f"EXCEL UNCACHED FORMULAS in {label}: {uncached} formula cell(s) have None cached values (recalculate via `libreoffice --headless --convert-to xlsx` so BOTH live formulas and cached values populate!)"
            )
        elif not (allow_uncached_formulas or require_live_formulas):
            errs.append(
                f"EXCEL UNCACHED FORMULAS in {label}: {uncached} formula cell(s) have None cached values (write evaluated numeric values or recalculate workbook so `data_only=True` never reads None!)"
            )
    extra_r = (" | " + "; ".join(reg_notes)) if reg_notes else ""
    note = f"{os.path.basename(label)}(sheets={len(sheets)},formulas={formula_cnt},errs={len(formula_errs)},unc={uncached}{extra_r})"
    return note, errs


def _audit_docx_bytes(raw_bytes, label, multi_doc=False):
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as dzf:
            if "word/document.xml" not in dzf.namelist():
                return "", [f"INVALID DOCX {label} (missing word/document.xml)"]
            xml_bytes = dzf.read("word/document.xml")
        root_el = ET.fromstring(xml_bytes)
        w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        texts = [el.text for el in root_el.iter(f"{w_ns}t") if el.text]
        words = len(" ".join(texts).split())
        tables = sum(1 for _ in root_el.iter(f"{w_ns}tbl"))
        warn = ",WARN_thin_memo" if (multi_doc and words < 2200) else ""
        return f"{os.path.basename(label)}(docx:{words}w,{tables}tbl{warn})", []
    except Exception as exc:
        return "", [f"INVALID DOCX {label}: {exc}"]


def _audit_dxf(raw_bytes, label):
    try:
        import ezdxf
    except ImportError:
        return f"{os.path.basename(label)}(dxf_ezdxf_na)", []
    try:
        txt = raw_bytes.decode("utf-8", errors="replace")
        doc = ezdxf.read(io.StringIO(txt))
        msp = doc.modelspace()
        ents = list(msp)
        ent_layers = sorted({e.dxf.layer for e in ents if hasattr(e, "dxf") and e.dxf.hasattr("layer")})
        all_layers_up = {ly.dxf.name.upper() for ly in doc.layers if ly.dxf.name} | {l.upper() for l in ent_layers}
        if not ents:
            return "", [f"EMPTY DXF MODELSPACE (0 entities) in {label}"]
        d_errs = []
        tpl = template_schemas.get(_norm_tpl_key(label))
        if tpl and tpl.get("type") == "dxf" and tpl.get("layers"):
            miss_ly = [ly for ly in tpl["layers"] if ly.upper() not in all_layers_up]
            if miss_ly:
                d_errs.append(
                    f"MISSING TEMPLATE DXF LAYER(S) in {label}: missing {miss_ly} required by `{tpl.get('path')}`!"
                )
        return f"{os.path.basename(label)}(dxf:{len(ents)}ents,{len(ent_layers)}layers)", d_errs
    except Exception as exc:
        return "", [f"INVALID DXF {label}: {exc}"]


def _audit_fcstd(raw_bytes, label):
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as fzf:
            fnames = fzf.namelist()
            if "Document.xml" not in fnames:
                return "", [f"INVALID FREECAD .FCStd {label} (missing Document.xml)"]
            dxml = ET.fromstring(fzf.read("Document.xml"))
            objs = list(dxml.findall(".//Objects/Object"))
            brp_cnt = sum(
                1 for i in fzf.infolist()
                if i.filename.lower().endswith((".brp", ".brep")) and i.file_size > 0
            )
        if not objs:
            return "", [f"EMPTY FREECAD .FCStd {label} (0 objects in Document.xml)"]
        if brp_cnt == 0:
            return "", [
                f"EMPTY FREECAD GEOMETRY in {label} ({len(objs)} object(s) in Document.xml, 0 non-empty .brp BRep shapes — call `doc.recompute()` before saving!)"
            ]
        return f"{os.path.basename(str(label).split('::')[-1])}(fcstd:{len(objs)}objs,{brp_cnt}brp)", []
    except Exception as exc:
        return "", [f"INVALID FREECAD .FCStd {label}: {exc}"]


def _audit_json_bytes(raw_bytes, label):
    try:
        obj = json.loads(raw_bytes.decode("utf-8-sig", errors="replace"))
    except Exception as exc:
        err_tag = "INVALID JSON IN ZIP" if "::" in str(label) else "INVALID JSON"
        return "", [f"{err_tag} {label}: {exc}"]
    j_errs = []
    tpl = template_schemas.get(_norm_tpl_key(label))
    if tpl and tpl.get("type") == "json" and isinstance(obj, dict):
        def _chk_j(schema_node, cur_obj, prefix=""):
            if not isinstance(schema_node, dict) or not isinstance(cur_obj, dict):
                return
            for k, meta in schema_node.items():
                kp = f"{prefix}.{k}" if prefix else k
                if k not in cur_obj:
                    j_errs.append(f"missing key `{kp}`")
                    continue
                val = cur_obj[k]
                kind = meta.get("_kind")
                ph = meta.get("_placeholder")
                if val is None:
                    j_errs.append(f"null value at `{kp}`")
                elif isinstance(val, str) and (
                    (val.strip().startswith("<") and val.strip().endswith(">"))
                    or (ph and val.strip().lower() == ph.lower())
                ):
                    j_errs.append(f"unedited placeholder `{val[:35]}` at `{kp}`")
                elif kind == "dyn_dict":
                    if not isinstance(val, dict) or not val:
                        j_errs.append(f"empty dict at `{kp}`")
                    elif any(str(dk).startswith("<") for dk in val.keys()):
                        j_errs.append(f"unedited placeholder key in `{kp}`")
                elif kind == "dict" and isinstance(val, dict):
                    _chk_j(meta.get("children") or {}, val, kp)
        _chk_j(tpl.get("schema") or {}, obj)
        if j_errs:
            return "", [
                f"TEMPLATE JSON SCHEMA MISMATCH in {label} vs `{tpl.get('path')}`: {', '.join(j_errs[:10])} — populate EVERY required template key!"
            ]
    return f"{os.path.basename(str(label).split('::')[-1])}(json:ok)", []


def _audit_pdf(raw_bytes, label):
    if not raw_bytes[:8].startswith(b"%PDF-"):
        return "", [f"INVALID PDF HEADER in {label}"]
    try:
        import pymupdf
        doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
        n_pg = len(doc)
        if n_pg == 0:
            doc.close()
            return "", [f"EMPTY PDF (0 pages) in {label}"]
        r0 = doc[0].rect
        w_in, h_in = round(r0.width / 72.0, 2), round(r0.height / 72.0, 2)
        doc.close()
        return f"{os.path.basename(label)}(pdf:{n_pg}p,{w_in}x{h_in}in)", []
    except ImportError:
        return f"{os.path.basename(label)}(pdf:hdr_ok)", []
    except Exception as exc:
        return "", [f"CORRUPT PDF {label}: {exc}"]


def _audit_md_json_blocks(raw_bytes, label):
    txt = raw_bytes.decode("utf-8", errors="replace")
    blocks = re.findall(r"```json\s*\n(.*?)```", txt, flags=re.S | re.I)
    errs = []
    for idx, blk in enumerate(blocks, 1):
        try:
            json.loads(blk)
        except Exception as exc:
            errs.append(f"INVALID FENCED JSON BLOCK #{idx} in {label}: {exc}")
    words = len(txt.split())
    jnote = f",json_blocks={len(blocks)}" if blocks else ""
    return f"{os.path.basename(label)}(md:{words}w{jnote})", errs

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
incomplete = []
ifc_spec = cfg.get("ifc_contract") or {}
script_target = ifc_spec.get("script")
def _matches_script(path):
    return (script_target and script_target in expected_paths
            and os.path.realpath(path) == os.path.realpath(script_target))

if script_target and os.path.isfile(script_target) and not any(_matches_script(v["path"]) for v in changed):
    issues.append(f"REQUIRED GENERATOR UNCHANGED: {script_target}. Check for an unmodified starter script.")

for ep in expected_paths:
    if not os.path.isfile(ep):
        issues.append(f"MISSING REQUIRED DELIVERABLE PATH: {ep} (explicitly requested by prompt — create/package this exact file!)")
    elif os.path.getsize(ep) == 0:
        issues.append(f"ZERO-BYTE REQUIRED DELIVERABLE PATH: {ep}")

for item in changed:
    p_norm = item["path"].replace("\\", "/")
    for dup_r in ("/filesystem/filesystem/", "/app/app/"):
        if p_norm.startswith(dup_r):
            root_seg = dup_r.strip("/").split("/")[0]
            fixed_p = f"/{root_seg}/{p_norm[len(dup_r):]}"
            issues.append(
                f"DOUBLE-ROOT PATH TRAP DETECTED: `{item['path']}` was written under a duplicated workdir prefix — write/move it to `{fixed_p}` so the grader finds it!"
            )

for item in changed:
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
                    sched_errors, member_notes = _audit_schedules(zf)
                    issues.extend(f"{p}: {e}" for e in sched_errors)
                    if any("reconciliation incomplete" in n for n in member_notes):
                        details.append(f"Advisory for {p}: {member_notes[0]}")
                    for info in infos:
                        if info.is_dir():
                            continue
                        low_fn = info.filename.lower()
                        if "__macosx/" in low_fn or low_fn.endswith(".ds_store") or low_fn.endswith("thumbs.db"):
                            issues.append(f"STRAY OS JUNK IN ZIP {p}::{info.filename}")
                            continue
                        if info.file_size == 0:
                            issues.append(f"ZERO-BYTE ZIP MEMBER {p}::{info.filename}")
                            continue
                        mext = os.path.splitext(info.filename)[1].lower()
                        mlabel = f"{p}::{info.filename}"
                        raw_b = zf.read(info)
                        if mext == ".csv":
                            try:
                                raw_txt = raw_b.decode("utf-8-sig", errors="replace")
                                rows = list(csv.reader(io.StringIO(raw_txt)))
                                if len(rows) < 2:
                                    issues.append(f"EMPTY/HEADER-ONLY CSV IN ZIP {mlabel} ({len(rows)} line(s))")
                                else:
                                    ncols = len(rows[0])
                                    bad_w = sum(1 for r in rows[1:] if r and len(r) != ncols)
                                    if bad_w:
                                        issues.append(f"MALFORMED CSV ROW WIDTH IN ZIP {mlabel}: {bad_w} row(s) != {ncols} cols")
                                    is_csv_reg = "register" in info.filename.lower()
                                    issues.extend(
                                        _audit_tabular_physics_and_placeholders(
                                            rows[0],
                                            rows[1:],
                                            mlabel,
                                            check_placeholders=(not is_csv_reg),
                                        )
                                    )
                                    member_notes.append(f"{info.filename}({len(rows)-1}r×{ncols}c)")
                            except Exception as exc:
                                issues.append(f"INVALID CSV IN ZIP {mlabel}: {exc}")
                        elif mext == ".pdf":
                            pnote, perrs = _audit_pdf(raw_b, mlabel)
                            issues.extend(perrs)
                            if pnote:
                                member_notes.append(pnote)
                        elif mext in (".xlsx", ".xlsm"):
                            xnote, xerrs = _audit_xlsx(raw_b, mlabel)
                            issues.extend(xerrs)
                            if xnote:
                                member_notes.append(xnote)
                        elif mext == ".dxf":
                            dnote, derrs = _audit_dxf(raw_b, mlabel)
                            issues.extend(derrs)
                            if dnote:
                                member_notes.append(dnote)
                        elif mext == ".fcstd":
                            fnote, ferrs = _audit_fcstd(raw_b, mlabel)
                            issues.extend(ferrs)
                            if fnote:
                                member_notes.append(fnote)
                        elif mext == ".json":
                            jnote, jerrs = _audit_json_bytes(raw_b, mlabel)
                            issues.extend(jerrs)
                            if jnote:
                                member_notes.append(jnote)
                        elif mext == ".md":
                            mnote, merrs = _audit_md_json_blocks(raw_b, mlabel)
                            issues.extend(merrs)
                            if mnote:
                                member_notes.append(mnote)
                        elif mext == ".docx":
                            dnote, derrs = _audit_docx_bytes(raw_b, mlabel, multi_doc=False)
                            issues.extend(derrs)
                            if dnote:
                                member_notes.append(dnote)
                        elif mext == ".ifc":
                            tdir = tempfile.mkdtemp(prefix="ple_audit_zip_ifc_")
                            try:
                                tifc = os.path.join(tdir, os.path.basename(info.filename))
                                with open(tifc, "wb") as fh:
                                    fh.write(raw_b)
                                inote, ierrs = _inspect_model(tifc, mlabel)
                                issues.extend(ierrs)
                                member_notes.append(f"{info.filename}({inote})")
                            finally:
                                shutil.rmtree(tdir, ignore_errors=True)
                    extra_m = f" [{'; '.join(member_notes[:16])}]" if member_notes else ""
                    details.append(f"ZIP `{p}` ({sz}B): {len(names)} member(s): {', '.join(names[:20])}{extra_m}")
        except Exception as exc:
            issues.append(f"INVALID ZIP {p}: {exc}")

    elif ext == ".py":
        try:
            with open(p, "rb") as fh:
                source = fh.read()
            compile(source, p, "exec")
        except (SyntaxError, ValueError, OverflowError) as exc:
            issues.append(f"PYTHON SYNTAX ERROR in {p}: {exc}")
            continue
        except OSError as exc:
            issues.append(f"PYTHON SOURCE READ ERROR in {p}: {exc}")
            continue
        extra = ""
        if _matches_script(p):
            try:
                note, errors = _exercise_ifc_generator(p, source, ifc_spec)
                issues.extend(errors)
                extra = f" | {note}" if note else ""
            except Exception as exc:
                incomplete.append(f"{p}: IFC execution check unavailable: {str(exc)[:200]}")
        elif b"ifcopenshell" in source:
            extra = " | no declared IFC output CLI matched; manually verify a fresh build"
        details.append(f"PY {p} ({sz}B): syntax OK{extra}")

    elif ext in (".xlsx", ".xlsm"):
        xnote, xerrs = _audit_xlsx(p, p)
        issues.extend(xerrs)
        if xnote:
            details.append(f"XLSX `{p}` ({sz}B): {xnote}")

    elif ext == ".ifc":
        try:
            ifc_note, ifc_errs = _inspect_model(p, p)
            issues.extend(ifc_errs)
            details.append(f"IFC {p} ({sz}B): {ifc_note}")
        except Exception as exc:
            issues.append(f"IFC READ ERROR {p}: {exc}")

    elif ext == ".pdf":
        try:
            with open(p, "rb") as fh:
                raw_b = fh.read()
            pnote, perrs = _audit_pdf(raw_b, p)
            issues.extend(perrs)
            if pnote:
                details.append(f"PDF `{p}` ({sz}B): {pnote}")
        except Exception as exc:
            issues.append(f"PDF READ ERROR {p}: {exc}")

    elif ext == ".dxf":
        try:
            with open(p, "rb") as fh:
                raw_b = fh.read()
            dnote, derrs = _audit_dxf(raw_b, p)
            issues.extend(derrs)
            if dnote:
                details.append(f"DXF `{p}` ({sz}B): {dnote}")
        except Exception as exc:
            issues.append(f"DXF READ ERROR {p}: {exc}")

    elif ext == ".json":
        try:
            with open(p, "rb") as fh:
                raw_b = fh.read()
            jnote, jerrs = _audit_json_bytes(raw_b, p)
            issues.extend(jerrs)
            if jnote:
                details.append(f"JSON `{p}` ({sz}B): {jnote}")
        except Exception as exc:
            issues.append(f"INVALID JSON {p}: {exc}")

    elif ext == ".md":
        try:
            with open(p, "rb") as fh:
                raw_b = fh.read()
            mnote, merrs = _audit_md_json_blocks(raw_b, p)
            issues.extend(merrs)
            if mnote:
                details.append(f"MD `{p}` ({sz}B): {mnote}")
        except Exception as exc:
            issues.append(f"MD READ ERROR {p}: {exc}")

    elif ext == ".docx":
        try:
            with open(p, "rb") as fh:
                raw_b = fh.read()
            dnote, derrs = _audit_docx_bytes(raw_b, p, multi_doc=(len(active_corpus) >= 5))
            issues.extend(derrs)
            if dnote:
                details.append(f"DOCX `{p}` ({sz}B): {dnote}")
        except Exception as exc:
            issues.append(f"INVALID DOCX {p}: {exc}")

    elif ext == ".fcstd":
        try:
            with open(p, "rb") as fh:
                raw_b = fh.read()
            fnote, ferrs = _audit_fcstd(raw_b, p)
            issues.extend(ferrs)
            if fnote:
                details.append(f"FCSTD `{p}` ({sz}B): {fnote}")
        except Exception as exc:
            issues.append(f"FCSTD READ ERROR {p}: {exc}")

# Stale deliverable detection: flag if a generator/builder script in /tmp/ple_work/
# was modified AFTER the primary deliverable file without re-running it.
READONLY_SCRIPT_PAT = re.compile(r"(audit|verify|check|inspect|scan|test|parse|extract|explore|read)", re.I)
WRITE_SCRIPT_PAT = re.compile(r"(ZipFile|zipfile|\.save\(|saveAs\(|saveCopy\(|FreeCAD|to_csv|to_excel|json\.dump|Document\(|ifcopenshell|ezdxf\.new|submission\.zip|write_text|open\([^)]*['\"]w)", re.I)
gen_scripts = []
ple_work_files = []
if os.path.isdir("/tmp/ple_work"):
    for sp in sorted(glob.glob("/tmp/ple_work/*.py")):
        ple_work_files.append(os.path.basename(sp))
        try:
            st = os.stat(sp)
            if st.st_mtime < baseline_ts:
                continue
            bn = os.path.basename(sp)
            src_head = open(sp, "r", encoding="utf-8", errors="ignore").read(40000)
            if not READONLY_SCRIPT_PAT.search(bn) and WRITE_SCRIPT_PAT.search(src_head):
                gen_scripts.append((sp, st.st_mtime, bn))
        except Exception:
            pass

deliverable_exts = {".zip", ".xlsx", ".xlsm", ".docx", ".pdf", ".ifc", ".dxf", ".fcstd", ".csv", ".json", ".md", ".pptx"}
primary_delivs = [
    item for item in changed
    if os.path.splitext(item["path"])[1].lower() in deliverable_exts
    and "/.apps_data/" not in item["path"]
    and "/.helpers_cache/" not in item["path"]
]
if primary_delivs and gen_scripts:
    newest_deliv_mtime = 0.0
    newest_deliv_path = ""
    for item in primary_delivs:
        try:
            mt = os.stat(item["path"]).st_mtime
            if mt > newest_deliv_mtime:
                newest_deliv_mtime = mt
                newest_deliv_path = item["path"]
        except OSError:
            pass
    if newest_deliv_mtime > 0:
        stale_hits = [
            f"{bn} (+{int(mt - newest_deliv_mtime)}s newer)"
            for _, mt, bn in gen_scripts
            if mt > newest_deliv_mtime + 5.0
        ]
        if stale_hits:
            issues.append(
                f"STALE DELIVERABLE `{newest_deliv_path}`: generator script(s) {', '.join(stale_hits[:5])} were modified AFTER the deliverable was last written — re-run generator and repackage!"
            )

# Count only successful opens. A filename in a script or search hit proves nothing.
unread_corpus = []
if active_corpus:
    for cpath in active_corpus:
        if cpath.lower() in read_tokens:
            continue
        unread_corpus.append(cpath)

print(json.dumps({
    "changed_count": len(changed),
    "incomplete": incomplete,
    "changed": changed,
    "issues": issues,
    "details": details,
    "active_corpus_count": len(active_corpus),
    "unread_corpus": unread_corpus[:25],
    "unread_corpus_count": len(unread_corpus),
    "ple_work_scripts": ple_work_files[:20],
}, ensure_ascii=False))
"""


async def run_deterministic_audit(
    session: taskbridge.Session,
    baseline_ts: int,
    mcp_actions_taken: list[str],
    read_files: list[str] | set[str] | None = None,
    *,
    confirmed_mcp_writes: list[str] | tuple[str, ...] = (),
    final_answer: str | None = None,
) -> tuple[bool | None, list[dict[str, Any]], str]:
  """Audit changed files and test an explicitly specified IFC generator in scratch.

  Returns:
    `(passed, changed_files, report_markdown)`. None means no valid audit was observed.
  """
  roots = []
  for r in (session.workdir, "/app", "/filesystem"):
    if r and r != "/" and r not in roots:
      roots.append(r)

  instr_txt = getattr(session, "instruction", "") or ""
  expected_paths = extract_expected_deliverables(instr_txt, session.workdir)
  has_8num_rule = bool(
      re.search(r"(?:at\s+most|more\s+than)\s+(?:eight|8)\s+numbers", instr_txt, re.I)
  )
  no_row_cap = bool(
      re.search(r"no\s+(?:required|minimum\s+or\s+maximum)\s+number\s+of.*rows", instr_txt, re.I)
  )
  require_live_formulas = bool(
      re.search(r"(?:must\s+be\s+(?:a\s+)?formulas?|###\s*live\s+formulas)", instr_txt, re.I)
  )
  allow_uncached_formulas = bool(
      re.search(r"(?:without\s+cached\s+values\s+is\s+acceptable|evaluates\s+the\s+formulas\s+itself)", instr_txt, re.I)
  )
  payload = json.dumps({
      "baseline_ts": baseline_ts,
      "roots": roots,
      "expected_paths": expected_paths,
      "ifc_contract": _ifc_contract(instr_txt, expected_paths),
      "read_files": sorted(set(read_files or []))[:400],
      "has_8num_rule": has_8num_rule,
      "no_row_cap": no_row_cap,
      "require_live_formulas": require_live_formulas,
      "allow_uncached_formulas": allow_uncached_formulas,
  })
  wrapped = (
      "import sys\n"
      "sys.argv = ['audit', sys.stdin.read()]\n"
      + AUDIT_SCRIPT
  )
  b64_script = base64.b64encode(zlib.compress(wrapped.encode("utf-8"))).decode("ascii")
  cmd = (
      f"python3 -c 'import base64,zlib; exec(zlib.decompress(base64.b64decode(\"{b64_script}\")).decode())'"
      f" <<'__PLE_AUDIT_EOF__'\n"
      f"{payload}\n__PLE_AUDIT_EOF__"
  )
  for attempt in range(2):
    try:
      res = await session.exec(cmd, timeout_sec=60)
      if res.get("exit_code") != 0 or res.get("truncated") or res.get("timed_out"):
        raise ValueError(f"audit exit code {res.get('exit_code')}")
      raw = res.get("output") or ""
      data = json.loads(raw[raw.index("{"):])
      if not isinstance(data, dict) or not all(
          isinstance(data.get(k), list) for k in ("changed", "issues", "details")
      ):
        raise ValueError("incomplete audit report")
      if any(not isinstance(f, dict) or not {"status", "path", "size"} <= f.keys()
             for f in data["changed"]):
        raise ValueError("invalid file record in audit report")
      if data.get("changed_count", len(data["changed"])) != len(data["changed"]):
        raise ValueError("not all deliverables were audited")
      break
    except taskbridge.Cancelled:
      raise
    except Exception as exc:
      reason = f"(deterministic audit unavailable: {exc})"
      await session.log(f"audit attempt {attempt + 1}: {reason}")
      left = session.time_left()
      if attempt == 1 or (left is not None and left < 120):
        return None, [], reason

  changed = data.get("changed") or []
  issues = data.get("issues") or []
  details = data.get("details") or []

  if not changed:
    delivery_issue = _delivery_issue(
        instr_txt, expected_paths, confirmed_mcp_writes,
        final_answer if final_answer is not None else getattr(session, "final_message", ""),
    )
    if delivery_issue:
      issues.append(delivery_issue)

  lines = [
      "## Deterministic Deliverable Integrity Audit",
      f"- **Created/Modified Files Detected**: {data.get('changed_count', len(changed))}",
  ]
  if changed:
    for item in changed[:40]:
      lines.append(
          f"  - `[{item['status']}]` `{item['path']}` ({item['size']} bytes)"
      )
  if mcp_actions_taken or getattr(session, "mcp_servers", []):
    lines.append(
        f"- **MCP calls**: {len(mcp_actions_taken)}. Confirmed writes: {len(confirmed_mcp_writes)}."
        " Check any required app actions separately against the requested target and state."
        " Read back before considering a retry. Do not repeat writes just to obtain a receipt."
    )
  if details:
    lines.append("- **Format Checks**:")
    for d in details[:30]:
      lines.append(f"  - {d}")
  active_cnt = int(data.get("active_corpus_count") or 0)
  unread_list = data.get("unread_corpus") or []
  unread_cnt = int(data.get("unread_corpus_count") or 0)
  if active_cnt > 0 and read_files is not None:
    covered = max(0, active_cnt - unread_cnt)
    lines.append(
        f"- **Active Corpus Coverage**: `{covered}/{active_cnt}` active project files opened successfully"
    )
    if unread_list:
      lines.append(
          f"  - **UNREAD ACTIVE SOURCE FILES ({unread_cnt} — check for missed constraints, addenda, RFIs, or deadlines!)**: "
          + ", ".join(f"`{u}`" for u in unread_list[:15])
      )
  pw_scripts = data.get("ple_work_scripts") or []
  if pw_scripts:
    lines.append(f"- **Worker Scripts (`/tmp/ple_work/`)**: {', '.join(f'`{s}`' for s in pw_scripts[:12])}")
  incomplete = data.get("incomplete") or []
  if incomplete:
    lines.append("- **Partial audit**. Independently verify the following items before approval.")
    lines.extend(f"  - {item}" for item in incomplete[:10])
    if not issues:
      return None, changed, "\n".join(lines)
  if issues:
    lines.append("- **FAILED INTEGRITY CHECKS (MUST FIX)**:")
    for iss in issues:
      lines.append(f"  - {iss}")
  else:
    lines.append("- **Integrity Status**: all completed mandatory checks passed. Review any advisory or unverified items above.")

  return len(issues) == 0, changed, "\n".join(lines)


# Two slots per session. An incomplete write or lost acknowledgement only affects
# the inactive slot. The active slot and trusted manifest digest stay in the host.
_CHECKPOINT_SCRIPT = r"""
from contextlib import ExitStack
from pathlib import Path
import hashlib, json, os, shutil, sys, tempfile, zipfile

cfg = json.load(sys.stdin)
roots = [Path(r) for r in cfg["roots"] if r and Path(r).parent != Path(r)]
work = Path("/tmp/ple_work")
store = Path("/tmp/ple_snapshots")
store.mkdir(mode=0o700, exist_ok=True)
if store.resolve() != store:
    raise ValueError("snapshot directory redirected")
slot = store / (cfg["slot"] + ".zip")
limit = 250 * 1024 * 1024

def checked(path, script=False):
    p = Path(path)
    allowed = (p.parent == work and p.suffix == ".py") if script else any(r in p.parents for r in roots)
    if not allowed or not p.is_absolute() or p.resolve() != p or p.is_symlink():
        raise ValueError("unsafe checkpoint path")
    if any(part in (".git", ".apps_data", ".helpers_cache") for part in p.parts):
        raise ValueError("not a deliverable")
    if p.exists() and not p.is_file():
        raise ValueError("not a regular file")
    return p

def reader_digest(src):
    h = hashlib.sha256()
    for block in iter(lambda: src.read(1 << 20), b""):
        h.update(block)
    return h.hexdigest()

def digest(path):
    with path.open("rb") as src:
        return reader_digest(src)

def save():
    items = cfg["items"]
    paths = [checked(row["path"]) for row in items]
    if not paths or len(set(paths)) != len(paths):
        raise ValueError("empty or duplicate deliverables")
    # Match the generator scope used by the stale-output audit.
    generators = [checked(p, True) for p in sorted(work.glob("*.py"))]
    parents = {p.parent for p in paths}
    manifest = {"files": [], "existing": [str(p) for d in parents for p in d.iterdir()]}
    total = 0
    fd, tmp = tempfile.mkstemp(dir=store)
    try:
        with os.fdopen(fd, "wb") as stream, zipfile.ZipFile(stream, "w") as z:
            for i, p in enumerate(paths + generators):
                st = p.stat()
                total += st.st_size
                if total > limit:
                    raise ValueError("snapshot byte budget exceeded")
                if i < len(items) and items[i].get("size", st.st_size) != st.st_size:
                    raise ValueError("deliverable changed after audit")
                sha = digest(p)
                z.write(p, str(i))
                after = p.stat()
                if (after.st_size, after.st_mtime_ns) != (st.st_size, st.st_mtime_ns):
                    raise ValueError("file changed during checkpoint")
                manifest["files"].append([str(p), sha, st.st_mtime_ns, st.st_mode & 0o777])
            raw = json.dumps(manifest).encode()
            z.writestr("manifest", raw)
        with zipfile.ZipFile(tmp) as z:
            if z.read("manifest") != raw:
                raise ValueError("incomplete checkpoint")
            for i, row in enumerate(manifest["files"]):
                with z.open(str(i)) as src:
                    if reader_digest(src) != row[1]:
                        raise ValueError("checkpoint verification failed")
        os.replace(tmp, slot)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return {"count": len(paths), "digest": hashlib.sha256(raw).hexdigest()}

def restore():
    with zipfile.ZipFile(slot) as z, ExitStack() as stack:
        raw = z.read("manifest")
        if hashlib.sha256(raw).hexdigest() != cfg["digest"]:
            raise ValueError("checkpoint manifest changed")
        manifest = json.loads(raw)
        entries = manifest["files"]
        count = cfg["count"]
        if len(entries) < count or z.namelist() != [str(i) for i in range(len(entries))] + ["manifest"]:
            raise ValueError("incomplete checkpoint")
        paths = [checked(row[0], i >= count) for i, row in enumerate(entries)]
        parents = {p.parent for p in paths[:count]}
        existing = set(manifest["existing"])
        # Only undo positively identified additions next to a saved output.
        # Ignore all pre-existing inputs, other directories, and modified files.
        extras = set()
        for item in cfg["items"]:
            p = Path(item["path"])
            if (item.get("status") == "new" and p.parent in parents and str(p) not in existing
                    and p not in paths and p.is_file() and not p.name.startswith(".")):
                extras.add(checked(p))
        extras.update(checked(p, True) for p in work.glob("*.py") if p not in paths)
        plan = []
        for i, p in enumerate(paths + sorted(extras)):
            p.parent.mkdir(parents=True, exist_ok=True)
            # Stage on the target filesystem so every replacement is atomic.
            td = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=p.parent, prefix=".ple-stage-")))
            staged = None
            if i < len(entries):
                _, sha, mtime, mode = entries[i]
                staged = td / "new"
                with z.open(str(i)) as src, staged.open("xb") as out:
                    shutil.copyfileobj(src, out)
                if digest(staged) != sha:
                    raise ValueError("checkpoint payload changed")
                os.chmod(staged, mode)
                os.utime(staged, ns=(mtime, mtime))
            plan.append((p, staged, td / "prior"))
        undo = []
        try:
            for p, staged, backup in plan:
                had_file = p.exists()
                if had_file:
                    try:
                        os.link(p, backup)
                    except OSError:
                        shutil.copy2(p, backup)
                if staged:
                    os.replace(staged, p)
                else:
                    p.unlink()
                undo.append((p, backup if had_file else None))
            if any(digest(p) != row[1] for p, row in zip(paths, entries)):
                raise ValueError("incomplete restore")
        except BaseException:
            for p, backup in reversed(undo):
                if backup is not None:
                    os.replace(backup, p)
                else:
                    p.unlink(missing_ok=True)
            raise
    return {"count": count, "digest": cfg["digest"]}

print(json.dumps(save() if cfg["op"] == "save" else restore()))
"""


async def _checkpoint(session, op, items):
  best = vars(session).get("_ple_checkpoint")
  if op == "restore" and best is None:
    return 0
  if op == "save":
    if not items:
      return 0
    # Never overwrite the best slot before the new archive is fully acknowledged.
    prefix, slot = (best["prefix"], 1 - best["active"]) if best else (uuid.uuid4().hex, 0)
    state = {"prefix": prefix, "active": slot, "slot": f"{prefix}-{slot}", "count": len(items)}
  else:
    state = best
  payload = dict(state, op=op, items=items, roots=[session.workdir, "/app", "/filesystem"])
  b64 = base64.b64encode(_CHECKPOINT_SCRIPT.encode()).decode("ascii")
  cmd = (
      f"python3 -c 'import base64; exec(base64.b64decode(\"{b64}\").decode())'"
      f" <<'__PLE_SNAP_EOF__'\n{json.dumps(payload)}\n__PLE_SNAP_EOF__"
  )
  try:
    res = await session.exec(cmd, timeout_sec=60)
    if res.get("exit_code") != 0 or res.get("timed_out") or res.get("truncated"):
      raise ValueError(f"container exit {res.get('exit_code')}: {(res.get('output') or '')[-160:]}")
    receipt = json.loads(res["output"])
    if receipt["count"] != state["count"] or not re.fullmatch("[0-9a-f]{64}", receipt["digest"]):
      raise ValueError("incomplete checkpoint receipt")
    if op == "save":
      session._ple_checkpoint = dict(state, digest=receipt["digest"])
    elif receipt["digest"] != state["digest"]:
      raise ValueError("checkpoint receipt mismatch")
    return state["count"]
  except taskbridge.Cancelled:
    raise
  except Exception as exc:
    await session.log(f"checkpoint {op} failed: {exc}")
    return 0


async def snapshot_deliverables(
    session: taskbridge.Session,
    changed_files: list[dict[str, Any]],
) -> bool:
  """Publish only complete verified snapshots. Keep the last on any failure."""
  return bool(await _checkpoint(session, "save", changed_files))


async def restore_deliverables(
    session: taskbridge.Session, changed_files: list[dict[str, Any]] | None = None,
) -> int:
  """Restore and verify all deliverables and generators. Zero means unconfirmed."""
  return await _checkpoint(session, "restore", changed_files or [])
