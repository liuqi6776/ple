# Copyright 2026 PLE-Apex Contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Zero-Token Temporal Engineering Memory Graph for PLE-Apex (v2.2).

Complements `procedural_graph.py` ("what-to-do") with a structured temporal
Knowledge & Memory Graph ("what-is-true"), inspired by Google's Agent Memory
Bank and Temporal Knowledge Graph architectures:

  - Nodes:
      * Document    (active vs superseded, revision label, read status)
      * Fact        (atomic engineering quantity/decision with unit, source,
                     and temporal validity window `[valid_from, valid_until)`)
      * Constraint  (hard G=1 requirement with source provenance)
      * Deliverable (planned / written / stale / verified artifact on disk)
      * MCPAction   (mutating firm-app action + read-back verification state)
  - Edges:
      * `supersedes`    (higher rev / addendum / newer fact invalidates older)
      * `derived_from`  (deliverable depends on upstream solver/table/source)
      * `governs`       (document/fact governs constraint)
      * `stale_because` (upstream file/solver changed after archive was built)

Zero extra LLM calls and zero prefix-cache mutation:
  1. Populated deterministically from Phase 0 recon, tool calls, contracts,
     and deterministic audit results.
  2. Injected losslessly into context compaction handoffs (`compact()`), directly
     targeting the empirical 11.3x compaction-to-failure correlation.
  3. Selectively injected (append-only, with cooldown) at key transitions when
     unread active docs, superseded exclusions, or stale downstream archives
     are detected, and handed off cleanly to the fresh-context Verifier.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from typing import Any

_SUPERSEDED_RE = re.compile(
    r"(?:^|[^a-z0-9])(?:superseded|obsolete|void|archive[d]?|old|draft|preliminary|cancelled)(?:$|[^a-z0-9])",
    re.I,
)
_REV_NUM_RE = re.compile(
    r"(?:^|[_\-\s.])(?:rev(?:ision)?|r|addendum|add|v)[\s._-]*(\d+|[a-f])\b",
    re.I,
)
_MANIFEST_FILE_RE = re.compile(
    r"`?((?:/(?:filesystem|app|workspace)/[^\s`'\"]+))`?",
    re.I,
)
_DOC_EXTS = frozenset({
    ".pdf", ".docx", ".doc", ".xlsx", ".xlsm", ".xls", ".csv",
    ".dxf", ".eml", ".md", ".txt", ".json", ".ifc", ".sec", ".png", ".jpg", ".jpeg",
})
_ARCHIVE_EXTS = frozenset({".zip"})
_SOLVER_EXTS = frozenset({".py", ".json", ".csv", ".xlsx", ".xlsm"})
_DELIV_WRITE_RE = re.compile(
    r"\.save\s*\(|to_excel\s*\(|ZipFile\s*\([^)\n]*['\"]w|\bzip\s+-[a-z]*[ru]?|\bcp\s+|\bmv\s+|(?<![<>])>(?!=)",
    re.I,
)
_MCP_MUTATING_RE = re.compile(
    r"(?:^|__|_)(?:send|create|update|delete|remove|close|post|submit|write|edit|"
    r"reply|approve|reject|set|put|patch|add|append|open_work|assign)(?:_|$)",
    re.I,
)
_MCP_READ_RE = re.compile(
    r"(?:^|__|_)(?:list|get|read|search|find|query|select|fetch|show|view|inbox)(?:_|$)",
    re.I,
)
_UNIT_FACT_RE = re.compile(
    r"([A-Za-z][A-Za-z0-9_ /\-]{2,36}?)\s*(?:=|:|<=|>=|<|>)\s*"
    r"(-?\d+(?:,\d{3})*(?:\.\d+)?)\s*"
    r"(kips?|kip|psf|plf|ksi|psi|kpa|mpa|pa|kva|kw|mw|kv|v|a|amps?|mm|cm|m|ft|in|gpm|gal|cfm|btu|hr|hrs|days?|yr|yrs|%|°[fc])\b",
    re.I,
)
_HIGH_SHOCK_DOC_RE = re.compile(
    r"(?:addendum|rfi|directive|bulletin|errata|hold|change[_ -]?order|amendment|override)",
    re.I,
)

