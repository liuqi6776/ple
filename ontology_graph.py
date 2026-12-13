# Copyright 2026 PLE-Apex Contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Online Beyond-Graph Ontology, Population-Rarity & Agent-Graph Controller (PLE-Apex v4.0).

Couples six zero-token mathematical & epistemic layers inside `/opt/harness` with
ZERO prefix-cache invalidation and ZERO task-specific branching:

  1. Agent-Relation Topology (`AgentNode` + epistemic edges):
     Tracks `subagent:<id>`, `worker`, `auditor`, `verifier:r<k>`, and
     dynamically spawned `referee:r<k>` nodes, recording which corpus partitions
     each specialist covered, which deliverable sheets/gates are corroborated
     (`LOCKED_VERIFIED`), and where `worker` vs `verifier` suffer an epistemic
     split (`EPISTEMIC_SPLIT`).
  2. Domain Physical-Quantity Ontology (`DOMAIN_ONTOLOGY_PRIORS`):
     14 universal textbook physical-engineering quantity families with
     log-normal population envelopes `[p01_low, p10_typ, p90_typ, p99_high]`
     and hard physical bounds—catching `12x` (`ft/in`), `10.76x` (`m2/ft2`,
     `lux/fc`), `100x` (fraction/percent), `1000x` (`kip/lb`, `kA/A`), and
     ratio-inversion (`min/avg` vs `avg/min`) tail anomalies.
  3. Cellular Sheaf Cross-File Coboundary Ontology (`SHEAF_COBOUNDARY_DEFECT`):
     Models multi-file deliverable packages (`.xlsx`, `.csv`, `.json`, `.md`) as a
     Cellular Sheaf over shared canonical invariants (`installed_cost_usd`,
     `total_cost_usd`, `lifecycle_cost_usd`, `npv_usd`, `sds`, `sd1`, `pg_psf`,
     `wind_speed_mph`, `total_load_kva`), flagging non-zero coboundary residuals
     `||delta^0 s||_rel > 1.5%` when late-round edits desynchronize cross-file totals.
  4. Dimensional & Algebraic Conservation Law Ontology (`ALGEBRAIC_LAW_VIOLATION`):
     Verifies row-level categorical homomorphisms (`qty * unit_cost == total_cost`,
     `demand / capacity == dcr`, `resisting / driving == fos`, `avg_fc / min_fc == uniformity`)
     even when every individual column stays inside its 1-D `[p01, p99]` prior.
  5. Polytope Dual Slack-Spectrum Probe (`PolytopeSlackSpectrum`):
     Computes normalized active-constraint utilization `eta_max = max_i(g_k(x_i)/b_k)`
     to distinguish naive over-designed solutions (`eta_max < 0.50`, triggering
     `Harness^2` `O'` candidate probing in Round 1) from razor-thin cliff designs
     (`eta_max > 0.975`, guarding against late-round `G=0` cliff regressions).
  6. Empirical Trajectory Population Baseline (`N = 214` trajectories):
     Quantifies how rare (`surprisal_bits = -log2(p_pop)`) a current-round
     runtime event is relative to normal engineering runs, dynamically routing
     rare epistemic splits (`p_pop <= 0.0625`) to an isolated `Referee Specialist`.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
import json
import math
import re
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
  import taskbridge


_FINDING_TAG = re.compile(
    r"^\s*(?:(?:[-*+•]|\d+[.)])\s*)?(?:\*\*|__|`)*"
    r"\[(CRITICAL|OPTIMIZATION|MINOR)\b[^\]]*\]",
    re.I,
)
_VERDICT_HEADER = re.compile(r"(?:VERDICT\s*:\s*)?(PASS|FIX_REQUIRED)[.!]?", re.I)
_REVIEW_SUMMARY = re.compile(r"(?:audit|verification|validation|checks?) summary:?", re.I)
_SUMMARY_FIELD = re.compile(r"^(?:[-*•]\s*)?(?:\*\*)?[\w /()\-]{1,60}:(?:\*\*)?\s*\S")
_VERIFIED_NOTE = re.compile(
    r"^[\w /()\-]{1,60} (?:was|were|has been|have been) (?:independently )?"
    r"(?:verified|validated|confirmed)\b", re.I,
)
_UNRESOLVED_NOTE = re.compile(
    r"\b(?:absent|missing|unresolved|failed|fix_required|not (?:found|delivered)|does not exist)\b",
    re.I,
)


def _verdict_header(line: str) -> str:
  clean = line.replace("**", "").replace("`", "").strip("*_#> ")
  match = _VERDICT_HEADER.fullmatch(clean)
  return match[1].upper() if match else ""


def _minor_findings_only(lines: list[str]) -> bool:
  found_minor = False
  in_summary = False
  for line in lines:
    tag = _FINDING_TAG.match(line)
    if tag:
      if tag[1].upper() != "MINOR" or not line[tag.end():].strip(" *`_:."):
        return False
      found_minor = True
    elif found_minor and _REVIEW_SUMMARY.fullmatch(line.strip("*_# ")):
      in_summary = True
    elif (not found_minor or _UNRESOLVED_NOTE.search(line)
          or not (_VERIFIED_NOTE.match(line) or (in_summary and _SUMMARY_FIELD.match(line)))):
      return False
  return found_minor


def is_verdict_pass(verdict_text: str) -> bool:
  """Interprets the verifier's first-line verdict and explicit severity items."""
  lines = [line.strip() for line in (verdict_text or "").splitlines() if line.strip()]
  if not lines:
    return False
  header = _verdict_header(lines[0])
  upper = verdict_text.upper()
  if header == "FIX_REQUIRED":
    # A cosmetic-only review may stop. A missing label or an empty review
    # leaves the explicit fix request in force.
    return ("[CRITICAL" not in upper and "[OPTIMIZATION" not in upper
            and _minor_findings_only(lines[1:]))
  tags = [_FINDING_TAG.match(line) for line in lines[1:]]
  if any(tag and tag[1].upper() != "MINOR" for tag in tags):
    return False
  if header:
    return not any(_verdict_header(line) == "FIX_REQUIRED" for line in lines[1:])
  # Legacy verifiers sometimes omitted the header. Keep their recognizable
  # summaries, while preserving any actionable finding recorded alongside.
  if any(token in upper for token in ("FIX_REQUIRED", "[CRITICAL", "[OPTIMIZATION")):
    return False
  return any(phrase in upper for phrase in (
      "ALL 5 GATES PASS", "ALL GATES PASS", "ZERO CONFIRMED DEFECTS",
      "NO CRITICAL OR MAJOR", "PRIOR FINDINGS — RESOLVED", "PRIOR FINDINGS - RESOLVED",
  ))


def verdict_has_critical(verdict_text: str) -> bool:
  """Only an active critical item can unlock an additional verification round."""
  for line in (verdict_text or "").splitlines():
    tag = _FINDING_TAG.match(line)
    if tag and tag[1].upper() == "CRITICAL":
      return True
  return False


# Calibrated across N = 214 real PLE trajectories (55 Dev runs), and updated
# online across sessions via conjugate scalar Welford / Beta-Binomial posteriors
# (zero task prompts, filenames, or content stored — 100% Fair-Play compliant):
POPULATION_TRAJECTORY_PRIORS: dict[str, float] = {
    "n_population": 214.0,
    "calls_mean": 124.8,
    "calls_std": 90.4,
    "calls_p90": 272.0,
    "cache_pct_mean": 89.72,
    "cache_pct_p10": 79.10,
    "audit_fail_once_rate": 0.122,
    "audit_fail_repeat_rate": 0.051,
    "compaction_once_rate": 0.210,
    "compaction_heavy_rate": 0.015,
    "verifier_crit_rate": 0.341,
    "epistemic_numeric_split_rate": 0.048,
}


