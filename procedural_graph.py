# Copyright 2026 PLE-Apex Contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Cache-Preserving Procedural Graph runtime for PLE-Apex (v2.1).

Adapts Google Research's *Procedural Graphs: Self-Evolving Execution Structures
for LLM Agents* (arXiv:2609.09153) to long-horizon physical engineering under
strict (Score, USD Cost) Pareto constraints:

  1. Explicit editable graph (`procedural_graph.json`) encoding actionable
     engineering know-how as `(procedure, relation, procedure)` triplets with
     conditions, pitfalls, guidance, cooldowns, and negative constraints.
  2. Zero-token deterministic state localizer replacing an expensive per-turn
     Guidance LLM — localizing the agent's live node from observed tool calls,
     touched artifact types, MCP mutations, compaction events, and loop signals.
  3. Local 1-hop neighborhood situational guidance appended strictly to the
     latest tool result on meaningful transitions/pitfalls — NEVER mutating
     the system prompt or earlier turns, preserving 90-99% KV prefix caching.
  4. Compact trajectory trace telemetry (`pg_trace_summary`) for offline
     contrastive self-evolution (`pg_evolve.py`) and Stage 1 ablation plots.
"""

from __future__ import annotations

import json
import os
import posixpath
import re
from dataclasses import dataclass, field
from typing import Any

import tool_evidence

DEFAULT_GRAPH_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "procedural_graph.json"
)

_FILE_EXT_RE = re.compile(
    r"[\w\-. ()/]+\.(xlsx|xlsm|xls|ifc|docx|doc|pdf|md|zip|csv|json|dxf|py)\b",
    re.I,
)
_EXPLICIT_WRITE_EXT_RES = (
    re.compile(r"(?:\.save|to_excel)\s*\([^)\n]{0,160}\.(xlsx|xlsm|docx|pdf)\b", re.I),
    re.compile(r"\.write\s*\([^)\n]{0,160}\.(ifc|dxf)\b", re.I),
    re.compile(r"(?:ZipFile\s*\([^)\n]{0,160}|(?:\bzip\s+-[a-z]*[ru]?[^;\n]{0,160}))\.(zip)\b", re.I),
    re.compile(r"(?:\bcp|\bmv)\s+[^;\n]{0,200}\.(xlsx|xlsm|ifc|docx|pdf|md|zip|dxf)\b", re.I),
    re.compile(r"(?<![<>])>\s*['\"]?[^\s;|&'\"]+\.(md|csv|json)\b", re.I),
)
_ERROR_OUT_RE = re.compile(
    r"^(?:error:|exit code [1-9]\d*)|traceback \(most recent call last\)|validation error",
    re.I | re.M,
)


def load_graph(path: str | None = None) -> dict[str, Any]:
  gpath = path or os.environ.get("PG_GRAPH_PATH") or DEFAULT_GRAPH_PATH
  with open(gpath, "r", encoding="utf-8") as f:
    data = json.load(f)
  if "nodes" not in data or "edges" not in data:
    raise ValueError(f"Invalid procedural graph schema at {gpath}")
  return data


def validate_graph(graph: dict[str, Any]) -> list[str]:
  """Validate structural integrity & Fair-Play hygiene of a Procedural Graph."""
  errors: list[str] = []
  nodes = graph.get("nodes") or []
  edges = graph.get("edges") or []
  node_ids = {n.get("id") for n in nodes if isinstance(n, dict) and n.get("id")}
  if not node_ids:
    errors.append("Graph has no valid nodes.")
  seen_edges: set[str] = set()
  for e in edges:
    eid = e.get("id", "<missing>")
    if eid in seen_edges:
      errors.append(f"Duplicate edge id: {eid}")
    seen_edges.add(eid)
    if e.get("source") not in node_ids:
      errors.append(f"Edge {eid} references unknown source: {e.get('source')}")
    if e.get("target") not in node_ids:
      errors.append(f"Edge {eid} references unknown target: {e.get('target')}")
    if not e.get("guidance") or not e.get("pitfall"):
      errors.append(f"Edge {eid} missing pitfall or guidance text")
  return errors


@dataclass
class PGState:
  current_node: str = "DISCOVERY_CORPUS"
  turn: int = 0
  node_turns: dict[str, int] = field(default_factory=dict)
  transitions: list[tuple[str, str, int]] = field(default_factory=list)
  last_edge_turn: dict[str, int] = field(default_factory=dict)
  edges_fired: list[str] = field(default_factory=list)
  loops_detected: int = 0
  compactions: int = 0

  # Observed workspace / execution signals (zero-token)
  has_mcp: bool = False
  mcp_read_count: int = 0
  mcp_mutated: bool = False
  mcp_readback_since_mutation: bool = False
  contract_locked: bool = False
  deliverable_written: bool = False
  solver_written: bool = False
  audit_passed_once: bool = False
  optimize_hint_eligible: bool = False

  touched_exts: set[str] = field(default_factory=set)
  pending_checks: set[str] = field(default_factory=set)
  recent_signatures: list[str] = field(default_factory=list)
  consecutive_error_turns: int = 0


class ProceduralGraphRuntime:
  """Zero-token localizer + append-only k-hop guidance engine."""

  def __init__(
      self,
      graph: dict[str, Any] | None = None,
      *,
      has_mcp: bool = False,
      has_objective: bool = False,
      total_files: int = 0,
      max_guidance_cards_per_turn: int = 1,
      max_total_cards: int = 5,
  ) -> None:
    self.graph = graph if graph is not None else load_graph()
    self.nodes_by_id: dict[str, dict[str, Any]] = {
        n["id"]: n for n in self.graph.get("nodes", [])
    }
    self.active_edges: list[dict[str, Any]] = [
        e for e in self.graph.get("edges", []) if e.get("status", "active") == "active"
    ]
    self.edges_by_source: dict[str, list[dict[str, Any]]] = {}
    for e in self.active_edges:
      self.edges_by_source.setdefault(e["source"], []).append(e)
    for elist in self.edges_by_source.values():
      elist.sort(key=lambda x: int(x.get("priority", 50)), reverse=True)

    self.total_files = total_files
    self._mcp_cursor = 0
    self._unverified: set[tuple[str, str, str] | None] = set()
    self.max_guidance_cards_per_turn = max(1, max_guidance_cards_per_turn)
    self.max_total_cards = max(1, max_total_cards)
    self.state = PGState(
        current_node="DISCOVERY_CORPUS",
        has_mcp=has_mcp,
        optimize_hint_eligible=has_objective,
    )

  def format_topology_brief(self) -> str:
    """Compact frozen Phase-0 overview of the active Procedural Graph (~220 tokens)."""
    v = self.graph.get("graph_version", 1)
    n_cnt = len(self.nodes_by_id)
    e_cnt = len(self.active_edges)
    lines = [
        f"## Active Procedural Graph (`v{v}`, {n_cnt} nodes, {e_cnt} active edges)",
        "Execution follows a situational engineering Procedural Graph: "
        "`DISCOVERY_CORPUS` -> `CONTRACT_LOCK` -> `SOLVE_COMPUTE` -> "
        "`BUILD_{SPREADSHEET|IFC_3D|MEMO_OR_SPECS}` -> `STAGE_PACKAGE` -> "
        "`AUDIT_GATE` -> (`OPTIMIZE_O_PRIME` if objective) -> `RED_TEAM_VERIFY`.",
        "Situational 1-hop pitfall cards `[PG Guidance]` will appear automatically "
        "at key transitions and format/verification gates; act on them immediately.",
    ]
    return "\n".join(lines)

  def _transition(self, target: str) -> None:
    if target not in self.nodes_by_id:
      return
    if target != self.state.current_node:
      self.state.transitions.append((self.state.current_node, target, self.state.turn))
      self.state.current_node = target

  def _extract_touched_exts(self, name: str, args: dict[str, Any] | str) -> set[str]:
    exts: set[str] = set()
    if not isinstance(args, dict):
      return exts
    if name in ("write_file", "edit_file") and args.get("path"):
      p = str(args["path"])
      ext = posixpath.splitext(p)[1].lower().lstrip(".")
      if ext:
        exts.add(ext)
      if not p.startswith("/tmp/"):
        self.state.deliverable_written = True
      if "verify_constraints" in p or (ext == "py" and "/tmp/" in p):
        self.state.solver_written = True
    elif name == "bash" and args.get("command"):
      cmd = str(args["command"])
      for pat in _EXPLICIT_WRITE_EXT_RES:
        for m in pat.finditer(cmd):
          exts.add(m.group(1).lower())
      if exts and any(tok in cmd for tok in ("output/", "/filesystem/", "submission.zip")):
        self.state.deliverable_written = True
      if "verify_constraints.py" in cmd or "model.json" in cmd:
        self.state.solver_written = True
    return exts

  def observe_turn(
      self,
      executed: list[tuple[dict[str, Any], Any, str]],
      *,
      shared_state: dict[str, Any],
      stage_turns: int,
      max_turns: int,
      mcp_names: set[str] | None = None,
      just_compacted: bool = False,
  ) -> str:
    """Update PG state from a completed tool batch and emit 0-token 1-hop guidance."""
    self.state.turn += 1
    st = self.state
    contract = shared_state.get("contract") or {}
    if contract.get("deliverables") or contract.get("hard_constraints"):
      st.contract_locked = True
    if contract.get("objective"):
      st.optimize_hint_eligible = True

    turn_exts: set[str] = set()
    had_error = False
    turn_sigs: list[str] = []
    mutated_mcp_this_turn = False
    read_mcp_this_turn = False
    inspected_xlsx = False
    inspected_ifc = False
    recalculated_xlsx = False
    ran_verify_script = False

    for call, args, result in executed:
      cname = str(call.get("name", ""))
      res_txt = str(result or "")
      if _ERROR_OUT_RE.search(res_txt[:500]):
        had_error = True
      # Signature for repetitive loop detection
      sig_arg = ""
      if isinstance(args, dict):
        if "path" in args:
          sig_arg = str(args["path"])
        elif "command" in args:
          sig_arg = str(args["command"]).strip()[:80]
        elif "tool" in args:
          sig_arg = str(args["tool"])
        elif "query" in args:
          sig_arg = str(args["query"])[:60]
      turn_sigs.append(f"{cname}:{sig_arg}:{'E' if _ERROR_OUT_RE.search(res_txt[:300]) else 'O'}")

      if not res_txt.strip() or _ERROR_OUT_RE.search(res_txt[:500]):
        continue
      if cname == "bash" and res_txt.partition("\n")[0] != "exit code 0":
        continue
      if cname == "update_contract":
        st.contract_locked = True
        self._transition("CONTRACT_LOCK")

      if cname == "inspect_spreadsheet":
        inspected_xlsx |= bool(tool_evidence.opened_paths(cname, args, res_txt))
      elif cname == "inspect_ifc":
        inspected_ifc |= bool(tool_evidence.opened_paths(cname, args, res_txt))
      elif cname == "bash" and isinstance(args, dict):
        cmd = str(args.get("command", ""))
        if "libreoffice" in cmd.lower() and "convert-to" in cmd.lower():
          recalculated_xlsx = True
        if "verify_constraints.py" in cmd:
          ran_verify_script = True

      turn_exts.update(self._extract_touched_exts(cname, args))

    events, self._mcp_cursor = tool_evidence.turn_mcp_events(
        shared_state, self._mcp_cursor, executed, mcp_names,
    )
    for event in events:
      if event.write:
        st.mcp_mutated = mutated_mcp_this_turn = st.deliverable_written = True
        if event.target in self._unverified:
          # A later read cannot verify a previously overwritten version.
          self._unverified.add(None)
        self._unverified.add(event.target)
      else:
        st.mcp_read_count += 1
        read_mcp_this_turn = True
        if event.target:
          self._unverified.discard(event.target)
    st.mcp_readback_since_mutation = st.mcp_mutated and not self._unverified
    st.touched_exts.update(turn_exts)

    # Clear satisfied pending checks
    if inspected_xlsx or recalculated_xlsx:
      st.pending_checks.discard("xlsx")
    if inspected_ifc:
      st.pending_checks.discard("ifc")
    if ran_verify_script:
      st.pending_checks.discard("solver")
      st.pending_checks.discard("zip")
    if read_mcp_this_turn and st.mcp_readback_since_mutation:
      st.pending_checks.discard("mcp_write")

    # Add newly triggered checks
    if turn_exts & {"xlsx", "xlsm"} and not (inspected_xlsx or recalculated_xlsx):
      st.pending_checks.add("xlsx")
    if "ifc" in turn_exts and not inspected_ifc:
      st.pending_checks.add("ifc")
    if turn_exts & {"docx", "pdf", "md"} and st.deliverable_written:
      st.pending_checks.add("doc")
    if "zip" in turn_exts:
      st.pending_checks.add("zip")
    if self._unverified:
      st.pending_checks.add("mcp_write")

    # Track repetitive loop / error streaks
    if had_error:
      st.consecutive_error_turns += 1
    else:
      st.consecutive_error_turns = 0
    if turn_sigs:
      st.recent_signatures.append("|".join(turn_sigs[:3]))
      st.recent_signatures = st.recent_signatures[-8:]

    repetitive_loop = False
    if st.consecutive_error_turns >= 4:
      repetitive_loop = True
    elif len(st.recent_signatures) >= 4 and len(set(st.recent_signatures[-4:])) == 1:
      repetitive_loop = True
    if repetitive_loop:
      st.loops_detected += 1

    # Localize current graph node deterministically
    phase = str(shared_state.get("phase") or "DISCOVERY").upper()
    if just_compacted:
      st.compactions += 1
      self._transition("RECOVERY_REANCHOR")
    elif repetitive_loop:
      self._transition("RECOVERY_REANCHOR")
    elif "ifc" in turn_exts:
      self._transition("BUILD_IFC_3D")
    elif turn_exts & {"xlsx", "xlsm"}:
      self._transition("BUILD_SPREADSHEET")
    elif "zip" in turn_exts:
      self._transition("STAGE_PACKAGE")
    elif turn_exts & {"docx", "pdf", "md"} and st.deliverable_written:
      self._transition("DRAFT_MEMO_OR_SPECS")
    elif mutated_mcp_this_turn or (read_mcp_this_turn and st.current_node == "DISCOVERY_CORPUS"):
      self._transition("MCP_RECON_AND_SYNC")
    elif phase == "OPTIMIZE":
      self._transition("OPTIMIZE_O_PRIME")
    elif phase in ("AUDIT", "FIX"):
      self._transition("AUDIT_GATE" if phase == "AUDIT" else "RED_TEAM_VERIFY")
    elif phase in ("COMPUTE", "DESIGN") or st.solver_written:
      self._transition("SOLVE_COMPUTE")
    elif phase == "DELIVER" or st.deliverable_written:
      self._transition("STAGE_PACKAGE")

    st.node_turns[st.current_node] = st.node_turns.get(st.current_node, 0) + 1

    # Evaluate active 1-hop outgoing edges from current node (plus global recovery edges)
    cond_flags = {
        "discovery_mature": (
            st.current_node == "DISCOVERY_CORPUS"
            and not st.contract_locked
            and stage_turns >= 10
        ),
        "mcp_present_unread": (
            st.has_mcp
            and st.mcp_read_count == 0
            and stage_turns >= 6
            and st.current_node in ("DISCOVERY_CORPUS", "CONTRACT_LOCK")
        ),
        "late_compute_no_deliverable": (
            not st.deliverable_written
            and max_turns >= 60
            and stage_turns >= 30
            and st.current_node in ("SOLVE_COMPUTE", "CONTRACT_LOCK", "DISCOVERY_CORPUS")
        ),
        "wrote_solver_script": (
            st.solver_written
            and "py" in turn_exts
            and not ran_verify_script
        ),
        "touched_xlsx": "xlsx" in st.pending_checks and bool(turn_exts & {"xlsx", "xlsm"}),
        "touched_ifc": "ifc" in st.pending_checks and ("ifc" in turn_exts),
        "touched_doc": (
            "doc" in st.pending_checks
            and bool(turn_exts & {"docx", "pdf", "md"})
            and st.deliverable_written
        ),
        "mcp_mutated_unverified": (
            "mcp_write" in st.pending_checks and mutated_mcp_this_turn
        ),
        "touched_zip_or_multifile": "zip" in turn_exts,
        "feasible_optimize_headroom": (
            st.audit_passed_once
            and st.optimize_hint_eligible
            and st.current_node == "AUDIT_GATE"
        ),
        "just_compacted": just_compacted,
        "repetitive_loop_detected": repetitive_loop,
    }

    candidates = list(self.edges_by_source.get(st.current_node, []))
    # Also evaluate high-priority cross-cutting recovery edges if triggered
    if just_compacted or repetitive_loop:
      for e in self.edges_by_source.get("RECOVERY_REANCHOR", []):
        if e not in candidates:
          candidates.append(e)
    # Also check late_compute_no_deliverable even if localized in DISCOVERY/CONTRACT
    if cond_flags["late_compute_no_deliverable"]:
      for e in self.edges_by_source.get("SOLVE_COMPUTE", []):
        if e.get("condition") == "late_compute_no_deliverable" and e not in candidates:
          candidates.append(e)

    fired: list[dict[str, Any]] = []
    budget_exhausted = len(st.edges_fired) >= self.max_total_cards
    for edge in sorted(candidates, key=lambda x: int(x.get("priority", 50)), reverse=True):
      cond = str(edge.get("condition", ""))
      if not cond_flags.get(cond, False):
        continue
      eid = edge["id"]
      if budget_exhausted and cond != "just_compacted":
        continue
      cooldown = int(edge.get("cooldown_turns", 999))
      last_t = st.last_edge_turn.get(eid, -9999)
      if st.turn - last_t < cooldown:
        continue
      st.last_edge_turn[eid] = st.turn
      st.edges_fired.append(eid)
      fired.append(edge)
      if len(fired) >= self.max_guidance_cards_per_turn:
        break

    if not fired:
      return ""

    # Render concise append-only 1-hop neighborhood guidance card
    next_hops = sorted({e["target"] for e in fired})
    lines = [
        f"[PG Guidance | Node: {st.current_node} -> {', '.join(next_hops)}]"
    ]
    for e in fired:
      lines.append(f"- Pitfall ({e['id']}): {e['pitfall']}")
      lines.append(f"  Action: {e['guidance']}")
    return "\n" + "\n".join(lines)

  def on_audit_result(self, audit_ok: bool, audit_md: str) -> str:
    """Record deterministic audit outcome into PG state and return optional 1-hop guidance."""
    self.state.turn += 1
    self._transition("AUDIT_GATE")
    self.state.node_turns["AUDIT_GATE"] = self.state.node_turns.get("AUDIT_GATE", 0) + 1
    if audit_ok:
      self.state.audit_passed_once = True
      self.state.pending_checks.intersection_update({"mcp_write"})
      if self.state.optimize_hint_eligible:
        for e in self.edges_by_source.get("AUDIT_GATE", []):
          if e.get("condition") == "feasible_optimize_headroom":
            eid = e["id"]
            if self.state.turn - self.state.last_edge_turn.get(eid, -9999) >= int(e.get("cooldown_turns", 20)):
              self.state.last_edge_turn[eid] = self.state.turn
              self.state.edges_fired.append(eid)
              return (
                  f"[PG Guidance | Node: AUDIT_GATE -> {e['target']}]\n"
                  f"- Pitfall ({eid}): {e['pitfall']}\n"
                  f"  Action: {e['guidance']}"
              )
      return ""

    # Map audit failure text to targeted recovery hints
    low = (audit_md or "").lower()
    hints = []
    if "uncached formulas" in low or "formula error" in low:
      hints.append("Recalculate `.xlsx` with LibreOffice headless so zero uncached/error cells remain.")
    if "stale" in low or "missing required deliverable" in low:
      hints.append("Re-run SSOT generator and rebuild archive at exact requested target path.")
    if "clash" in low or "ifc" in low:
      hints.append("Run `inspect_ifc` after geometry fix to confirm 0 mm flush joints and zero >2 mm overlaps.")
    if "unread" in low:
      hints.append("Inspect remaining unread active source files before finalizing conclusions.")
    if not hints:
      return ""
    return "[PG Audit Recovery | Node: AUDIT_GATE -> STAGE_PACKAGE]\n- " + "\n- ".join(hints)

  def on_verifier_round(self, round_idx: int, passed: bool) -> None:
    self.state.turn += 1
    self._transition("RED_TEAM_VERIFY")
    self.state.node_turns["RED_TEAM_VERIFY"] = self.state.node_turns.get("RED_TEAM_VERIFY", 0) + 1
    if not passed:
      self.state.edges_fired.append(f"verify_r{round_idx + 1}_fix")

  def compaction_anchor(self) -> str:
    """Compact PG state string injected into compaction handoff to stop objective drift."""
    st = self.state
    visited = list(dict.fromkeys(
        ["DISCOVERY_CORPUS"] + [t[1] for t in st.transitions]
    ))
    return (
        f"Procedural Graph State: node={st.current_node}, "
        f"visited={'->'.join(visited)}, "
        f"contract_locked={st.contract_locked}, "
        f"deliverable_written={st.deliverable_written}, "
        f"pending_checks={sorted(st.pending_checks) or ['none']}"
    )

  def trace_summary(self) -> str:
    """Single-line structured telemetry string for serve.log and offline self-evolution."""
    st = self.state
    path_parts = ["DISCOVERY_CORPUS"]
    for _, dst, _ in st.transitions:
      if dst != path_parts[-1]:
        path_parts.append(dst)
    # Keep trace compact
    path_str = "->".join(path_parts[:14])
    if len(path_parts) > 14:
      path_str += f"->...({len(path_parts)} steps)"
    v = self.graph.get("graph_version", 1)
    return (
        f"pg_trace: v={v} | path={path_str} | "
        f"edges_fired={len(st.edges_fired)}({','.join(st.edges_fired[:8])}) | "
        f"loops={st.loops_detected} | compactions={st.compactions} | "
        f"final_node={st.current_node}"
    )