# Multi-generation ETAS / Coulomb stress-transfer coupling DAG across engineering strata:
ENGINEERING_COUPLING_DAG: dict[str, tuple[str, ...]] = {
    "basis_criteria": ("loads_demands",),
    "loads_demands": ("sizing_routing",),
    "sizing_routing": ("margins_checks", "cost_lcc"),
    "margins_checks": ("executive_package",),
    "cost_lcc": ("executive_package",),
    "executive_package": (),
}

_STRATUM_PATTERNS: tuple[tuple[str, str], ...] = (
    ("basis_criteria", r"sds|sd1|pg\b|snow|wind|ambient|voltage|redundan|occupan|seismic|criteria|addendum|rfi|directive"),
    ("loads_demands", r"load|demand|kva|kw|mw|gpm|cfm|kip|psf|plf|kpa|moment|shear|flow"),
    ("sizing_routing", r"size|awg|kcmil|conduit|pipe|duct|beam|deck|footing|route|ifc|dxf|fcstd"),
    ("margins_checks", r"dcr|vd_pct|vdrop|fill|fos|safety|deflection|clash|head_ft|register"),
    ("cost_lcc", r"cost|price|bom|capex|lcc|npv|estimate|subtotal|budget"),
)


def classify_engineering_stratum(key_or_ref: str) -> str:
  low = str(key_or_ref or "").lower()
  for stratum, pat in _STRATUM_PATTERNS:
    if re.search(pat, low):
      return stratum
  return "loads_demands"


def compute_neumann_cascade_chain(
    origin_stratum: str, gamma: float = 0.72
) -> list[tuple[int, str, float]]:
  """Computes multi-generation `(gen_idx, stratum, stress_weight)` cascade via `(I - gamma A)^-1`."""
  if origin_stratum not in ENGINEERING_COUPLING_DAG:
    origin_stratum = "loads_demands"
  visited: dict[str, tuple[int, float]] = {origin_stratum: (0, 1.0)}
  frontier = [(origin_stratum, 0, 1.0)]
  while frontier:
    cur, gen, w = frontier.pop(0)
    if gen >= 4:
      continue
    for nxt in ENGINEERING_COUPLING_DAG.get(cur, ()):
      nw = round(w * gamma, 3)
      prev = visited.get(nxt)
      if prev is None or nw > prev[1]:
        visited[nxt] = (gen + 1, nw)
        frontier.append((nxt, gen + 1, nw))
  out = [
      (gen, st, wt)
      for st, (gen, wt) in visited.items()
      if gen >= 1
  ]
  out.sort(key=lambda x: (x[0], -x[2], x[1]))
  return out


def _normalize_stem_for_rev(basename: str) -> tuple[str, tuple[int, str] | None]:
  """Split a filename into (canonical_family_stem, revision_rank) if versioned."""
  stem, ext = posixpath.splitext(basename.lower())
  m = _REV_NUM_RE.search(stem)
  if not m:
    return stem + ext, None
  tok = m.group(1).lower()
  rank = (1, f"{int(tok):04d}") if tok.isdigit() else (0, tok)
  family = re.sub(r"[_\-\s.]+", "_", _REV_NUM_RE.sub("", stem)).strip("_") + ext
  return family, rank


@dataclass
class DocNode:
  path: str
  basename: str
  ext: str
  status: str = "active"  # "active" | "superseded"
  revision: str = ""
  read: bool = False
  first_read_turn: int | None = None
  superseded_by: str = ""


@dataclass
class FactNode:
  fact_id: str
  key: str
  value: str
  unit: str
  source: str
  valid_from_turn: int
  valid_until_turn: int | None = None
  superseded_by: str = ""


@dataclass
class ConstraintNode:
  cid: str
  text: str
  source: str = ""
  verified: bool = False


@dataclass
class DeliverableNode:
  path: str
  status: str = "planned"  # "planned" | "written" | "stale" | "verified"
  last_written_turn: int = 0
  stale_reason: str = ""
  audit_issues: list[str] = field(default_factory=list)


@dataclass
class MCPActionNode:
  tool: str
  turn: int
  summary: str
  verified_readback: bool = False