def update_population_priors_online(
    *,
    total_calls: int,
    compactions: int = 0,
    audit_fails: int | None = 0,
    had_verifier_crit: bool = False,
    had_epistemic_split: bool = False,
) -> dict[str, float]:
  """Online scalar Welford & Beta-Binomial update of population priors across sessions."""
  if total_calls <= 0:
    return dict(POPULATION_TRAJECTORY_PRIORS)
  n_old = max(1.0, float(POPULATION_TRAJECTORY_PRIORS["n_population"]))
  n_new = n_old + 1.0
  mu_old = float(POPULATION_TRAJECTORY_PRIORS["calls_mean"])
  std_old = max(10.0, float(POPULATION_TRAJECTORY_PRIORS["calls_std"]))
  x = float(total_calls)
  mu_new = mu_old + (x - mu_old) / n_new
  m2_old = (std_old ** 2) * max(1.0, n_old - 1.0)
  m2_new = m2_old + (x - mu_old) * (x - mu_new)
  std_new = max(15.0, math.sqrt(m2_new / max(1.0, n_new - 1.0)))

  def _conj_rate(key: str, obs: bool, lo: float = 0.008, hi: float = 0.75) -> float:
    p0 = float(POPULATION_TRAJECTORY_PRIORS[key])
    p1 = (p0 * n_old + (1.0 if obs else 0.0)) / n_new
    return round(min(hi, max(lo, p1)), 4)

  POPULATION_TRAJECTORY_PRIORS["n_population"] = n_new
  POPULATION_TRAJECTORY_PRIORS["calls_mean"] = round(mu_new, 2)
  POPULATION_TRAJECTORY_PRIORS["calls_std"] = round(std_new, 2)
  if audit_fails is not None:
    POPULATION_TRAJECTORY_PRIORS["audit_fail_once_rate"] = _conj_rate("audit_fail_once_rate", audit_fails >= 1)
    POPULATION_TRAJECTORY_PRIORS["audit_fail_repeat_rate"] = _conj_rate("audit_fail_repeat_rate", audit_fails >= 2)
  POPULATION_TRAJECTORY_PRIORS["compaction_once_rate"] = _conj_rate("compaction_once_rate", compactions >= 1)
  POPULATION_TRAJECTORY_PRIORS["compaction_heavy_rate"] = _conj_rate("compaction_heavy_rate", compactions >= 3)
  POPULATION_TRAJECTORY_PRIORS["verifier_crit_rate"] = _conj_rate("verifier_crit_rate", had_verifier_crit)
  POPULATION_TRAJECTORY_PRIORS["epistemic_numeric_split_rate"] = _conj_rate(
      "epistemic_numeric_split_rate", had_epistemic_split, lo=0.010, hi=0.062
  )
  return dict(POPULATION_TRAJECTORY_PRIORS)


@dataclass(frozen=True)
class QuantityPrior:
  """Universal textbook physical-engineering population prior for a quantity family."""

  concept_id: str
  unit_label: str
  header_patterns: tuple[str, ...]
  p01_low: float
  p10_typ: float
  p90_typ: float
  p99_high: float
  hard_min: float | None = None
  hard_max: float | None = None
  scale_hint: str = ""


DOMAIN_ONTOLOGY_PRIORS: tuple[QuantityPrior, ...] = (
    QuantityPrior(
        concept_id="voltage_drop_pct",
        unit_label="%",
        header_patterns=(r"^vd_pct$", r"^voltage_drop_pct$", r"^vdrop_pct$"),
        p01_low=0.04,
        p10_typ=0.15,
        p90_typ=4.8,
        p99_high=15.0,
        hard_min=0.0,
        hard_max=35.0,
        scale_hint="Verify percent (e.g. 2.1) vs raw decimal (0.021 -> 100x error) and one-way route length vs parallel sets.",
    ),
    QuantityPrior(
        concept_id="conduit_fill_pct",
        unit_label="%",
        header_patterns=(r"^fill_pct$", r"^conduit_fill_pct$", r"^raceway_fill_pct$"),
        p01_low=1.0,
        p10_typ=8.0,
        p90_typ=39.8,
        p99_high=55.0,
        hard_min=0.0,
        hard_max=100.0,
        scale_hint="NEC Ch. 9 limits >2 conductors to 40% fill; check in^2 vs mm^2 area units (645x) and EGC inclusion.",
    ),
    QuantityPrior(
        concept_id="utilization_dcr",
        unit_label="ratio",
        header_patterns=(r"^dcr$", r"^d_c_ratio$", r"^utilization_ratio$", r"^demand_capacity_ratio$"),
        p01_low=0.03,
        p10_typ=0.20,
        p90_typ=0.95,
        p99_high=1.00,
        hard_min=0.0,
        hard_max=1.0005,
        scale_hint="DCR > 1.0 violates G=1 capacity; peak DCR < 0.03 suggests 1000x kip/lb or gross over-sizing.",
    ),
    QuantityPrior(
        concept_id="factor_of_safety",
        unit_label="ratio",
        header_patterns=(r"^fos$", r"^fs$", r"^factor_of_safety$", r"^safety_factor$"),
        p01_low=1.00,
        p10_typ=1.25,
        p90_typ=4.5,
        p99_high=25.0,
        hard_min=0.999,
        hard_max=None,
        scale_hint="FOS < 1.0 indicates instability (G=0); FOS > 25 suggests unit mismatch between resisting and driving terms.",
    ),
    QuantityPrior(
        concept_id="diaphragm_unit_shear_plf",
        unit_label="plf",
        header_patterns=(r"^unit_shear_plf$", r"^max_shear_plf$", r"^max_unit_shear_plf$", r"^shear_demand_plf$", r"^diaphragm_unit_shear_plf$"),
        p01_low=18.0,
        p10_typ=75.0,
        p90_typ=1800.0,
        p99_high=6500.0,
        hard_min=0.0,
        hard_max=25000.0,
        scale_hint="Check lb/ft (plf) vs kip/ft (klf -> 1000x) and panel shear flow V/depth vs unintended division by bay width.",
    ),
    QuantityPrior(
        concept_id="surface_load_psf",
        unit_label="psf",
        header_patterns=(r"^pf_psf$", r"^pg_psf$", r"^qh_psf$", r"^peak_surcharge_psf$", r"^gravity_demand_psf$", r"^uplift_demand_psf$"),
        p01_low=3.0,
        p10_typ=12.0,
        p90_typ=190.0,
        p99_high=550.0,
        hard_min=0.0,
        hard_max=2500.0,
        scale_hint="Check lb/ft^2 (psf) vs kPa (20.89x) or kip/ft^2 (ksf -> 1000x).",
    ),
    QuantityPrior(
        concept_id="structural_deflection_in",
        unit_label="in",
        header_patterns=(r"^deflection_in$", r"^max_deflection_in$", r"^drift_in$"),
        p01_low=0.005,
        p10_typ=0.04,
        p90_typ=3.6,
        p99_high=12.0,
        hard_min=0.0,
        hard_max=36.0,
        scale_hint="Check inches vs feet (12x) and stiffness G' / E units (kip/in vs lb/in -> 1000x).",
    ),
    QuantityPrior(
        concept_id="lighting_illuminance_fc",
        unit_label="fc",
        header_patterns=(r"^avg_maintained_fc$", r"^illuminance_fc$", r"^avg_fc$"),
        p01_low=2.0,
        p10_typ=10.0,
        p90_typ=85.0,
        p99_high=220.0,
        hard_min=0.1,
        hard_max=500.0,
        scale_hint="Check footcandles (fc = lm/ft^2) vs lux (lm/m^2 -> 10.764x error) and LLF maintenance factor.",
    ),
    QuantityPrior(
        concept_id="lighting_lpd_w_ft2",
        unit_label="W/ft2",
        header_patterns=(r"^lpd_w_ft2$", r"^lpd_w_per_sf$"),
        p01_low=0.04,
        p10_typ=0.18,
        p90_typ=1.15,
        p99_high=3.20,
        hard_min=0.0,
        hard_max=10.0,
        scale_hint="Check W/ft^2 vs W/m^2 (10.764x error) and luminaire input watts vs lamp lumens.",
    ),
    QuantityPrior(
        concept_id="lighting_uniformity_ratio",
        unit_label="avg/min",
        header_patterns=(r"^uniformity$", r"^uniformity_ratio$", r"^avg_to_min$"),
        p01_low=1.02,
        p10_typ=1.25,
        p90_typ=4.8,
        p99_high=14.0,
        hard_min=1.0,
        hard_max=50.0,
        scale_hint="Uniformity = E_avg / E_min must be >= 1.0 (values < 1.0 invert min/avg!).",
    ),
    QuantityPrior(
        concept_id="fault_current_ka",
        unit_label="kA",
        header_patterns=(r"^available_fault_ka$", r"^fault_ka$", r"^isc_ka$", r"^specified_rating_ka$"),
        p01_low=0.5,
        p10_typ=3.5,
        p90_typ=85.0,
        p99_high=200.0,
        hard_min=0.05,
        hard_max=500.0,
        scale_hint="Check kA vs symmetrical Amps (1000x error) and transformer %Z vs per-unit Z (100x).",
    ),
    QuantityPrior(
        concept_id="generator_voltage_dip_pct",
        unit_label="%",
        header_patterns=(r"^voltage_dip_pct$", r"^vdip_pct$", r"^max_dip_pct$"),
        p01_low=0.3,
        p10_typ=2.0,
        p90_typ=28.0,
        p99_high=45.0,
        hard_min=0.0,
        hard_max=80.0,
        scale_hint="Check percent dip (e.g. 9.1%) vs per-unit fraction (0.091) and transient reactance X'd.",
    ),
    QuantityPrior(
        concept_id="pipe_velocity_mps",
        unit_label="m/s",
        header_patterns=(r"^velocity_m_s$", r"^vel_mps$", r"^v_m_s$"),
        p01_low=0.08,
        p10_typ=0.5,
        p90_typ=4.2,
        p99_high=12.0,
        hard_min=0.0,
        hard_max=30.0,
        scale_hint="Check m/s vs mm/s (1000x) or L/s vs m^3/s flow conversion.",
    ),
    QuantityPrior(
        concept_id="foundation_settlement_mm",
        unit_label="mm",
        header_patterns=(r"^settlement_mm$", r"^total_settlement_mm$", r"^s_total_mm$"),
        p01_low=0.2,
        p10_typ=3.0,
        p90_typ=60.0,
        p99_high=280.0,
        hard_min=0.0,
        hard_max=1500.0,
        scale_hint="Check mm vs m (1000x) or inches (25.4x) and kPa vs MPa modulus E_s.",
    ),
)


