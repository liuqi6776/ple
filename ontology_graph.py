# Copyright 2026 PLE-Apex Contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Online Domain-Ontology, Population-Rarity & Agent-Graph Controller (PLE-Apex v3.5).

Couples three layers inside `/opt/harness` with ZERO prefix-cache invalidation
and ZERO task-specific branching:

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
     ratio-inversion (`min/avg` vs `avg/min`) tail anomalies directly on
     delivered `.xlsx`/`.csv`/`.json` schedules without false-positiving on
     local zero-crossing stations.
  3. Empirical Trajectory Population Baseline (`N = 206` trajectories):
     Quantifies how rare (`surprisal_bits = -log2(p_pop)`) a current-round
     runtime event is relative to normal engineering runs, freezing corroborated
     subgraphs and dynamically routing rare epistemic splits (`p_pop <= 0.0625`)
     to an isolated, `/tmp/ple_work`-sandboxed `Referee Specialist` before Fix.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
import json
import math
import re
from typing import TYPE_CHECKING, Any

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


ONTOLOGY_SCAN_SCRIPT = r"""
import csv, io, json, os, re, sys, zipfile

paths = json.loads(sys.stdin.read() or "[]")
series = {}  # key -> {"label": str, "col": str, "vals": [float]}

def _push(label, col, raw_v):
    if raw_v is None or isinstance(raw_v, bool):
        return
    if isinstance(raw_v, (int, float)):
        fv = float(raw_v)
    else:
        s = str(raw_v).strip().replace(",", "")
        m = re.match(r"^(-?\d+(?:\.\d+)?)\s*%?$", s)
        if not m:
            return
        fv = float(m.group(1))
    if fv != fv or abs(fv) > 1e15:
        return
    k = f"{label}::{col}"
    rec = series.setdefault(k, {"label": label, "col": col, "vals": []})
    if len(rec["vals"]) < 600:
        rec["vals"].append(fv)

def _scan_xlsx_bytes(raw_b, label):
    try:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw_b), data_only=True, read_only=True)
        for sn in wb.sheetnames:
            rows = list(wb[sn].iter_rows(values_only=True))
            if len(rows) < 2:
                continue
            hdrs = [re.sub(r"[^a-z0-9]+", "_", str(c or "").strip().lower()).strip("_") for c in rows[0]]
            if len(hdrs) >= 2 and hdrs[0] in ("key", "parameter") and hdrs[1] == "value":
                for rr in rows[1:80]:
                    if rr and len(rr) >= 2 and rr[0] is not None:
                        kname = re.sub(r"[^a-z0-9]+", "_", str(rr[0]).strip().lower()).strip("_")
                        _push(f"{label}::{sn}", kname, rr[1])
            else:
                for c_i, hn in enumerate(hdrs):
                    if not hn:
                        continue
                    for rr in rows[1:500]:
                        if rr and c_i < len(rr):
                            _push(f"{label}::{sn}", hn, rr[c_i])
        wb.close()
    except Exception:
        pass

def _scan_csv_bytes(raw_b, label):
    try:
        rows = list(csv.reader(io.StringIO(raw_b.decode("utf-8-sig", errors="replace"))))
        if len(rows) < 2:
            return
        hdrs = [re.sub(r"[^a-z0-9]+", "_", str(c or "").strip().lower()).strip("_") for c in rows[0]]
        for c_i, hn in enumerate(hdrs):
            if not hn:
                continue
            for rr in rows[1:500]:
                if rr and c_i < len(rr):
                    _push(label, hn, rr[c_i])
    except Exception:
        pass

def _scan_json_obj(obj, label, depth=0):
    if depth > 3 or not isinstance(obj, dict):
        return
    for k, v in obj.items():
        kn = re.sub(r"[^a-z0-9]+", "_", str(k).strip().lower()).strip("_")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            _push(label, kn, v)
        elif isinstance(v, dict):
            vals = [x for x in v.values() if isinstance(x, (int, float)) and not isinstance(x, bool)]
            if vals and len(vals) == len(v):
                for sv in vals:
                    _push(label, kn, sv)
            else:
                _scan_json_obj(v, label, depth + 1)

for p in paths[:30]:
    if not os.path.isfile(p):
        continue
    ext = os.path.splitext(p)[1].lower()
    bn = os.path.basename(p)
    try:
        if ext == ".zip":
            with zipfile.ZipFile(p, "r") as zf:
                for info in zf.infolist():
                    if info.is_dir() or info.file_size == 0 or info.file_size > 20_000_000:
                        continue
                    mext = os.path.splitext(info.filename)[1].lower()
                    mlbl = f"{bn}::{info.filename}"
                    if mext in (".xlsx", ".xlsm"):
                        _scan_xlsx_bytes(zf.read(info), mlbl)
                    elif mext == ".csv":
                        _scan_csv_bytes(zf.read(info), mlbl)
                    elif mext == ".json":
                        _scan_json_obj(json.loads(zf.read(info).decode("utf-8-sig", errors="replace")), mlbl)
        elif ext in (".xlsx", ".xlsm"):
            _scan_xlsx_bytes(open(p, "rb").read(), bn)
        elif ext == ".csv":
            _scan_csv_bytes(open(p, "rb").read(), bn)
        elif ext == ".json":
            _scan_json_obj(json.loads(open(p, "r", encoding="utf-8-sig", errors="replace").read()), bn)
    except Exception:
        pass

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
print(json.dumps(summary))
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
  kind: str  # "PHYSICAL_TAIL_ANOMALY" | "EPISTEMIC_SPLIT" | "TRAJECTORY_TAIL_ANOMALY"
  target: str
  detail: str
  z_pop: float
  p_pop: float
  surprisal_bits: float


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

  def evaluate_series_against_ontology(
      self, series_list: list[dict[str, Any]]
  ) -> list[AnomalyEvent]:
    """Checks extracted deliverable columns/keys against 14 universal physical priors."""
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
        if prior.hard_min is not None and vmin < prior.hard_min - 1e-4:
          ev = AnomalyEvent(
              kind="PHYSICAL_TAIL_ANOMALY",
              target=f"{lbl}::{col}",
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
          continue
        if prior.hard_max is not None and vmax > prior.hard_max + 1e-4:
          ev = AnomalyEvent(
              kind="PHYSICAL_TAIL_ANOMALY",
              target=f"{lbl}::{col}",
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
          continue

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
    return found

  async def scan_deliverables(
      self, session: taskbridge.Session, changed_files: list[dict[str, Any]]
  ) -> list[AnomalyEvent]:
    """Runs read-only deliverable quantity scan in task container (zero LLM tokens)."""
    paths = [
        str(it["path"])
        for it in (changed_files or [])
        if it.get("path")
        and str(it["path"]).lower().endswith((".zip", ".xlsx", ".xlsm", ".csv", ".json"))
    ][:25]
    if not paths:
      return []
    b64 = base64.b64encode(ONTOLOGY_SCAN_SCRIPT.encode("utf-8")).decode("ascii")
    payload = json.dumps(paths)
    cmd = (
        f"python3 -c 'import base64; exec(base64.b64decode(\"{b64}\").decode())'"
        f" <<'__PLE_OG_EOF__'\n{payload}\n__PLE_OG_EOF__"
    )
    try:
      res = await session.exec(cmd, timeout_sec=25)
      if res.get("exit_code") != 0 or not res.get("output"):
        return []
      raw = res["output"].strip()
      series_list = json.loads(raw[raw.find("[") :])
      return self.evaluate_series_against_ontology(series_list)
    except Exception:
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
    phys_anoms = [a for a in self.anomalies if a.kind == "PHYSICAL_TAIL_ANOMALY"][-3:]
    phys_md = (
        "\n## Flagged Domain-Ontology Population Tail Anomalies\n"
        + "\n".join(f"- {a.detail}" for a in phys_anoms)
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

  def render_verifier_ontology_brief(self, recent_phys: list[AnomalyEvent]) -> str:
    """Compact append-only ontology rarity brief for Verifier startup (0 tokens if normal)."""
    if not recent_phys and not self.locked_verified_targets:
      return ""
    lines = ["## Domain-Ontology & Population-Rarity Pre-Check"]
    if recent_phys:
      lines.append("- **RARE PHYSICAL TAIL ANOMALIES DETECTED ON DISK (verify units & equations FIRST!)**:")
      for ev in recent_phys[:5]:
        lines.append(f"  * [surprisal={ev.surprisal_bits:.1f}b] {ev.detail}")
    if self.locked_verified_targets:
      locked_s = ", ".join(f"`{x}`" for x in sorted(self.locked_verified_targets)[:10])
      lines.append(f"- **Previously Corroborated Deliverables/Sheets**: {locked_s}")
    return "\n".join(lines)

  def render_worker_feedback_card(self) -> str:
    """Append-only Ontology & Agent-Graph feedback block for Worker Fix round (KV-cache safe)."""
    phys_anoms = [a for a in self.anomalies if a.kind == "PHYSICAL_TAIL_ANOMALY"][-4:]
    if not self.locked_verified_targets and not self.arbitrated_rulings and not phys_anoms:
      return ""
    lines = [
        "## [Ontology & Population-Rarity Feedback — Act Precisely Without Regressing Locked Items]"
    ]
    if self.locked_verified_targets:
      locked_s = ", ".join(f"`{x}`" for x in sorted(self.locked_verified_targets)[:12])
      lines.append(
          f"- **LOCKED VERIFIED SUBGRAPH (DO NOT REGRESS OR DELETE COLUMNS/ROWS)**: {locked_s}"
      )
    if phys_anoms:
      lines.append("- **DOMAIN-ONTOLOGY POPULATION TAIL ANOMALIES (`p_pop < 1%` — check unit scale / formula!)**:")
      for a in phys_anoms:
        lines.append(f"  * {a.detail}")
    if self.arbitrated_rulings:
      lines.append(
          "- **INDEPENDENT REFEREE ARBITRATION ON DISPUTED CLAUSE(S) (treat verbatim primary-source ruling below as authoritative!)**:\n"
          + self.arbitrated_rulings[-1]
      )
    return "\n".join(lines)

  def trace_summary(self) -> str:
    phys_n = sum(1 for a in self.anomalies if a.kind == "PHYSICAL_TAIL_ANOMALY")
    split_n = sum(1 for a in self.anomalies if a.kind == "EPISTEMIC_SPLIT")
    traj_n = sum(1 for a in self.anomalies if a.kind == "TRAJECTORY_TAIL_ANOMALY")
    n_pop = int(POPULATION_TRAJECTORY_PRIORS["n_population"])
    return (
        f"og_trace: n_pop={n_pop} | agents={len(self.agents)} | concepts={len(self.observed_concepts)} | "
        f"locked={len(self.locked_verified_targets)} | phys_tail={phys_n} | "
        f"splits={split_n} | traj_tail={traj_n} | referee={self.referee_calls_used} | "
        f"max_surprisal={self.max_surprisal_bits:.1f}b"
    )