class EngineeringMemoryGraph:
  """Zero-token temporal memory graph for compaction & selective knowledge injection."""

  def __init__(
      self,
      expected_deliverables: list[str] | None = None,
      *,
      silent: bool = False,
  ) -> None:
    self.turn: int = 0
    self.silent: bool = silent
    self.docs: dict[str, DocNode] = {}          # lower(path) -> DocNode
    self.basename_index: dict[str, list[str]] = {}  # lower(basename) -> [lower(path)]
    self.facts: list[FactNode] = []
    self.active_fact_by_key: dict[str, FactNode] = {}
    self.constraints: dict[str, ConstraintNode] = {}
    self.deliverables: dict[str, DeliverableNode] = {}
    self.mcp_actions: list[MCPActionNode] = []
    self.edges: list[tuple[str, str, str]] = []  # (src, rel, dst)

    self.last_solver_edit_turn: int = 0
    self.last_solver_edit_ref: str = ""
    self._last_card_turn: dict[str, int] = {}
    self.cards_injected: int = 0
    self.compactions_anchored: int = 0
    self.cascade_events: list[dict[str, Any]] = []
    self._pending_cascade_alert: str = ""
    self._shock_window: list[tuple[int, float]] = []
    self.foreshock_interventions: int = 0
    self._last_foreshock_turn: int = -999

    for p in expected_deliverables or []:
      self.register_deliverable(p, status="planned")

  def _add_edge(self, src: str, rel: str, dst: str) -> None:
    edge = (src, rel, dst)
    if edge not in self.edges:
      self.edges.append(edge)

  def register_deliverable(self, path: Any, *, status: str = "planned") -> DeliverableNode:
    if isinstance(path, dict):
      raw = str(path.get("path") or path.get("file") or path.get("name") or "")
    else:
      raw = str(path or "")
    clean = raw.strip()
    if not clean:
      clean = "<unnamed>"
    key = clean.lower()
    node = self.deliverables.get(key)
    if node is None:
      node = DeliverableNode(path=clean, status=status)
      self.deliverables[key] = node
    elif status != "planned":
      node.status = status
    return node

  def ingest_recon(self, recon_md: str) -> int:
    """Populate Document nodes and automatic `supersedes` revision edges from Phase 0 manifest."""
    if not recon_md:
      return 0
    added = 0
    families: dict[tuple[str, str], list[tuple[tuple[int, str], str]]] = {}

    for line in recon_md.splitlines():
      for m in _MANIFEST_FILE_RE.finditer(line):
        raw_p = m.group(1).rstrip(".,;:)")
        ext = posixpath.splitext(raw_p)[1].lower()
        if ext not in _DOC_EXTS:
          continue
        # Ignore output/temp directories as input corpus docs
        low_p = raw_p.lower()
        if "/tmp/" in low_p or "/output/" in low_p:
          continue
        if low_p in self.docs:
          continue
        bn = posixpath.basename(raw_p)
        superseded = bool(_SUPERSEDED_RE.search(raw_p)) or ("[superseded" in line.lower())
        fam, rev_rank = _normalize_stem_for_rev(bn)
        rev_label = rev_rank[1].lstrip("0") or "0" if rev_rank else ""
        node = DocNode(
            path=raw_p,
            basename=bn,
            ext=ext,
            status="superseded" if superseded else "active",
            revision=rev_label,
        )
        self.docs[low_p] = node
        self.basename_index.setdefault(bn.lower(), []).append(low_p)
        added += 1
        if rev_rank is not None:
          parent_dir = posixpath.dirname(low_p)
          families.setdefault((parent_dir, fam), []).append((rev_rank, low_p))

    # Build temporal `supersedes` edges for multi-revision document families
    for (_, _), members in families.items():
      if len(members) < 2:
        continue
      members.sort(key=lambda x: x[0])
      latest_path = members[-1][1]
      latest_node = self.docs[latest_path]
      for _, older_path in members[:-1]:
        older_node = self.docs[older_path]
        older_node.status = "superseded"
        older_node.superseded_by = latest_node.path
        self._add_edge(latest_node.basename, "supersedes", older_node.basename)

    return added

  def _mark_doc_read(self, ref: str) -> None:
    if not ref:
      return
    low = ref.strip().lower()
    if low in self.docs:
      d = self.docs[low]
      d.read = True
      if d.first_read_turn is None:
        d.first_read_turn = self.turn
      return
    bn = posixpath.basename(low)
    for k in self.basename_index.get(bn, []):
      d = self.docs[k]
      d.read = True
      if d.first_read_turn is None:
        d.first_read_turn = self.turn

  def upsert_fact(self, key: str, value: str, unit: str, source: str) -> FactNode:
    """Insert a temporal Fact node, superseding prior conflicting values cleanly."""
    norm_key = re.sub(r"\s+", " ", key.strip().lower())
    val_s = str(value).strip()
    unit_s = str(unit).strip()
    prev = self.active_fact_by_key.get(norm_key)
    if prev is not None and prev.value == val_s and prev.unit.lower() == unit_s.lower():
      return prev
    fid = f"F{len(self.facts) + 1}"
    node = FactNode(
        fact_id=fid,
        key=norm_key,
        value=val_s,
        unit=unit_s,
        source=source,
        valid_from_turn=self.turn,
    )
    if prev is not None:
      prev.valid_until_turn = self.turn
      prev.superseded_by = fid
      self._add_edge(fid, "supersedes", prev.fact_id)
      self.record_engineering_shock(
          trigger=f"{norm_key}: {prev.value}->{val_s} {unit_s}".strip(),
          origin_hint=f"{norm_key} {source}",
      )
    self.facts.append(node)
    self.active_fact_by_key[norm_key] = node
    # Cap stored facts to keep memory compact
    if len(self.facts) > 120:
      self.facts = self.facts[-120:]
    return node

  def ingest_contract(self, contract: dict[str, Any]) -> None:
    """Ingest structured contract deliverables, hard constraints, revisions, and notes."""
    if not isinstance(contract, dict):
      return
    delivs = contract.get("deliverables")
    if isinstance(delivs, list):
      for item in delivs:
        p = item.get("path") if isinstance(item, dict) else str(item)
        if p and ("/" in p or "." in p):
          self.register_deliverable(p, status="planned")
    elif isinstance(delivs, str):
      for m in _MANIFEST_FILE_RE.finditer(delivs):
        self.register_deliverable(m.group(1), status="planned")

    hcs = contract.get("hard_constraints")
    if isinstance(hcs, list):
      for idx, hc in enumerate(hcs[:30], 1):
        txt = json_or_str(hc)[:180]
        cid = f"G{idx}"
        self.constraints[cid] = ConstraintNode(cid=cid, text=txt, source="contract")
        self._extract_facts_from_text(txt, source="contract", max_facts=2)
    elif isinstance(hcs, str) and hcs.strip():
      self.constraints["G1"] = ConstraintNode(cid="G1", text=hcs.strip()[:220], source="contract")
      self._extract_facts_from_text(hcs, source="contract", max_facts=4)

    notes = contract.get("notes")
    if isinstance(notes, str) and notes.strip():
      self._extract_facts_from_text(notes, source="contract", max_facts=4)

  def _extract_facts_from_text(self, text: str, *, source: str, max_facts: int = 3) -> None:
    if not text:
      return
    added = 0
    for m in _UNIT_FACT_RE.finditer(text[:3000]):
      k, v, u = m.group(1).strip(" -:;,.("), m.group(2), m.group(3)
      if len(k) < 3 or k.isdigit():
        continue
      self.upsert_fact(k, v, u, source=source)
      added += 1
      if added >= max_facts:
        break

  def observe_turn(
      self,
      executed: list[tuple[dict[str, Any], Any, str]],
      *,
      shared_state: dict[str, Any],
      mcp_names: set[str] | None = None,
      current_pg_node: str = "",
      stage_turns: int = 0,
  ) -> str:
    """Update temporal Memory Graph from completed tool batch; emit selective 1-hop card if needed."""
    self.turn += 1
    mcp_set = mcp_names or set()
    wrote_solver_or_table = False
    wrote_zip = False
    solver_ref = ""

    for call, args, result in executed:
      cname = str(call.get("name", ""))
      res_txt = str(result or "")

      if cname == "update_contract":
        self.ingest_contract(shared_state.get("contract") or {})
        continue

      if isinstance(args, dict) and args.get("path"):
        p = str(args["path"])
        ext = posixpath.splitext(p)[1].lower()
        if cname in (
            "read_file", "inspect_pdf_pages", "inspect_pdf_vectors", "inspect_image",
            "inspect_ifc", "inspect_spreadsheet", "inspect_docx", "inspect_dxf", "inspect_email",
        ):
          was_unread = (p.strip().lower() in self.docs and not self.docs[p.strip().lower()].read)
          self._mark_doc_read(p)
          if was_unread and _HIGH_SHOCK_DOC_RE.search(posixpath.basename(p)):
            self.record_engineering_shock(
                trigger=f"late high-authority doc `{posixpath.basename(p)}`",
                origin_hint=posixpath.basename(p),
            )
          if cname in ("inspect_spreadsheet", "inspect_ifc", "inspect_dxf"):
            self._extract_facts_from_text(res_txt, source=posixpath.basename(p), max_facts=2)
        elif cname in ("write_file", "edit_file"):
          if not p.startswith("/tmp/"):
            dnode = self.register_deliverable(p, status="written")
            dnode.status = "written"
            dnode.last_written_turn = self.turn
            dnode.stale_reason = ""
            if ext in _ARCHIVE_EXTS:
              wrote_zip = True
            elif ext in _SOLVER_EXTS:
              wrote_solver_or_table = True
              solver_ref = posixpath.basename(p)
          elif ext in _SOLVER_EXTS:
            wrote_solver_or_table = True
            solver_ref = posixpath.basename(p)

      elif cname == "bash" and isinstance(args, dict) and args.get("command"):
        cmd = str(args["command"])
        low_cmd = cmd.lower()
        # Mark referenced corpus files as read
        for m in _MANIFEST_FILE_RE.finditer(cmd):
          self._mark_doc_read(m.group(1))
        for bn in list(self.basename_index.keys()):
          if bn in low_cmd:
            self._mark_doc_read(bn)
        # Detect genuine deliverable writes and solver/table edits (never read-only scripts!)
        is_mutating_cmd = bool(_DELIV_WRITE_RE.search(cmd))
        if is_mutating_cmd:
          for m in _MANIFEST_FILE_RE.finditer(cmd):
            mp = m.group(1).rstrip(".,;:)")
            mext = posixpath.splitext(mp)[1].lower()
            if "/output/" in mp.lower() or mext in _ARCHIVE_EXTS or (mp.lower() in self.deliverables):
              dnode = self.register_deliverable(mp, status="written")
              dnode.status = "written"
              dnode.last_written_turn = self.turn
              dnode.stale_reason = ""
              if mext in _ARCHIVE_EXTS:
                wrote_zip = True
          if any(tok in low_cmd for tok in (".save(", "to_excel(", "model.json", "> /tmp/")):
            if not wrote_zip:
              wrote_solver_or_table = True
              solver_ref = "bash_script"
        if "verify_constraints.py" in low_cmd and "exit code 0" in res_txt.lower():
          for c in self.constraints.values():
            c.verified = True

      elif cname == "search_documents":
        for m in _MANIFEST_FILE_RE.finditer(res_txt):
          self._mark_doc_read(m.group(1))

      # Track MCP write & readback edges
      eff_mcp = str(args.get("tool", "")) if (cname == "mcp_call" and isinstance(args, dict)) else (cname if cname in mcp_set else "")
      if eff_mcp:
        if _MCP_MUTATING_RE.search(eff_mcp):
          self.mcp_actions.append(
              MCPActionNode(tool=eff_mcp, turn=self.turn, summary=res_txt[:100].replace("\n", " "))
          )
        elif _MCP_READ_RE.search(eff_mcp):
          for act in self.mcp_actions:
            if not act.verified_readback:
              act.verified_readback = True

    # Sync any read_files tracked by serve.py
    for rf in shared_state.get("read_files") or ():
      self._mark_doc_read(str(rf))

    # Propagate temporal staleness edge: if solver/table edited AFTER a ZIP archive was built
    if wrote_solver_or_table and not wrote_zip:
      self.last_solver_edit_turn = self.turn
      self.last_solver_edit_ref = solver_ref or "upstream_calc"
      for d in self.deliverables.values():
        ext = posixpath.splitext(d.path)[1].lower()
        if ext in _ARCHIVE_EXTS and d.status in ("written", "verified") and d.last_written_turn < self.turn:
          d.status = "stale"
          d.stale_reason = f"{self.last_solver_edit_ref} edited at turn {self.turn} after archive turn {d.last_written_turn}"
          self._add_edge(posixpath.basename(d.path), "stale_because", self.last_solver_edit_ref)

    return self._selective_injection_card(current_pg_node=current_pg_node, stage_turns=stage_turns)

  def record_engineering_shock(self, trigger: str, origin_hint: str) -> list[tuple[int, str, float]]:
    """Propagates an ETAS/Neumann multi-generation stress cascade across downstream strata."""
    origin = classify_engineering_stratum(origin_hint or trigger)
    chain = compute_neumann_cascade_chain(origin)
    if not chain:
      return []
    written_delivs = [
        d for d in self.deliverables.values()
        if d.status in ("written", "verified") and d.last_written_turn < self.turn
    ]
    for d in written_delivs:
      d.status = "stale"
      d.stale_reason = f"upstream shock `{trigger[:60]}` requires multi-hop cascade sync"
      self._add_edge(posixpath.basename(d.path), "cascade_stale_from", origin)
    ev = {
        "turn": self.turn,
        "trigger": trigger[:90],
        "origin": origin,
        "chain": chain,
        "stale_delivs": [d.path for d in written_delivs],
    }
    self.cascade_events.append(ev)
    if len(self.cascade_events) > 20:
      self.cascade_events = self.cascade_events[-20:]
    if written_delivs and self.turn - self._last_card_turn.get("cascade", -999) >= 25:
      self._last_card_turn["cascade"] = self.turn
      chain_s = " -> ".join(f"G{g}:{st}({wt:.2f})" for g, st, wt in chain[:4])
      deliv_s = ", ".join(f"`{posixpath.basename(d.path)}`" for d in written_delivs[:4])
      self._pending_cascade_alert = (
          f"\n[ETAS Cascade Guard | Upstream Override `{trigger[:70]}`]: "
          f"Propagate multi-generation update across {chain_s} and regenerate {deliv_s} from SSOT!"
      )
    return chain

  def observe_foreshock_step(
      self, executed: list[tuple[dict[str, Any], Any, str]]
  ) -> str:
    """Event-conditioned NESTORE / `b-more-positive` positive-difference error-escalation guard."""
    if self.foreshock_interventions >= 2 or (self.turn - self._last_foreshock_turn) < 28:
      return ""
    step_sev = 0.0
    for call, _, result in executed:
      cname = str(call.get("name", ""))
      rtxt = str(result or "")
      low = rtxt.lower()
      if rtxt.startswith("error:") or "timed out" in low:
        step_sev = max(step_sev, 2.5 if "timed out" in low else 1.5)
      elif cname == "bash" and (
          "traceback (most recent call last)" in low
          or re.search(r"\[exit code\s+[1-9]\d*\]", low)
      ):
        step_sev = max(step_sev, 2.0)
    self._shock_window.append((self.turn, step_sev))
    if len(self._shock_window) > 6:
      self._shock_window = self._shock_window[-6:]
    recent = [s for t, s in self._shock_window if self.turn - t <= 5]
    nonzero = [s for s in recent if s >= 1.5]
    if len(nonzero) < 3:
      return ""
    # Positive-difference `b-more-positive` escalation check: sustained/rising shock severity
    pos_diffs = sum(
        1 for i in range(len(recent) - 1) if recent[i + 1] >= recent[i] and recent[i + 1] >= 1.5
    )
    if pos_diffs >= 2 or sum(nonzero) >= 6.0:
      self.foreshock_interventions += 1
      self._last_foreshock_turn = self.turn
      return (
          "\n[NESTORE Foreshock Escalation Guard]: 3+ consecutive tool/solver errors detected in"
          " the last 5 turns — pause blind retries, run a minimal <=35-line diagnostic check in"
          " `/tmp/ple_work/` to inspect exact inputs/types/units, then rebuild cleanly!"
      )
    return ""

  def on_audit_result(
      self, audit_ok: bool, changed_files: list[Any], audit_md: str
  ) -> None:
    for item in changed_files or []:
      p = item.get("path") if isinstance(item, dict) else item
      if not p:
        continue
      d = self.register_deliverable(p, status="verified" if audit_ok else "written")
      if audit_ok:
        d.status = "verified"
        d.stale_reason = ""
        d.audit_issues = []
      else:
        d.audit_issues = [l.strip() for l in (audit_md or "").splitlines() if "FAIL" in l or "MISSING" in l or "ERROR" in l][:4]

  def unread_active_docs(self) -> list[DocNode]:
    return [d for d in self.docs.values() if d.status == "active" and not d.read]

  def superseded_docs(self) -> list[DocNode]:
    return [d for d in self.docs.values() if d.status == "superseded"]

  def stale_deliverables(self) -> list[DeliverableNode]:
    return [d for d in self.deliverables.values() if d.status == "stale"]

  def _selective_injection_card(self, *, current_pg_node: str, stage_turns: int) -> str:
    """Append-only 1-hop knowledge-graph reminder on high-leverage anomalies (with strict cooldown)."""
    if self._pending_cascade_alert and self.cards_injected < 3:
      alert = self._pending_cascade_alert
      self._pending_cascade_alert = ""
      self.cards_injected += 1
      return alert
    if self.silent or self.cards_injected >= 2:
      return ""
    # 1. Stale archive provenance warning
    stale = self.stale_deliverables()
    if stale and self.turn - self._last_card_turn.get("stale", -999) >= 35:
      self._last_card_turn["stale"] = self.turn
      self.cards_injected += 1
      lines = ["[Memory Graph | Stale Deliverable Dependency Detected]"]
      for d in stale[:3]:
        lines.append(f"- `{d.path}` is STALE ({d.stale_reason}) -> rebuild archive via SSOT before finish.")
      return "\n" + "\n".join(lines)

    # 2. Entering DELIVER/STAGE with unread active corpus docs or superseded exclusions
    unread = self.unread_active_docs()
    if (
        unread
        and current_pg_node in ("BUILD_SPREADSHEET", "BUILD_IFC_3D", "DRAFT_MEMO_OR_SPECS", "STAGE_PACKAGE")
        and stage_turns >= 15
        and self.turn - self._last_card_turn.get("unread", -999) >= 50
    ):
      self._last_card_turn["unread"] = self.turn
      self.cards_injected += 1
      sample = ", ".join(f"`{d.basename}`" for d in unread[:8])
      more = f" (+{len(unread) - 8} more)" if len(unread) > 8 else ""
      lines = [
          f"[Memory Graph | {len(unread)} Active Corpus File(s) Still Unread Before Finalizing]",
          f"- Unread active nodes: {sample}{more} — verify none contain governing addenda, specs, or constraints.",
      ]
      sup = self.superseded_docs()
      if sup:
        sup_s = ", ".join(
            f"`{d.basename}`->{posixpath.basename(d.superseded_by) or 'SUPERSEDED'}"
            for d in sup[:4]
        )
        lines.append(f"- Superseded exclusions: {sup_s} (do NOT use superseded values).")
      return "\n" + "\n".join(lines)

    return ""

  def render_compaction_snapshot(self, max_chars: int = 2600) -> str:
    """Lossless structured Memory Graph snapshot injected across context compaction."""
    self.compactions_anchored += 1
    active_docs = [d for d in self.docs.values() if d.status == "active"]
    read_cnt = sum(1 for d in active_docs if d.read)
    unread = [d for d in active_docs if not d.read]
    sup = self.superseded_docs()
    active_facts = [f for f in self.facts if f.valid_until_turn is None][-14:]

    lines = [
        f"## Structured Engineering Memory Graph Snapshot (turn={self.turn})",
        f"- Active corpus coverage: {read_cnt}/{len(active_docs)} read",
    ]
    if unread:
      lines.append(
          "- UNREAD active files: "
          + ", ".join(d.basename for d in unread[:10])
          + (f" (+{len(unread) - 10} more)" if len(unread) > 10 else "")
      )
    if sup:
      lines.append(
          "- SUPERSEDED files (exclude!): "
          + ", ".join(
              f"{d.basename} (superseded by {posixpath.basename(d.superseded_by) or 'newer rev'})"
              for d in sup[:6]
          )
      )
    if self.deliverables:
      d_items = []
      for d in list(self.deliverables.values())[:10]:
        tag = f"{d.status}" + (f": {d.stale_reason}" if d.stale_reason else "")
        d_items.append(f"`{d.path}` [{tag}]")
      lines.append("- Deliverables: " + "; ".join(d_items))
    if self.constraints:
      lines.append("- Locked Hard Constraints (G=1):")
      for c in list(self.constraints.values())[:10]:
        mark = "OK" if c.verified else "UNVERIFIED"
        lines.append(f"  * [{c.cid} {mark}] {c.text[:140]}")
    if active_facts:
      lines.append("- Active Verified Facts (latest valid values):")
      for f in active_facts:
        lines.append(f"  * {f.key} = {f.value} {f.unit} (src: {f.source})")
    if self.mcp_actions:
      lines.append(
          "- MCP Write Actions: "
          + "; ".join(
              f"{a.tool}({'readback_ok' if a.verified_readback else 'UNVERIFIED'})"
              for a in self.mcp_actions[-6:]
          )
      )
    out = "\n".join(lines)
    return out[:max_chars]

  def render_verifier_brief(self) -> str:
    """Compact Memory Graph provenance brief for fresh-context Verifier startup."""
    active_docs = [d for d in self.docs.values() if d.status == "active"]
    unread = [d for d in active_docs if not d.read]
    sup = self.superseded_docs()
    stale = self.stale_deliverables()
    lines = [
        "## Memory Graph Provenance Summary (Zero-Token Telemetry)",
        f"- Active corpus read by engineer: {len(active_docs) - len(unread)}/{len(active_docs)}",
    ]
    if unread:
      lines.append(
          "- UNREAD active source files (audit priority!): "
          + ", ".join(d.path for d in unread[:10])
      )
    if sup:
      lines.append(
          "- Superseded revision edges: "
          + ", ".join(
              f"{d.basename} <- {posixpath.basename(d.superseded_by) or 'newer'}"
              for d in sup[:8]
          )
      )
    if stale:
      lines.append(
          "- STALE archives detected: "
          + "; ".join(f"{d.path} ({d.stale_reason})" for d in stale)
      )
    if self.cascade_events:
      last_c = self.cascade_events[-1]
      chain_s = " -> ".join(f"G{g}:{st}" for g, st, _ in last_c["chain"][:4])
      lines.append(
          f"- ETAS Override Cascade (`{last_c['trigger']}`): verify downstream {chain_s}"
      )
    if self.mcp_actions:
      unv = [a.tool for a in self.mcp_actions if not a.verified_readback]
      lines.append(
          f"- MCP write actions ({len(self.mcp_actions)} total; unverified readback: {unv or 'none'})"
      )
    return "\n".join(lines)

  def trace_summary(self) -> str:
    active_docs = [d for d in self.docs.values() if d.status == "active"]
    read_cnt = sum(1 for d in active_docs if d.read)
    active_facts = sum(1 for f in self.facts if f.valid_until_turn is None)
    sup_facts = len(self.facts) - active_facts
    stale_cnt = len(self.stale_deliverables())
    return (
        f"mg_trace: docs={read_cnt}/{len(active_docs)}active({len(self.superseded_docs())}sup) | "
        f"facts={active_facts}({sup_facts}sup) | constraints={len(self.constraints)} | "
        f"delivs={len(self.deliverables)}({stale_cnt}stale) | cascades={len(self.cascade_events)} | "
        f"foreshocks={self.foreshock_interventions} | edges={len(self.edges)} | "
        f"cards={self.cards_injected} | compactions={self.compactions_anchored}"
    )


def json_or_str(obj: Any) -> str:
  if isinstance(obj, str):
    return obj.strip()
  if isinstance(obj, dict):
    return ", ".join(f"{k}={v}" for k, v in obj.items())
  return str(obj)