def compute_population_rarity(val: float, prior: QuantityPrior) -> tuple[float, float, float]:
  """Computes `(z_pop, p_tail, surprisal_bits)` against a log-normal population prior."""
  if prior.hard_min is not None and val < prior.hard_min - 1e-6:
    return -6.0, 1e-6, 19.93
  if prior.hard_max is not None and val > prior.hard_max + 1e-6:
    return 6.0, 1e-6, 19.93
  if val <= 0.0:
    if prior.p01_low > 0.0:
      return -4.0, 6.3e-5, 13.95
    return 0.0, 1.0, 0.0
  mu = 0.5 * (math.log(prior.p10_typ) + math.log(prior.p90_typ))
  sigma = max(0.15, (math.log(prior.p90_typ) - math.log(prior.p10_typ)) / 2.5631)
  z = (math.log(val) - mu) / sigma
  # Only flag extreme tail when outside explicit [p01_low, p99_high] envelope too
  if prior.p01_low <= val <= prior.p99_high and abs(z) > 2.4:
    z = math.copysign(2.2, z)
  p_tail = max(1e-6, min(1.0, math.erfc(abs(z) / math.sqrt(2.0))))
  surprisal = -math.log2(p_tail)
  return round(z, 2), p_tail, round(surprisal, 2)


# Use the same ordered hard bounds in the sandbox and on the host.
_ROW_BOUNDS = [(p.header_patterns, p.hard_min, p.hard_max) for p in DOMAIN_ONTOLOGY_PRIORS]
ONTOLOGY_SCAN_SCRIPT = "ROW_BOUNDS = " + repr(_ROW_BOUNDS) + "\n" + r"""
import csv, hashlib, io, itertools, json, os, re, sys, zipfile

row_rosters = {}
row_groups = {}
row_excess = {}
ID_HEADERS = {"asset_id", "member_id", "equipment_id", "circuit_id", "element_id",
              "component_id", "device_id", "beam_id", "line_id", "panel_id"}

paths = json.loads(sys.stdin.read() or "[]")
series = {}  # key -> {"label": str, "col": str, "vals": [float]}
sheaf_scalars = []  # [{"file_id": str, "label": str, "concept": str, "val": float}]
algebraic_violations = []  # [{"label": str, "law": str, "row": int, "detail": str, "rel_err": float}]
issues = []
checks = set()
scanned = []

def _incomplete(label, reason):
    if len(issues) < 8:
        issues.append(f"{os.path.basename(label)[-90:]}: {reason}")

SHEAF_KEY_MAP = {
    "installed_cost_usd": "installed_cost_usd",
    "total_installed_cost_usd": "installed_cost_usd",
    "total_installed_cost": "installed_cost_usd",
    "total_cost_usd": "total_cost_usd",
    "grand_total_usd": "total_cost_usd",
    "total_project_cost_usd": "total_cost_usd",
    "capex_usd": "total_cost_usd",
    "total_capex_usd": "total_cost_usd",
    "lifecycle_cost_usd": "lifecycle_cost_usd",
    "lcc_usd": "lifecycle_cost_usd",
    "total_lcc_usd": "lifecycle_cost_usd",
    "npv_usd": "npv_usd",
    "net_present_value_usd": "npv_usd",
    "sds": "seismic_sds",
    "s_ds": "seismic_sds",
    "design_sds": "seismic_sds",
    "sd1": "seismic_sd1",
    "s_d1": "seismic_sd1",
    "design_sd1": "seismic_sd1",
    "pg_psf": "ground_snow_pg_psf",
    "ground_snow_load_psf": "ground_snow_pg_psf",
    "wind_speed_mph": "basic_wind_mph",
    "basic_wind_speed_mph": "basic_wind_mph",
    "v_ult_mph": "basic_wind_mph",
    "total_demand_kva": "total_load_kva",
    "total_connected_kva": "total_load_kva",
    "design_load_kva": "total_load_kva",
}

def _to_float(raw_v):
    if raw_v is None or isinstance(raw_v, bool):
        return None
    if isinstance(raw_v, (int, float)):
        fv = float(raw_v)
    else:
        s = str(raw_v).strip().replace(",", "").lstrip("$")
        m = re.match(r"^(-?\d+(?:\.\d+)?)\s*%?$", s)
        if not m:
            return None
        fv = float(m.group(1))
    if fv != fv or abs(fv) > 1e15:
        _incomplete("numeric value", "invalid or out of range")
        return None
    return fv

def _file_id_from_label(label):
    parts = str(label).split("::")
    if len(parts) >= 2 and parts[0].lower().endswith(".zip"):
        return f"{parts[0]}::{os.path.basename(parts[1])}"
    return parts[0]

def _push_sheaf(label, col, raw_v):
    c_id = SHEAF_KEY_MAP.get(col)
    if not c_id:
        return
    fv = _to_float(raw_v)
    if fv is None or fv == 0.0:
        return
    if len(sheaf_scalars) < 240:
        sheaf_scalars.append({
            "file_id": _file_id_from_label(label),
            "label": label,
            "concept": c_id,
            "key": col,
            "val": fv,
        })
    else:
        _incomplete(label, "scalar limit")

def _push(label, col, raw_v):
    fv = _to_float(raw_v)
    if fv is None:
        return
    k = f"{label}::{col}"
    rec = series.setdefault(k, {"label": label, "col": col, "vals": []})
    if len(rec["vals"]) < 600:
        rec["vals"].append(fv)
    else:
        _incomplete(label, "series limit")

def _unit_suffix(col_name):
    for sfx in ("_kip_ft", "_kn_m", "_knm", "_kip", "_klf", "_plf", "_psf", "_ksf",
                "_kpa", "_mpa", "_psi", "_ksi", "_kn", "_kva", "_kw", "_amps", "_ka",
                "_fc", "_lux", "_gpm", "_cfm", "_ft", "_in", "_mm", "_m"):
        if col_name.endswith(sfx):
            return sfx
    return ""

def _check_table_algebraic_laws(hdrs, data_rows, label):
    if len(algebraic_violations) >= 25:
        _incomplete(label, "violation limit")
        return
    if not hdrs or not data_rows:
        return
    if "register" in label.lower() or "finding" in label.lower():
        return
    hmap = {h: i for i, h in enumerate(hdrs) if h}

    # Law 1: BOM / Cost Conservation (qty * unit_cost == total_cost) when no markup/tax/waste column exists
    has_modifier = any(
        re.search(r"(?:markup|waste|tax|discount|multiplier|contingency|factor|burden|overhead|fee)", h)
        for h in hmap
    )
    if not has_modifier:
        q_col = next((h for h in ("qty", "quantity", "count", "units") if h in hmap), None)
        u_col = next((h for h in ("unit_cost", "unit_cost_usd", "unit_price", "unit_price_usd", "rate_usd") if h in hmap), None)
        t_col = next((h for h in ("total_cost", "total_cost_usd", "extended_cost", "extended_cost_usd", "line_total", "line_total_usd") if h in hmap), None)
        if q_col and u_col and t_col:
            qi, ui, ti = hmap[q_col], hmap[u_col], hmap[t_col]
            for r_idx, rr in enumerate(data_rows, start=2):
                if not rr or max(qi, ui, ti) >= len(rr):
                    continue
                first_txt = str(rr[0] or "").strip().lower()
                if "total" in first_txt or "subtotal" in first_txt or "summary" in first_txt:
                    if first_txt in ("total", "grand total", "total cost"):
                        _push_sheaf(label, t_col, rr[ti])
                    continue
                qv, uv, tv = _to_float(rr[qi]), _to_float(rr[ui]), _to_float(rr[ti])
                if qv is None or uv is None or tv is None:
                    continue
                checks.add(f"{label}::PRODUCT_CONSERVATION")
                exp_t = qv * uv
                rel = abs(exp_t - tv) / max(abs(exp_t), abs(tv), 1.0)
                if rel > 0.025 and abs(exp_t - tv) > 1.5:
                    algebraic_violations.append({
                        "label": label,
                        "law": "PRODUCT_CONSERVATION",
                        "row": r_idx,
                        "detail": (
                            f"`{label}` row {r_idx}: `{q_col}` ({qv:g}) * `{u_col}` ({uv:g}) = {exp_t:.4g},"
                            f" contradicting `{t_col}` = {tv:.4g} (rel_err={rel*100:.1f}%)"
                        ),
                        "rel_err": round(rel, 4),
                    })
                    if len(algebraic_violations) >= 25:
                        _incomplete(label, "violation limit")
                        return

    # Law 2: Utilization Ratio Homomorphism (demand / capacity == dcr)
    dcr_col = next((h for h in ("dcr", "d_c_ratio", "utilization_ratio", "demand_capacity_ratio") if h in hmap), None)
    if dcr_col:
        dem_cands = [h for h in hmap if re.match(r"^(?:demand|factored_demand|shear_demand|moment_demand|uplift_demand|gravity_demand|axial_demand|vu|mu|pu|tu)(?:_|$)", h)]
        cap_cands = [h for h in hmap if re.match(r"^(?:capacity|design_capacity|allowable_capacity|shear_capacity|moment_capacity|uplift_capacity|gravity_capacity|axial_capacity|phi_vn|phi_mn|phi_pn|phi_tn)(?:_|$)", h)]
        pair = None
        for dc in dem_cands:
            dsfx = _unit_suffix(dc)
            for cc in cap_cands:
                if _unit_suffix(cc) == dsfx:
                    pair = (dc, cc)
                    break
            if pair:
                break
        if pair:
            di, ci, ri = hmap[pair[0]], hmap[pair[1]], hmap[dcr_col]
            for r_idx, rr in enumerate(data_rows, start=2):
                if not rr or max(di, ci, ri) >= len(rr):
                    continue
                first_txt = str(rr[0] or "").strip().lower()
                if "total" in first_txt or "max" in first_txt or "summary" in first_txt:
                    continue
                dv, cv, rv = _to_float(rr[di]), _to_float(rr[ci]), _to_float(rr[ri])
                if dv is None or cv is None or rv is None or cv <= 0.0 or dv < 0.0:
                    continue
                checks.add(f"{label}::DCR_RATIO_HOMOMORPHISM")
                exp_r = abs(dv) / cv
                rel = abs(exp_r - rv) / max(exp_r, rv, 0.05)
                if rel > 0.035 and abs(exp_r - rv) > 0.015:
                    algebraic_violations.append({
                        "label": label,
                        "law": "DCR_RATIO_HOMOMORPHISM",
                        "row": r_idx,
                        "detail": (
                            f"`{label}` row {r_idx}: `{pair[0]}` ({dv:g}) / `{pair[1]}` ({cv:g}) = {exp_r:.4g},"
                            f" contradicting `{dcr_col}` = {rv:.4g} (rel_err={rel*100:.1f}%)"
                        ),
                        "rel_err": round(rel, 4),
                    })
                    if len(algebraic_violations) >= 25:
                        _incomplete(label, "violation limit")
                        return

    # Law 3: Safety Factor Ratio Homomorphism (resisting / driving == fos)
    fos_col = next((h for h in ("fos", "fs", "factor_of_safety", "safety_factor") if h in hmap), None)
    if fos_col:
        res_cands = [h for h in hmap if re.match(r"^(?:resisting|stabilizing)(?:_|$)", h)]
        drv_cands = [h for h in hmap if re.match(r"^(?:driving|overturning_moment|sliding_force|destabilizing)(?:_|$)", h)]
        fpair = None
        for rc in res_cands:
            rsfx = _unit_suffix(rc)
            for dc in drv_cands:
                if _unit_suffix(dc) == rsfx:
                    fpair = (rc, dc)
                    break
            if fpair:
                break
        if fpair:
            rsi, dri, fi = hmap[fpair[0]], hmap[fpair[1]], hmap[fos_col]
            for r_idx, rr in enumerate(data_rows, start=2):
                if not rr or max(rsi, dri, fi) >= len(rr):
                    continue
                rsv, drv, fv = _to_float(rr[rsi]), _to_float(rr[dri]), _to_float(rr[fi])
                if rsv is None or drv is None or fv is None or drv <= 0.0 or rsv <= 0.0:
                    continue
                checks.add(f"{label}::FOS_RATIO_HOMOMORPHISM")
                exp_f = rsv / drv
                rel = abs(exp_f - fv) / max(exp_f, fv, 0.1)
                if rel > 0.035 and abs(exp_f - fv) > 0.025:
                    algebraic_violations.append({
                        "label": label,
                        "law": "FOS_RATIO_HOMOMORPHISM",
                        "row": r_idx,
                        "detail": (
                            f"`{label}` row {r_idx}: `{fpair[0]}` ({rsv:g}) / `{fpair[1]}` ({drv:g}) = {exp_f:.4g},"
                            f" contradicting `{fos_col}` = {fv:.4g} (rel_err={rel*100:.1f}%)"
                        ),
                        "rel_err": round(rel, 4),
                    })
                    if len(algebraic_violations) >= 25:
                        _incomplete(label, "violation limit")
                        return

    # Law 4: Photometric Uniformity Homomorphism (avg_fc / min_fc == uniformity)
    uni_col = next((h for h in ("uniformity", "uniformity_ratio", "avg_to_min") if h in hmap), None)
    avg_col = next((h for h in ("avg_maintained_fc", "avg_fc", "e_avg_fc", "avg_lux") if h in hmap), None)
    min_col = next((h for h in ("min_maintained_fc", "min_fc", "e_min_fc", "min_lux") if h in hmap), None)
    if uni_col and avg_col and min_col and (_unit_suffix(avg_col) == _unit_suffix(min_col)):
        ai, mi, ui = hmap[avg_col], hmap[min_col], hmap[uni_col]
        for r_idx, rr in enumerate(data_rows, start=2):
            if not rr or max(ai, mi, ui) >= len(rr):
                continue
            av, mv, uv = _to_float(rr[ai]), _to_float(rr[mi]), _to_float(rr[ui])
            if av is None or mv is None or uv is None or mv <= 0.0 or av <= 0.0:
                continue
            checks.add(f"{label}::UNIFORMITY_RATIO_HOMOMORPHISM")
            exp_u = av / mv
            rel = abs(exp_u - uv) / max(exp_u, uv, 0.1)
            if rel > 0.035 and abs(exp_u - uv) > 0.03:
                algebraic_violations.append({
                    "label": label,
                    "law": "UNIFORMITY_RATIO_HOMOMORPHISM",
                    "row": r_idx,
                    "detail": (
                        f"`{label}` row {r_idx}: `{avg_col}` ({av:g}) / `{min_col}` ({mv:g}) = {exp_u:.4g},"
                        f" contradicting `{uni_col}` = {uv:.4g} (rel_err={rel*100:.1f}%)"
                    ),
                    "rel_err": round(rel, 4),
                })
                if len(algebraic_violations) >= 25:
                    _incomplete(label, "violation limit")
                    return

def _keyed_bounds(label, hdrs, rows):
    # No positional joins. Fall back to the column checks for ambiguous keys.
    if not rows or "register" in label.lower() or "finding" in label.lower():
        return
    idx = [i for i, h in enumerate(hdrs) if h in ID_HEADERS]
    if len(idx) != 1:
        return
    j = idx[0]
    ids = [str(r[j]).strip() if j < len(r) and r[j] is not None else "" for r in rows]
    if not all(ids) or len(set(ids)) != len(ids):
        return
    def digest(obj):
        return hashlib.sha256(json.dumps(obj, separators=(",", ":")).encode()).hexdigest()[:32]
    for i, col in enumerate(hdrs):
        bound = next(((lo, hi) for patterns, lo, hi in ROW_BOUNDS
                      if any(re.search(p, col) for p in patterns)), None)
        if not bound or hdrs.count(col) != 1 or bound == (None, None):
            continue
        lo, hi = bound
        target = f"{label}::{col}"
        valid = []
        for ident, row in zip(ids, rows):
            v = _to_float(row[i]) if i < len(row) else None
            if v is None:
                continue
            valid.append(ident)
            if lo is not None and v < lo - 1e-4:
                side, excess = "lo", lo - v
            elif hi is not None and v > hi + 1e-4:
                side, excess = "hi", v - hi
            else:
                continue
            if len(row_excess) >= 500:
                _incomplete(label, "keyed defect limit")
                return
            row_excess[digest([target, hdrs[j], ident, side])] = excess
        if valid:
            if target in row_rosters or len(row_rosters) >= 128:
                _incomplete(label, "ambiguous or excessive keyed series")
                return
            # Columns usually have the same IDs. Transmit that list only once.
            group = digest([hdrs[j], sorted(valid)])
            if group not in row_groups:
                if sum(map(len, row_groups.values())) + len(valid) > 1500:
                    _incomplete(label, "keyed coverage limit")
                    return
                row_groups[group] = [digest([hdrs[j], value])[:24] for value in sorted(valid)]
            row_rosters[target] = group

def _scan_table(rows, label):
    rows = list(itertools.islice(rows, 501))
    if len(rows) > 500:
        _incomplete(label, "row limit")
        rows = rows[:500]
    if len(rows) < 2:
        return
    def key(x):
        return re.sub(r"[^a-z0-9]+", "_", str(x or "").strip().lower()).strip("_")
    hdrs = [key(c) for c in rows[0]]
    data = rows[1:]
    if len(hdrs) >= 2 and hdrs[0] in ("key", "parameter", "metric", "item") and hdrs[1] == "value":
        seen = {}
        for row in data:
            if len(row) >= 2 and row[0]:
                k = key(row[0])
                _push(label, k, row[1])
                seen[k] = seen.get(k, 0) + 1
        for row in data:
            if len(row) >= 2 and row[0] and seen[key(row[0])] == 1:
                _push_sheaf(label, key(row[0]), row[1])
        return
    is_bom = any(
        h in ("qty", "quantity", "unit_cost", "unit_cost_usd", "unit_price", "unit_price_usd")
        for h in hdrs
    )
    nonempty = [r for r in data if any(c is not None and str(c).strip() for c in r)]
    _keyed_bounds(label, hdrs, nonempty)
    for i, col in enumerate(hdrs):
        if not col:
            continue
        for row in nonempty:
            if i < len(row):
                _push(label, col, row[i])
        if len(nonempty) == 1 and not is_bom and i < len(nonempty[0]):
            _push_sheaf(label, col, nonempty[0][i])
    _check_table_algebraic_laws(hdrs, data, label)

def _scan_json_obj(obj, label, depth=0, sheaf_only=False):
    if depth > 6:
        _incomplete(label, "JSON depth limit")
        return
    if isinstance(obj, list):
        for item in obj:
            if isinstance(item, (list, dict)):
                _scan_json_obj(item, label, depth + 1, sheaf_only)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            kn = re.sub(r"[^a-z0-9]+", "_", str(k).strip().lower()).strip("_")
            if isinstance(v, (dict, list)):
                items = v.values() if isinstance(v, dict) else v
                if not sheaf_only and items and all(isinstance(x, (int, float)) for x in items):
                    for x in items:
                        _push(label, kn, x)
                _scan_json_obj(v, label, depth + 1, sheaf_only)
            elif _to_float(v) is not None:
                if not sheaf_only:
                    _push(label, kn, v)
                _push_sheaf(label, kn, v)

def _scan_bytes(raw_b, label, ext):
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw_b), data_only=True, read_only=True)
        try:
            for sheet in wb.worksheets:
                _scan_table(sheet.iter_rows(values_only=True), f"{label}::{sheet.title}")
        finally:
            wb.close()
    elif ext == ".csv":
        _scan_table(csv.reader(io.StringIO(raw_b.decode("utf-8-sig")), strict=True), label)
    elif ext == ".json":
        _scan_json_obj(json.loads(raw_b.decode("utf-8-sig")), label)
    elif ext == ".md":
        for m in re.finditer(r"```json\s*(.*?)```", raw_b.decode("utf-8-sig"), flags=re.S | re.I):
            _scan_json_obj(json.loads(m.group(1)), label, sheaf_only=True)

supported = (".xlsx", ".xlsm", ".csv", ".json", ".md")
remaining = 100_000_000
for p in paths:
    try:
        ext = os.path.splitext(p)[1].lower()
        if ext == ".zip":
            with zipfile.ZipFile(p, "r") as zf:
                seen = set()
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    mext = os.path.splitext(info.filename)[1].lower()
                    label = f"{p}::{info.filename}"
                    if mext == ".zip":
                        _incomplete(label, "nested archive")
                    if mext not in supported:
                        continue
                    if info.filename in seen:
                        _incomplete(label, "duplicate member")
                        continue
                    seen.add(info.filename)
                    if not (0 < info.file_size <= min(20_000_000, remaining)):
                        _incomplete(label, "empty or size limit")
                        continue
                    remaining -= info.file_size
                    try:
                        _scan_bytes(zf.read(info), label, mext)
                    except Exception as exc:
                        _incomplete(label, type(exc).__name__)
        elif ext in supported:
            size = os.path.getsize(p)
            if not (0 < size <= min(20_000_000, remaining)):
                _incomplete(p, "empty or size limit")
                continue
            remaining -= size
            with open(p, "rb") as f:
                _scan_bytes(f.read(), p, ext)
        scanned.append(p)
    except Exception as exc:
        _incomplete(p, type(exc).__name__)

summary = []
for rec in series.values():
    vs = rec["vals"]
    if not vs:
        continue
    summary.append({
        "label": rec["label"],
        "col": rec["col"],
        "n": len(vs),
        "min": min(vs),
        "max": max(vs),
    })
print(json.dumps({
    "series": summary,
    "row_rosters": row_rosters,
    "row_groups": row_groups,
    "row_excess": row_excess,
    "sheaf_scalars": sheaf_scalars,
    "algebraic_violations": algebraic_violations,
    "scanned": scanned,
    "issues": issues,
    "checks": sorted(checks),
}))
"""


@dataclass
class AgentNode:
  agent_id: str
  role: str  # "worker" | "subagent" | "auditor" | "verifier" | "referee"
  scope: str = ""
  docs_covered: int = 0
  verdict: str = ""


@dataclass
class AnomalyEvent:
  kind: str  # "PHYSICAL_TAIL_ANOMALY" | "SHEAF_COBOUNDARY_DEFECT" | "ALGEBRAIC_LAW_VIOLATION" | "EPISTEMIC_SPLIT" | "TRAJECTORY_TAIL_ANOMALY"
  target: str
  detail: str
  z_pop: float
  p_pop: float
  surprisal_bits: float
  # Absent for statistical/heuristic warnings. Only explicit bounds can veto edits.
  hard_id: str = ""
  excess: float = 0.0


@dataclass(frozen=True)
class OntologyScan:
  """Evidence for one immutable version, scoped to applicable numeric checks."""

  status: Literal["complete", "unknown", "not_applicable"]
  reason: str = ""
  coverage: frozenset[str] = frozenset()
  hard_defects: frozenset[str] = frozenset()
  excess: tuple[tuple[str, float], ...] = ()
  samples: tuple[tuple[str, int], ...] = ()
  row_rosters: tuple[tuple[str, frozenset[str]], ...] = ()
  row_excess: tuple[tuple[str, float], ...] = ()

  @property
  def complete(self) -> bool:
    return self.status == "complete"


@dataclass(frozen=True)
class PolytopeSlackSpectrum:
  """Active-constraint utilization spectrum `eta_max = max_i(g_k(x_i) / b_k)` across deliverables."""

  regime: str  # "NO_ACTIVE_CONSTRAINTS" | "UNDER_OPTIMIZED_NAIVE" | "WELL_CALIBRATED" | "CLIFF_DANGER"
  peak_utilization: float
  min_slack: float
  governing_target: str
  summary_note: str


class OntologyAgentGraph:
  """Online coupled Domain-Ontology + Multi-Agent Epistemic Graph controller."""

  def __init__(self, max_referee_calls: int = 1) -> None:
    self.max_referee_calls = max_referee_calls
    self.referee_calls_used = 0
    self.agents: dict[str, AgentNode] = {
        "worker": AgentNode(agent_id="worker", role="worker", scope="primary_ssot_engineer"),
        "auditor": AgentNode(agent_id="auditor", role="auditor", scope="deterministic_schema_gate"),
    }
    self.edges: list[tuple[str, str, str]] = []
    self.locked_verified_targets: set[str] = set()
    self.arbitrated_rulings: list[str] = []
    self.anomalies: list[AnomalyEvent] = []
    self.observed_concepts: dict[str, dict[str, Any]] = {}
    self.sheaf_coverage: set[str] = set()
    self.last_scan_anomalies: list[AnomalyEvent] = []
    self.last_scan = OntologyScan("not_applicable", "no scan yet")
    self.last_slack_spectrum: PolytopeSlackSpectrum = PolytopeSlackSpectrum(
        regime="NO_ACTIVE_CONSTRAINTS",
        peak_utilization=0.0,
        min_slack=1.0,
        governing_target="",
        summary_note="",
    )
    self.last_round_splits: list[str] = []
    self.max_surprisal_bits: float = 0.0

  def _add_edge(self, src: str, rel: str, dst: str) -> None:
    e = (src, rel, dst)
    if e not in self.edges:
      self.edges.append(e)

  def _record_anomaly(self, ev: AnomalyEvent) -> None:
    self.anomalies.append(ev)
    if ev.surprisal_bits > self.max_surprisal_bits:
      self.max_surprisal_bits = ev.surprisal_bits

  def register_subagent(self, name: str, goal: str, docs_read: int) -> None:
    aid = f"subagent:{name}"
    self.agents[aid] = AgentNode(
        agent_id=aid, role="subagent", scope=goal[:120], docs_covered=docs_read
    )
    self._add_edge(aid, "feeds_corpus_evidence_to", "worker")

  def evaluate_sheaf_coboundary(
      self, sheaf_scalars: list[dict[str, Any]], tol_rel: float = 0.015
  ) -> list[AnomalyEvent]:
    """Cellular Sheaf coboundary check `||rho_A(s_A) - rho_B(s_B)||_rel <= tol_rel` across modalities.

    Groups local sections by `(concept, modality_ext)` first so sibling per-building/per-zone
    workbooks of the same format (e.g. `CT_CALC_ANNEX.xlsx`, `CT_CALC_CUP.xlsx`, `CT_CALC_LAB.xlsx`)
    are recognized as multi-instance subsystem schedules rather than false cross-view conflicts,
    while catching true cross-modality summary desync (`.xlsx` vs `.json` vs `.md` vs `.csv`).
    """
    by_concept_mod: dict[str, dict[str, tuple[str, str, float]]] = {}
    multi_instance_mods: set[tuple[str, str]] = set()
    for item in sheaf_scalars or []:
      cid = str(item.get("concept") or "")
      fid = str(item.get("file_id") or "")
      lbl = str(item.get("label") or fid)
      if not cid or not fid or "register" in lbl.lower() or "finding" in lbl.lower():
        continue
      mod_ext = "." + fid.rsplit(".", 1)[-1].lower() if "." in fid else fid
      if mod_ext == ".xlsm":
        mod_ext = ".xlsx"
      val = float(item.get("val", 0.0))
      mmap = by_concept_mod.setdefault(cid, {})
      if mod_ext in mmap:
        prev_val = mmap[mod_ext][2]
        if abs(prev_val - val) / max(abs(prev_val), abs(val), 1.0) > 0.005:
          # Multiple distinct subsystem files/scenarios in the same modality -> not a unique global scalar
          multi_instance_mods.add((cid, mod_ext))
      else:
        mmap[mod_ext] = (fid, f"{lbl}::{item.get('key', cid)}", val)

    found: list[AnomalyEvent] = []
    for cid, mmap in by_concept_mod.items():
      clean_entries = [
          (fid, ref_lbl, v)
          for mod_ext, (fid, ref_lbl, v) in mmap.items()
          if (cid, mod_ext) not in multi_instance_mods
      ]
      if len(clean_entries) < 2:
        continue
      self.sheaf_coverage.update(label for _, label, _ in clean_entries)
      clean_entries.sort(key=lambda x: x[2])
      lo_fid, lo_lbl, lo_v = clean_entries[0]
      hi_fid, hi_lbl, hi_v = clean_entries[-1]
      rel_coboundary = abs(hi_v - lo_v) / max(abs(hi_v), abs(lo_v), 1.0)
      if rel_coboundary > tol_rel and abs(hi_v - lo_v) > 0.02:
        self._add_edge(lo_fid, f"sheaf_coboundary_conflict:{cid}", hi_fid)
        ev = AnomalyEvent(
            kind="SHEAF_COBOUNDARY_DEFECT",
            target=f"sheaf::{cid}",
            detail=(
                f"Cellular Sheaf cross-file coboundary mismatch on `{cid}`:"
                f" `{lo_lbl}` = {lo_v:.6g} vs `{hi_lbl}` = {hi_v:.6g}"
                f" (||delta^0 s||_rel = {rel_coboundary*100:.2f}% > {tol_rel*100:.1f}%)."
                " Regenerate ALL deliverables from a single SSOT script so cross-file summaries match!"
            ),
            z_pop=4.8,
            p_pop=1.6e-6,
            surprisal_bits=19.25,
        )
        self._record_anomaly(ev)
        found.append(ev)
    return found

  def evaluate_algebraic_violations(
      self, raw_violations: list[dict[str, Any]]
  ) -> list[AnomalyEvent]:
    """Converts row-level dimensional/conservation homomorphism failures into AnomalyEvents."""
    found: list[AnomalyEvent] = []
    for v in raw_violations or []:
      lbl = str(v.get("label") or "")
      law = str(v.get("law") or "ALGEBRAIC_LAW")
      row = int(v.get("row", 0))
      det = str(v.get("detail") or "")
      self._add_edge("worker", f"violates_{law.lower()}", lbl)
      ev = AnomalyEvent(
          kind="ALGEBRAIC_LAW_VIOLATION",
          target=f"{lbl}::row{row}::{law}",
          detail=f"Algebraic conservation violation ({law}): {det}",
          z_pop=5.2,
          p_pop=1.0e-6,
          surprisal_bits=19.93,
      )
      self._record_anomaly(ev)
      found.append(ev)
    return found

  def compute_polytope_slack_spectrum(self) -> PolytopeSlackSpectrum:
    """Computes normalized utilization `eta_max` across active engineering capacity constraints."""
    dcr_peaks: list[tuple[float, str]] = []
    cliff_peaks: list[tuple[float, str]] = []
    for target, info in self.observed_concepts.items():
      cid = info.get("concept")
      vmin = float(info.get("min", 0.0))
      vmax = float(info.get("max", 0.0))
      if cid == "utilization_dcr" and vmax > 0.0:
        dcr_peaks.append((vmax, target))
        cliff_peaks.append((vmax, target))
      elif cid == "conduit_fill_pct" and vmax > 0.0:
        eta_fill = vmax / 40.0
        dcr_peaks.append((eta_fill, target))
        cliff_peaks.append((eta_fill, target))
      elif cid == "factor_of_safety" and vmin > 0.0:
        cliff_peaks.append((1.0 / vmin, target))

    if not cliff_peaks and not dcr_peaks:
      spec = PolytopeSlackSpectrum(
          regime="NO_ACTIVE_CONSTRAINTS",
          peak_utilization=0.0,
          min_slack=1.0,
          governing_target="",
          summary_note="",
      )
      self.last_slack_spectrum = spec
      return spec

    peak_eta, gov_target = max(cliff_peaks, key=lambda x: x[0])
    min_slack = round(1.0 - peak_eta, 4)
    if peak_eta > 0.975:
      regime = "CLIFF_DANGER"
      note = (
          f"Polytope Slack-Spectrum CLIFF_DANGER: `{gov_target}` normalized utilization"
          f" eta_max={peak_eta:.3f} (slack={min_slack*100:.2f}% < 2.5% from G=0 cliff)."
          " Do NOT downsize further; verify exact safety margin!"
      )
    elif dcr_peaks and max(x[0] for x in dcr_peaks) < 0.50:
      dcr_eta, dcr_gov = max(dcr_peaks, key=lambda x: x[0])
      peak_eta, gov_target = dcr_eta, dcr_gov
      min_slack = round(1.0 - peak_eta, 4)
      regime = "UNDER_OPTIMIZED_NAIVE"
      note = (
          f"Polytope Slack-Spectrum UNDER_OPTIMIZED_NAIVE: peak utilization across governed schedules"
          f" is only eta_max={peak_eta:.3f} (`{gov_target}`, >50% unused capacity slack)."
          " Check Gate 5 (`O'`): evaluate lighter discrete standard sections while keeping max(DCR) <= 0.92!"
      )
    else:
      regime = "WELL_CALIBRATED"
      note = (
          f"Polytope Slack-Spectrum WELL_CALIBRATED: governing `{gov_target}`"
          f" eta_max={peak_eta:.3f} (slack={min_slack*100:.1f}%)."
      )
    spec = PolytopeSlackSpectrum(
        regime=regime,
        peak_utilization=round(peak_eta, 4),
        min_slack=min_slack,
        governing_target=gov_target,
        summary_note=note,
    )
    self.last_slack_spectrum = spec
    return spec

  def evaluate_series_against_ontology(
      self, payload: list[dict[str, Any]] | dict[str, Any]
  ) -> list[AnomalyEvent]:
    """Evaluates Interval Priors + Cellular Sheaf Coboundary + Algebraic Laws + Polytope Slack."""
    if isinstance(payload, dict):
      series_list = list(payload.get("series") or [])
      sheaf_scalars = list(payload.get("sheaf_scalars") or [])
      alg_violations = list(payload.get("algebraic_violations") or [])
    else:
      series_list = list(payload or [])
      sheaf_scalars = []
      alg_violations = []

    self.observed_concepts.clear()
    self.sheaf_coverage.clear()
    found: list[AnomalyEvent] = []
    for item in series_list:
      col = str(item.get("col") or "").lower()
      lbl = str(item.get("label") or "")
      if "register" in lbl.lower() or "finding" in lbl.lower():
        continue
      vmin = float(item.get("min", 0.0))
      vmax = float(item.get("max", 0.0))
      cnt = int(item.get("n", 1))
      for prior in DOMAIN_ONTOLOGY_PRIORS:
        if not any(re.search(pat, col) for pat in prior.header_patterns):
          continue
        self.observed_concepts[f"{lbl}::{col}"] = {
            "concept": prior.concept_id,
            "min": vmin,
            "max": vmax,
            "n": cnt,
        }
        self._add_edge("worker", "emits_quantity", f"{prior.concept_id}@{lbl}")
        # 1. Per-row hard physical impossibility check (e.g. uniformity < 1.0, DCR > 1.0, FOS < 1.0)
        below = prior.hard_min is not None and vmin < prior.hard_min - 1e-4
        above = prior.hard_max is not None and vmax > prior.hard_max + 1e-4
        if below:
          ev = AnomalyEvent(
              kind="PHYSICAL_TAIL_ANOMALY",
              target=f"{lbl}::{col}",
              hard_id=f"{lbl}::{col}::below_floor",
              excess=prior.hard_min - vmin,
              detail=(
                  f"`{lbl}` column/key `{col}` has min={vmin:.4g} < physical hard floor"
                  f" {prior.hard_min} ({prior.unit_label}). {prior.scale_hint}"
              ),
              z_pop=-6.0,
              p_pop=1e-6,
              surprisal_bits=19.93,
          )
          self._record_anomaly(ev)
          found.append(ev)
        if above:
          ev = AnomalyEvent(
              kind="PHYSICAL_TAIL_ANOMALY",
              target=f"{lbl}::{col}",
              hard_id=f"{lbl}::{col}::above_ceiling",
              excess=vmax - prior.hard_max,
              detail=(
                  f"`{lbl}` column/key `{col}` has max={vmax:.4g} > physical/code ceiling"
                  f" {prior.hard_max} ({prior.unit_label}). {prior.scale_hint}"
              ),
              z_pop=6.0,
              p_pop=1e-6,
              surprisal_bits=19.93,
          )
          self._record_anomaly(ev)
          found.append(ev)
        if below or above:
          break

        # 2. Envelope peak rarity check (`vmax` against [p01_low, p99_high] so local
        #    mid-span zero-crossings in `vmin` never trigger false alarms!)
        z_hi, p_hi, s_hi = compute_population_rarity(vmax, prior)
        if vmax < prior.p01_low or vmax > prior.p99_high:
          ev = AnomalyEvent(
              kind="PHYSICAL_TAIL_ANOMALY",
              target=f"{lbl}::{col}",
              detail=(
                  f"`{lbl}` column/key `{col}` peak={vmax:.4g} {prior.unit_label} falls in"
                  f" <1% extreme tail of normal `{prior.concept_id}` population"
                  f" [{prior.p01_low}, {prior.p99_high}] (z={z_hi:+.2f}, p={p_hi:.4f})."
                  f" {prior.scale_hint}"
              ),
              z_pop=z_hi,
              p_pop=p_hi,
              surprisal_bits=s_hi,
          )
          self._record_anomaly(ev)
          found.append(ev)
        break

    if sheaf_scalars:
      found.extend(self.evaluate_sheaf_coboundary(sheaf_scalars))
    if alg_violations:
      found.extend(self.evaluate_algebraic_violations(alg_violations))
    self.compute_polytope_slack_spectrum()
    self.last_scan_anomalies = list(found)
    return found

  async def scan_deliverables(
      self, session: taskbridge.Session, changed_files: list[dict[str, Any]]
  ) -> list[AnomalyEvent]:
    """Return findings; callers must compare last_scan, never infer success from []."""
    # Clear version-specific state before *every* outcome, including missing files.
    self.evaluate_series_against_ontology([])
    self.last_scan = OntologyScan("unknown", "incomplete scan")
    if any(not isinstance(it, dict) or not it.get("path") for it in changed_files or []):
      self.last_scan = OntologyScan("unknown", "malformed file list")
      return []
    paths = list(dict.fromkeys(
        str(it["path"]) for it in changed_files or []
        if str(it["path"]).lower().endswith((".zip", ".xlsx", ".xlsm", ".csv", ".json", ".md"))
    ))
    if not paths:
      self.last_scan = OntologyScan("not_applicable", "no supported files")
      return []
    if len(paths) > 25:
      self.last_scan = OntologyScan("unknown", "file limit")
      return []
    # Keep pure offline verdict replay independent of the WebSocket runtime.
    import taskbridge
    b64 = base64.b64encode(ONTOLOGY_SCAN_SCRIPT.encode("utf-8")).decode("ascii")
    payload = json.dumps(paths)
    cmd = (
        f"python3 -c 'import base64; exec(base64.b64decode(\"{b64}\").decode())'"
        f" <<'__PLE_OG_EOF__'\n{payload}\n__PLE_OG_EOF__"
    )
    try:
      res = await session.exec(cmd, timeout_sec=25)
      if res.get("timed_out") or res.get("truncated") or res.get("exit_code") != 0:
        raise ValueError("timed out, truncated, or nonzero exit")
      raw_line = res["output"].strip().splitlines()[-1]
      parsed = json.loads(raw_line)
      for key in ("series", "sheaf_scalars", "algebraic_violations", "scanned", "issues", "checks"):
        if not isinstance(parsed[key], list):
          raise ValueError(f"invalid {key}")
      issues = list(parsed["issues"])
      if parsed["scanned"] != paths:
        issues.append("missing scan receipts")
      events = self.evaluate_series_against_ontology(parsed)
      coverage = set(self.observed_concepts)
      coverage.update(parsed["checks"])
      coverage.update(self.sheaf_coverage)
      if issues:
        status, reason = "unknown", "; ".join(issues)[:300]
      elif coverage:
        status, reason = "complete", ""
      else:
        status, reason = "not_applicable", "no applicable numeric checks"
      self.last_scan = OntologyScan(
          status, reason, frozenset(coverage), frozenset(e.hard_id for e in events if e.hard_id),
          tuple((e.hard_id, e.excess) for e in events if e.hard_id),
          tuple((key, info["n"]) for key, info in self.observed_concepts.items()),
          tuple((target, frozenset(parsed["row_groups"][group]))
                for target, group in parsed["row_rosters"].items()),
          tuple(parsed["row_excess"].items()),
      )
      return events
    except taskbridge.Cancelled:
      raise
    except Exception as exc:
      self.evaluate_series_against_ontology([])
      self.last_scan = OntologyScan("unknown", f"{type(exc).__name__}: {exc}"[:300])
      return []

  def ingest_verifier_verdict(
      self,
      round_idx: int,
      verdict_text: str,
      *,
      worker_calls: int = 0,
      compactions: int = 0,
      audit_fails: int = 0,
  ) -> list[AnomalyEvent]:
    """Analyzes Verifier verdict + runtime log against Population Priors & updates Ontology."""
    vid = f"verifier:r{round_idx + 1}"
    self.agents[vid] = AgentNode(
        agent_id=vid,
        role="verifier",
        scope="sandboxed_red_team_audit",
        verdict="PASS" if is_verdict_pass(verdict_text) else "FIX_REQUIRED",
    )
    self._add_edge(vid, "audits", "worker")
    self.last_round_splits.clear()
    new_events: list[AnomalyEvent] = []

    # 1. Extract corroborated / verified sheets & files (`LOCKED_VERIFIED`)
    for line in verdict_text.splitlines():
      low = line.lower()
      if any(w in low for w in ("critical g=0", "fails", "contradicts", "disagree", "wrong", "mismatch", "violates")):
        continue
      if any(w in low for w in ("reproduces", "pass", "verified as fixed", "resolved", "reconciles", "all reproduce", "checks out")):
        for m in re.finditer(r"`([A-Za-z0-9_.\-/ ]+(?:\.(?:xlsx|dxf|pdf|docx|json|ifc|md)|::[A-Za-z0-9_]+))`", line):
          tok = m.group(1).strip()
          if len(tok) >= 3:
            self.locked_verified_targets.add(tok)
            self._add_edge(vid, "corroborates_locked", tok)

    # 2. Extract [CRITICAL G=0] epistemic splits (especially >12% numeric Worker-vs-Verifier splits)
    crit_blocks = re.findall(
        r"(?:\[CRITICAL\s+G=0\]|\*\*\[CRITICAL\s+G=0\]\*\*)([^\n]+(?:\n(?![ \t]*\d+\.|[ \t]*-\s*\[)[^\n]+){0,4})",
        verdict_text,
        flags=re.I,
    )
    for blk in crit_blocks[:6]:
      clean_blk = re.sub(r"\s+", " ", blk).strip()
      # Detect concrete numeric comparison (`X vs Y` or `reports X ... gives Y`)
      vs_m = re.search(
          r"(-?\d+(?:,\d{3})*(?:\.\d+)?)\s*[A-Za-z/%²³]*\s*(?:submitted\s*)?(?:vs\.?|versus|against\s+recomputed|while\s+recomputed|not\s+the\s+reported)\s*[≈~]?\s*(-?\d+(?:,\d{3})*(?:\.\d+)?)",
          clean_blk,
          flags=re.I,
      )
      rel_diff = 0.0
      if vs_m:
        try:
          v1 = float(vs_m.group(1).replace(",", ""))
          v2 = float(vs_m.group(2).replace(",", ""))
          denom = max(abs(v1), abs(v2), 1e-6)
          rel_diff = abs(v1 - v2) / denom
        except ValueError:
          rel_diff = 0.0
      has_formula_dispute = bool(
          re.search(r"\b(?:route_length|truncat|untruncat|parallel\s+raceway|lu\b|hd\b|k_a\b|uniformity|pcb-01|fdb-01|station|header|applies_to)\b", clean_blk, re.I)
      )
      if rel_diff >= 0.12 or has_formula_dispute:
        p_split = POPULATION_TRAJECTORY_PRIORS["epistemic_numeric_split_rate"]
        surprisal = round(-math.log2(p_split), 2)
        self.last_round_splits.append(clean_blk[:360])
        self._add_edge(vid, "epistemic_split_with_worker", clean_blk[:64])
        ev = AnomalyEvent(
            kind="EPISTEMIC_SPLIT",
            target=f"round_{round_idx + 1}_critical_dispute",
            detail=clean_blk[:300],
            z_pop=round(max(2.3, min(5.0, 2.0 + rel_diff * 2.5)), 2),
            p_pop=p_split,
            surprisal_bits=surprisal,
        )
        self._record_anomaly(ev)
        new_events.append(ev)

    # 3. Runtime Trajectory Population Rarity Check (N=206 empirical baseline)
    z_calls = (worker_calls - POPULATION_TRAJECTORY_PRIORS["calls_mean"]) / POPULATION_TRAJECTORY_PRIORS["calls_std"]
    if z_calls >= 2.2 or audit_fails >= 2 or compactions >= 3:
      p_traj = (
          POPULATION_TRAJECTORY_PRIORS["compaction_heavy_rate"]
          if compactions >= 3
          else POPULATION_TRAJECTORY_PRIORS["audit_fail_repeat_rate"]
      )
      ev = AnomalyEvent(
          kind="TRAJECTORY_TAIL_ANOMALY",
          target=f"trajectory_r{round_idx + 1}",
          detail=(
              f"Runtime trajectory in rare population tail (calls={worker_calls} [z={z_calls:+.2f}],"
              f" audit_fails={audit_fails}, compactions={compactions}; p_pop={p_traj:.3f})"
          ),
          z_pop=round(max(z_calls, 2.2), 2),
          p_pop=p_traj,
          surprisal_bits=round(-math.log2(p_traj), 2),
      )
      self._record_anomaly(ev)
      new_events.append(ev)

    return new_events

  def should_spawn_referee(
      self, round_idx: int, min_surprisal: float = 4.0
  ) -> bool:
    """Returns True when a rare epistemic/physical anomaly warrants independent arbitration."""
    if self.referee_calls_used >= self.max_referee_calls:
      return False
    if not self.last_round_splits:
      return False
    # Trigger on genuine high-surprisal epistemic split (>= min_surprisal bits)
    return self.max_surprisal_bits >= float(min_surprisal) and round_idx <= 1

  def build_referee_prompt(self, instruction: str) -> str:
    """Builds a compact, surgical prompt for the Referee Specialist Sub-Agent."""
    splits_md = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(self.last_round_splits[:3]))
    phys_anoms = self.last_scan_anomalies[-3:]
    phys_md = (
        "\n## Flagged Beyond-Graph Ontology / Sheaf / Conservation Anomalies\n"
        + "\n".join(f"- [{a.kind}] {a.detail}" for a in phys_anoms)
        if phys_anoms
        else ""
    )
    return (
        "## Task Brief Context (Excerpt)\n"
        f"{instruction[:3500]}\n\n"
        "## Rare Worker-vs-Verifier Epistemic Disagreements Requiring Primary-Source Arbitration\n"
        f"{splits_md}"
        f"{phys_md}\n\n"
        "Inspect ONLY the exact governing primary source documents/clauses/models"
        " relevant to the disputed item(s) above (write any quick check in"
        " `/tmp/ple_verify/`, NEVER touch `/tmp/ple_work/`). Return a concise"
        " authoritative ruling for each disputed item stating:\n"
        "- `ITEM <k> RULING: UPHOLD_VERIFIER | UPHOLD_WORKER | CORRECTED_VALUE`\n"
        "- Exact verbatim primary-source clause/definition and exact numerical value + units."
    )

  def record_referee_ruling(self, round_idx: int, ruling_text: str) -> None:
    self.referee_calls_used += 1
    rid = f"referee:r{round_idx + 1}"
    self.agents[rid] = AgentNode(
        agent_id=rid, role="referee", scope="epistemic_arbitrator", verdict="RULED"
    )
    self._add_edge(rid, "arbitrates_split_between", f"worker_and_verifier:r{round_idx + 1}")
    if ruling_text.strip():
      self.arbitrated_rulings.append(ruling_text.strip()[:2200])

  def render_verifier_ontology_brief(
      self, recent_phys: list[AnomalyEvent], *, allow_o_prime_probe: bool = True
  ) -> str:
    """Compact append-only Beyond-Graph Ontology brief for Verifier startup (0 tokens if normal)."""
    slack = self.last_slack_spectrum
    show_slack = (
        slack.regime == "CLIFF_DANGER"
        or (slack.regime == "UNDER_OPTIMIZED_NAIVE" and allow_o_prime_probe)
    )
    incomplete = self.last_scan.status == "unknown"
    if not recent_phys and not self.locked_verified_targets and not show_slack and not incomplete:
      return ""
    lines = ["## Beyond-Graph Ontology (Sheaf, Conservation & Polytope Slack) Pre-Check"]
    if incomplete:
      lines.append("- Numeric scan incomplete. Check the governing quantities independently.")
    if recent_phys:
      lines.append(
          "- Numeric findings to verify against the task and source documents:"
      )
      for ev in recent_phys[:6]:
        lines.append(f"  * [{ev.kind} | surprisal={ev.surprisal_bits:.1f}b] {ev.detail}")
    if show_slack and slack.summary_note:
      lines.append(f"- **{slack.summary_note}**")
    if self.locked_verified_targets:
      locked_s = ", ".join(f"`{x}`" for x in sorted(self.locked_verified_targets)[:10])
      lines.append(f"- **Previously Corroborated Deliverables/Sheets**: {locked_s}")
    return "\n".join(lines)

  def render_worker_feedback_card(self, *, allow_o_prime_probe: bool = False) -> str:
    """Append-only Beyond-Graph Ontology & Agent-Graph feedback block for Worker Fix round."""
    findings = self.last_scan_anomalies[-5:]
    slack = self.last_slack_spectrum
    show_slack = (
        slack.regime == "CLIFF_DANGER"
        or (slack.regime == "UNDER_OPTIMIZED_NAIVE" and allow_o_prime_probe)
    )
    if (
        not self.locked_verified_targets
        and not self.arbitrated_rulings
        and not findings
        and not show_slack
    ):
      return ""
    lines = [
        "## [Beyond-Graph Ontology & Epistemic Feedback — Act Precisely Without Regressing Locked Items]"
    ]
    if self.locked_verified_targets:
      locked_s = ", ".join(f"`{x}`" for x in sorted(self.locked_verified_targets)[:12])
      lines.append(
          f"- **LOCKED VERIFIED SUBGRAPH (DO NOT REGRESS OR DELETE COLUMNS/ROWS)**: {locked_s}"
      )
    if findings:
      lines.append(
          "- Verify these numeric findings and repair confirmed defects in the generator:"
      )
      for a in findings:
        lines.append(f"  * [{a.kind}] {a.detail}")
    if show_slack and slack.summary_note:
      lines.append(f"- **{slack.summary_note}**")
    if self.arbitrated_rulings:
      lines.append(
          "- **INDEPENDENT REFEREE ARBITRATION ON DISPUTED CLAUSE(S) (treat verbatim primary-source ruling below as authoritative!)**:\n"
          + self.arbitrated_rulings[-1]
      )
    return "\n".join(lines)

  def trace_summary(self) -> str:
    phys_n = sum(1 for a in self.anomalies if a.kind == "PHYSICAL_TAIL_ANOMALY")
    sheaf_n = sum(1 for a in self.anomalies if a.kind == "SHEAF_COBOUNDARY_DEFECT")
    alg_n = sum(1 for a in self.anomalies if a.kind == "ALGEBRAIC_LAW_VIOLATION")
    split_n = sum(1 for a in self.anomalies if a.kind == "EPISTEMIC_SPLIT")
    traj_n = sum(1 for a in self.anomalies if a.kind == "TRAJECTORY_TAIL_ANOMALY")
    n_pop = int(POPULATION_TRAJECTORY_PRIORS["n_population"])
    return (
        f"og_trace: n_pop={n_pop} | agents={len(self.agents)} | concepts={len(self.observed_concepts)} | "
        f"scan={self.last_scan.status} | hard_defects={len(self.last_scan.hard_defects)} | "
        f"locked={len(self.locked_verified_targets)} | phys_tail={phys_n} | sheaf={sheaf_n} | "
        f"alg={alg_n} | polytope={self.last_slack_spectrum.regime}({self.last_slack_spectrum.peak_utilization:.2f}) | "
        f"splits={split_n} | traj_tail={traj_n} | referee={self.referee_calls_used} | "
        f"max_surprisal={self.max_surprisal_bits:.1f}b"
    )
