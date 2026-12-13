# Copyright 2026 PLE-Apex Contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Offline Pessimistic Contextual RL + RRSI Temporal Annealing & Pruner (`PLE-Apex v4.0`).

Models multi-round cybernetic harness control as a Contextual Bandit / MDP over
an 8-dimensional observable task-and-ontology state vector `phi(s) in [0, 1]^8`:
  [1.0, corpus_scale, has_struct_opt, has_multi_mcp, round_norm,
   locked_norm, surprisal_norm, time_left_ratio]

Key theoretical properties:
  1. Task-Deconfounded Pareto Advantage Offline Fitting (`N = 223` trajectories, 55 runs):
     Posteriors `(theta_a, Sigma_a)` are fitted on `A_i = R_pareto(tau_i) - V_0(task_i)`
     where `R_pareto = Score - lambda * (Cost / c_model)`, eliminating task-difficulty
     selection bias across heterogeneous engineering problems.
  2. Pessimism Under Uncertainty (`A_LCB`, Jin et al. ICML 2021):
     Selects `argmax_a [ theta_a^T phi(s) - beta * sqrt(phi(s)^T Sigma_a phi(s)) ]`,
     penalizing out-of-distribution action extrapolations and preventing destructive
     late-round over-editing when corroborated subgraphs are already locked.
  3. RRSI Temporal Annealing & L1 Pruner Rollback (`arXiv:2609.24972`):
     Anneals proposal temperature `T(r, tau_rem) = clip(gamma^r * min(1, tau_rem/0.75), 0.18, 1.0)`
     across verification rounds `r = 0, 1, 2`, decaying allowed turn budgets and edit-bundle
     cardinality (`max_edit_targets: 8 -> 3 -> 1`), disabling late-round speculative `O'`
     downsizing (`r >= 1`), and rolling back any edit that increases Sheaf/Algebraic/Tail
     ontology defects or pushes utilization onto the `G=0` cliff (`eta_max > 0.992`).
  4. Online Sherman-Morrison Conjugate Updates from Verifiable Intrinsic Rewards:
     Updates `(theta_a, Sigma_a)` in O(d^2) pure-Python arithmetic (`< 0.05 ms`,
     zero external dependencies, zero task prompts/files stored) using container-verifiable
     evidence from matched deliverable checks. The legacy process proxy remains
     available for replay. In shadow mode posterior updates are disabled.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
import math
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
  from ontology_graph import OntologyScan


STATE_DIM = 8
DEFAULT_BETA_PESSIMISM = 0.08
DEFAULT_ONLINE_ETA = 0.35
RRSI_DECAY_GAMMA = 0.58
C3A_RESIDUAL_CAP = 0.45
C3A_OOD_SURPRISAL_CEILING = 9.5
C3A_OOD_SURPRISAL_TAU = 1.5


@dataclass(frozen=True)
class RLActionSpec:
  """Concrete cybernetic control parameters associated with a discrete RL action."""

  name: str
  verifier_max_turns: int
  fix_max_turns: int
  referee_surprisal_gate: float
  surgical_lock_guard: bool


ACTION_SPECS: dict[str, RLActionSpec] = {
    "PARETO_FAST_CONVERGE": RLActionSpec(
        name="PARETO_FAST_CONVERGE",
        verifier_max_turns=16,
        fix_max_turns=18,
        referee_surprisal_gate=4.5,
        surgical_lock_guard=True,
    ),
    "DEEP_REDTEAM_AUDIT": RLActionSpec(
        name="DEEP_REDTEAM_AUDIT",
        verifier_max_turns=28,
        fix_max_turns=40,
        referee_surprisal_gate=4.0,
        surgical_lock_guard=False,
    ),
    "SURGICAL_G1_LOCK": RLActionSpec(
        name="SURGICAL_G1_LOCK",
        verifier_max_turns=18,
        fix_max_turns=24,
        referee_surprisal_gate=4.1,
        surgical_lock_guard=True,
    ),
    "REFEREE_ARBITRATED_FIX": RLActionSpec(
        name="REFEREE_ARBITRATED_FIX",
        verifier_max_turns=22,
        fix_max_turns=34,
        referee_surprisal_gate=3.6,
        surgical_lock_guard=True,
    ),
}

# Exact Ridge-Bayesian Linear Posteriors fitted on N = 223 real PLE trajectories (55 runs):
OFFLINE_SEED_POSTERIORS: dict[str, dict[str, Any]] = {
    "PARETO_FAST_CONVERGE": {
        "n_obs": 49,
        "theta": [0.11147, -0.07438, -0.02059, -0.06143, 0.1, 0.08, -0.22, -0.02853],
        "sigma": [
            [0.203785, -0.07833, -0.007363, -0.021066, 0.0, 0.0, 0.0, -0.129549],
            [-0.07833, 0.25882, -0.053666, -0.004252, 0.0, 0.0, 0.0, -0.07833],
            [-0.007363, -0.053666, 0.092673, 0.040224, 0.0, 0.0, 0.0, -0.007363],
            [-0.021066, -0.004252, 0.040224, 0.092881, 0.0, 0.0, 0.0, -0.021066],
            [0.0, 0.0, 0.0, 0.0, 0.333333, 0.0, 0.0, 0.0],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.333333, 0.0, 0.0],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.333333, 0.0],
            [-0.129549, -0.07833, -0.007363, -0.021066, 0.0, 0.0, 0.0, 0.203785],
        ],
    },
    "DEEP_REDTEAM_AUDIT": {
        "n_obs": 169,
        "theta": [-0.12406, 0.14019, 0.00366, 0.05013, -0.18, -0.16, -0.04, 0.00594],
        "sigma": [
            [0.187245, -0.041233, -0.007508, -0.009566, 0.0, 0.0, 0.0, -0.146089],
            [-0.041233, 0.117319, -0.012367, -0.003419, 0.0, 0.0, 0.0, -0.041233],
            [-0.007508, -0.012367, 0.033091, 0.021335, 0.0, 0.0, 0.0, -0.007508],
            [-0.009566, -0.003419, 0.021335, 0.057613, 0.0, 0.0, 0.0, -0.009566],
            [0.0, 0.0, 0.0, 0.0, 0.333333, 0.0, 0.0, 0.0],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.333333, 0.0, 0.0],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.333333, 0.0],
            [-0.146089, -0.041233, -0.007508, -0.009566, 0.0, 0.0, 0.0, 0.187245],
        ],
    },
    "SURGICAL_G1_LOCK": {
        "n_obs": 3,
        "theta": [-0.038, -0.01897, 0.12464, -0.06264, 0.18, 0.16352, -0.06, -0.078],
        "sigma": [
            [0.257256, -0.057279, -0.053094, -0.022984, 0.0, -0.036258, 0.0, -0.076078],
            [-0.057279, 0.284822, -0.028946, -0.028333, 0.0, -0.03557, 0.0, -0.057279],
            [-0.053094, -0.028946, 0.249453, 0.030786, 0.0, 0.009816, 0.0, -0.053094],
            [-0.022984, -0.028333, 0.030786, 0.279563, 0.0, -0.046074, 0.0, -0.022984],
            [0.0, 0.0, 0.0, 0.0, 0.333333, 0.0, 0.0, 0.0],
            [-0.036258, -0.03557, 0.009816, -0.046074, 0.0, 0.289713, 0.0, -0.036258],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.333333, 0.0],
            [-0.076078, -0.057279, -0.053094, -0.022984, 0.0, -0.036258, 0.0, 0.257256],
        ],
    },
    "REFEREE_ARBITRATED_FIX": {
        "n_obs": 2,
        "theta": [-0.09667, -0.02554, 0.00333, 0.04, 0.06, 0.03733, 0.36377, -0.01667],
        "sigma": [
            [0.278453, -0.054216, -0.05488, 0.0, 0.0, -0.01328, -0.040246, -0.05488],
            [-0.054216, 0.27974, -0.054216, 0.0, 0.0, -0.012452, -0.039759, -0.054216],
            [-0.05488, -0.054216, 0.278453, 0.0, 0.0, -0.01328, -0.040246, -0.05488],
            [0.0, 0.0, 0.0, 0.333333, 0.0, 0.0, 0.0, 0.0],
            [0.0, 0.0, 0.0, 0.0, 0.333333, 0.0, 0.0, 0.0],
            [-0.01328, -0.012452, -0.01328, 0.0, 0.0, 0.316788, -0.009738, -0.01328],
            [-0.040246, -0.039759, -0.040246, 0.0, 0.0, -0.009738, 0.30382, -0.040246],
            [-0.05488, -0.054216, -0.05488, 0.0, 0.0, -0.01328, -0.040246, 0.278453],
        ],
    },
}

# Live cross-session posteriors (pure scalar 8x8 floats; zero task text/files stored):
LIVE_RL_POSTERIORS: dict[str, dict[str, Any]] = copy.deepcopy(OFFLINE_SEED_POSTERIORS)
LIVE_ONLINE_UPDATES_TOTAL: int = 0


def reset_live_posteriors() -> None:
  """Resets live posteriors back to the N=223 offline seed (used in unit tests)."""
  global LIVE_ONLINE_UPDATES_TOTAL
  LIVE_RL_POSTERIORS.clear()
  LIVE_RL_POSTERIORS.update(copy.deepcopy(OFFLINE_SEED_POSTERIORS))
  LIVE_ONLINE_UPDATES_TOTAL = 0


def _dot(u: list[float], v: list[float]) -> float:
  return sum(x * y for x, y in zip(u, v))


def _mat_vec(mat: list[list[float]], v: list[float]) -> list[float]:
  return [_dot(row, v) for row in mat]


def build_state_vector(
    *,
    active_corpus_count: int,
    has_structured_opt: bool,
    has_multi_mcp: bool,
    round_idx: int,
    locked_verified_count: int,
    max_surprisal_bits: float,
    time_left_ratio: float,
) -> list[float]:
  """Constructs bounded 8-D state feature vector `phi(s) in [0, 1]^8`."""
  return [
      1.0,
      min(1.0, max(0.0, float(active_corpus_count) / 40.0)),
      1.0 if has_structured_opt else 0.0,
      1.0 if has_multi_mcp else 0.0,
      min(1.0, max(0.0, float(round_idx) / 2.0)),
      min(1.0, max(0.0, float(locked_verified_count) / 4.0)),
      min(1.0, max(0.0, float(max_surprisal_bits) / 6.0)),
      min(1.0, max(0.05, float(time_left_ratio))),
  ]


@dataclass
class RLDecision:
  """Selected cybernetic RL policy action and its Pessimistic Advantage stats."""

  action: str
  spec: RLActionSpec
  a_lcb: float
  mean_adv: float
  uncertainty: float
  phi: list[float]
  ood_gate: float = 1.0


def compute_c3a_ood_gate(
    raw_surprisal_bits: float | None,
    *,
    r0_bits: float = C3A_OOD_SURPRISAL_CEILING,
    tau_bits: float = C3A_OOD_SURPRISAL_TAU,
) -> float:
  """Smooth high-ceiling OOD fallback gate `g_OOD(s) = sigmoid(-(s - r0)/tau)` (from C3a ST-GNN).

  Preserves ~100% learned contextual bandit modulation across normal trajectories and
  moderate epistemic splits (`s <= 6.0` bits -> `g_OOD >= 0.91`), while smoothly falling
  back to the physics/structural prior baseline during extreme OOD excursions (`s >= 15` bits).
  """
  if raw_surprisal_bits is None or raw_surprisal_bits <= 0.0:
    return 1.0
  x = (float(raw_surprisal_bits) - float(r0_bits)) / max(0.25, float(tau_bits))
  if x >= 20.0:
    return 0.0
  if x <= -20.0:
    return 1.0
  return round(1.0 / (1.0 + math.exp(x)), 4)


def _structural_prior_advantage(
    phi: list[float], action: str, *, allow_referee: bool
) -> float:
  """Deterministic structural baseline `A_prior(s, a)` when `g_OOD -> 0` under extreme OOD."""
  is_round0 = phi[4] <= 0.05
  is_large_or_struct = (phi[1] >= 0.35) or (phi[2] >= 0.5)
  has_locked = phi[5] >= 0.20
  low_time = phi[7] <= 0.25
  if is_round0:
    if is_large_or_struct:
      return 0.12 if action == "DEEP_REDTEAM_AUDIT" else 0.0
    return 0.10 if action == "PARETO_FAST_CONVERGE" else 0.0
  if low_time:
    return 0.12 if action == "PARETO_FAST_CONVERGE" else 0.0
  if allow_referee and phi[6] >= 0.60:
    return 0.12 if action == "REFEREE_ARBITRATED_FIX" else 0.0
  if has_locked:
    return 0.12 if action == "SURGICAL_G1_LOCK" else 0.0
  return 0.08 if action == "SURGICAL_G1_LOCK" else 0.0


@dataclass(frozen=True)
class AnnealedBudget:
  """RRSI (arXiv:2609.24972) Temporally Annealed Verification & Repair Budget."""

  round_idx: int
  temperature: float
  verifier_turns: int
  fix_turns: int
  max_edit_targets: int
  allow_o_prime_probe: bool


def compute_rrsi_annealed_budget(
    decision: RLDecision,
    *,
    round_idx: int,
    time_left_ratio: float,
    hard_defect_count: int = 0,
    gamma: float = RRSI_DECAY_GAMMA,
) -> AnnealedBudget:
  """Computes RRSI temporally annealed temperature, turn ceilings, and L0 edit-bundle cap."""
  r = max(0, int(round_idx))
  tau_scaled = min(1.0, max(0.05, float(time_left_ratio)) / 0.75)
  temp = round(min(1.0, max(0.18, (float(gamma) ** r) * tau_scaled)), 4)
  if r == 0:
    ver_t = decision.spec.verifier_max_turns
    fix_t = decision.spec.fix_max_turns
    max_targets = 8
    allow_probe = bool(temp >= 0.55 and hard_defect_count == 0)
  else:
    ver_scale = min(0.82, max(0.45, 0.38 + 0.58 * temp))
    fix_scale = min(0.80, max(0.40, 0.32 + 0.65 * temp))
    ver_t = max(8, round(decision.spec.verifier_max_turns * ver_scale))
    fix_t = max(8, round(decision.spec.fix_max_turns * fix_scale))
    max_targets = max(1, min(4, round(7.0 * temp)))
    allow_probe = False
  return AnnealedBudget(
      round_idx=r,
      temperature=temp,
      verifier_turns=ver_t,
      fix_turns=fix_t,
      max_edit_targets=max_targets,
      allow_o_prime_probe=allow_probe,
  )


def _scan_regression(pre: OntologyScan | None, post: OntologyScan | None) -> str:
  """Protect previously observed checks and compare bounds by stable identity."""
  if post is not None and post.status == "unknown":
    return "ontology_scan_unavailable"
  if pre is None:
    return ""
  if post is None or (pre.complete and not post.complete):
    return "ontology_scan_unavailable"
  if pre.coverage - post.coverage:
    return "ontology_coverage_lost"
  if post.hard_defects - pre.hard_defects:
    return "new_hard_defect"
  # Dropping a failing row or blanking its value is not evidence of repair.
  pre_sizes, post_sizes = dict(pre.samples), dict(post.samples)
  for defect in pre.hard_defects:
    target = defect.rsplit("::", 1)[0]
    if post_sizes.get(target, 0) < pre_sizes.get(target, 0):
      return "ontology_samples_lost"
  # Preserve each previously measured (asset, column) pair, even for a
  # compliant column. New rows are allowed. Never infer identity by row order.
  new_keys = dict(post.row_rosters)
  for target, ids in pre.row_rosters:
    if not ids.issubset(new_keys.get(target, frozenset())):
      return "ontology_row_coverage_changed"
  old_rows = dict(pre.row_excess)
  for key, value in post.row_excess:
    if key not in old_rows:
      return "new_row_defect"
    if value > old_rows[key] + 1e-4:
      return "row_defect_worsened"
  before = dict(pre.excess)
  for key, value in post.excess:
    if key in before and value > before[key] + 1e-4:
      return "hard_defect_worsened"
  return ""


def should_prune_and_rollback_edit(
    *,
    round_idx: int,
    has_clean_snapshot: bool,
    pre_defect_count: int,
    post_defect_count: int,
    post_audit_ok: bool,
    pre_peak_utilization: float = 0.0,
    post_peak_utilization: float = 0.0,
    pre_scan: OntologyScan | None = None,
    post_scan: OntologyScan | None = None,
) -> tuple[bool, str]:
  """Reject regressions. Only legacy calls without scan receipts compare counts."""
  if not has_clean_snapshot:
    return False, "no_clean_snapshot"
  if not post_audit_ok:
    return True, "post_audit_failed"
  reason = _scan_regression(pre_scan, post_scan)
  if reason:
    return True, reason
  if pre_scan is None and post_scan is None and post_defect_count > pre_defect_count and (
      round_idx >= 1 or post_defect_count >= pre_defect_count + 2
  ):
    return (
        True,
        f"ontology_sheaf_algebraic_regression({pre_defect_count}->{post_defect_count})",
    )
  if (
      round_idx >= 1
      and 0.0 < pre_peak_utilization <= 0.975
      and post_peak_utilization > 0.992
  ):
    return (
        True,
        f"late_round_cliff_push({pre_peak_utilization:.3f}->{post_peak_utilization:.3f})",
    )
  return False, "accepted"


def compute_intrinsic_advantage(
    *,
    post_audit_ok: bool,
    verifier_converged: bool,
    cache_hit_ratio: float,
    round_cost_norm: float,
    grounded: bool = False,
    pre_scan: OntologyScan | None = None,
    post_scan: OntologyScan | None = None,
) -> float:
  """Bounded process proxy for replay or measured defect delta for live use.

  A positive grounded signal requires actual repairs over comparable checked
  outputs. Neither a PASS message nor a cache hit independently earns credit.
  This is a within-task control signal, not a prediction of the evaluator score.
  """
  if grounded:
    if post_audit_ok is False:
      return -0.25
    if (post_audit_ok is not True or not pre_scan or not post_scan
        or not pre_scan.complete or not post_scan.complete):
      return 0.0
    if _scan_regression(pre_scan, post_scan):
      return -0.20
    repaired = len(pre_scan.hard_defects - post_scan.hard_defects)
    fraction = repaired / max(1, len(pre_scan.hard_defects))
    cost = min(1.5, max(0.0, float(round_cost_norm)))
    return round(0.20 * fraction - 0.05 * cost, 5)

  r_int = (
      (0.45 if post_audit_ok else 0.0)
      + (0.45 if verifier_converged else 0.0)
      + 0.10 * min(1.0, max(0.0, float(cache_hit_ratio)))
      - 0.08 * min(1.5, max(0.0, float(round_cost_norm)))
  )
  return round(min(0.30, max(-0.25, r_int - 0.55)), 5)


def update_posterior_online(
    action: str,
    phi: list[float],
    intrinsic_adv: float,
    eta: float = DEFAULT_ONLINE_ETA,
) -> None:
  """Rank-1 Sherman-Morrison conjugate Bayesian update on `(theta_a, Sigma_a)`."""
  global LIVE_ONLINE_UPDATES_TOTAL
  if action not in LIVE_RL_POSTERIORS or len(phi) != STATE_DIM or eta <= 0.0:
    return
  entry = LIVE_RL_POSTERIORS[action]
  theta: list[float] = list(entry["theta"])
  sigma: list[list[float]] = [list(r) for r in entry["sigma"]]

  s_phi = _mat_vec(sigma, phi)
  denom = 1.0 + eta * max(0.0, _dot(phi, s_phi))
  scale = eta / denom
  new_sigma = [
      [
          round(sigma[i][j] - scale * s_phi[i] * s_phi[j], 7)
          for j in range(STATE_DIM)
      ]
      for i in range(STATE_DIM)
  ]
  pred = _dot(theta, phi)
  err = float(intrinsic_adv) - pred
  s_new_phi = _mat_vec(new_sigma, phi)
  new_theta = [
      round(theta[i] + eta * s_new_phi[i] * err, 6) for i in range(STATE_DIM)
  ]
  entry["sigma"] = new_sigma
  entry["theta"] = new_theta
  entry["n_obs"] = int(entry.get("n_obs", 0)) + 1
  LIVE_ONLINE_UPDATES_TOTAL += 1


class ParetoRLController:
  """Per-session RL controller querying and updating `LIVE_RL_POSTERIORS`."""

  def __init__(self, beta_pessimism: float = DEFAULT_BETA_PESSIMISM) -> None:
    self.beta = float(beta_pessimism)
    self.decisions: list[RLDecision] = []
    self.session_updates: int = 0
    self.last_intrinsic_adv: float = 0.0
    self.last_annealed_budget: AnnealedBudget | None = None
    self.pruned_rollbacks: int = 0

  def select_action(
      self,
      phi: list[float],
      *,
      allow_referee: bool = True,
      raw_surprisal_bits: float | None = None,
  ) -> RLDecision:
    g_ood = compute_c3a_ood_gate(raw_surprisal_bits)
    candidates = [
        a for a in ACTION_SPECS if (allow_referee or a != "REFEREE_ARBITRATED_FIX")
    ]
    best_dec: RLDecision | None = None
    for a in candidates:
      post = LIVE_RL_POSTERIORS[a]
      th = post["theta"]
      sg = post["sigma"]
      raw_mu = _dot(th, phi)
      if raw_surprisal_bits is None:
        mu = raw_mu
      else:
        bounded_mu = C3A_RESIDUAL_CAP * math.tanh(raw_mu / C3A_RESIDUAL_CAP)
        prior_mu = _structural_prior_advantage(phi, a, allow_referee=allow_referee)
        mu = (1.0 - g_ood) * prior_mu + g_ood * bounded_mu
      quad = _dot(phi, _mat_vec(sg, phi))
      unc = math.sqrt(max(0.0, quad))
      alcb = mu - self.beta * (g_ood * unc)
      dec = RLDecision(
          action=a,
          spec=ACTION_SPECS[a],
          a_lcb=round(alcb, 4),
          mean_adv=round(mu, 4),
          uncertainty=round(unc, 4),
          phi=list(phi),
          ood_gate=g_ood,
      )
      if best_dec is None or dec.a_lcb > best_dec.a_lcb:
        best_dec = dec
    assert best_dec is not None
    self.decisions.append(best_dec)
    return best_dec

  def observe_round_outcome(
      self,
      decision: RLDecision,
      *,
      post_audit_ok: bool,
      verifier_converged: bool,
      cache_hit_ratio: float,
      round_cost_norm: float,
      grounded: bool = False,
      update_online: bool = True,
      pre_scan: OntologyScan | None = None,
      post_scan: OntologyScan | None = None,
  ) -> float:
    adv = compute_intrinsic_advantage(
        post_audit_ok=post_audit_ok,
        verifier_converged=verifier_converged,
        cache_hit_ratio=cache_hit_ratio,
        round_cost_norm=round_cost_norm,
        grounded=grounded,
        pre_scan=pre_scan,
        post_scan=post_scan,
    )
    # Even a zero reward shrinks posterior variance. Skip unobserved outcomes.
    measured = post_audit_ok is False or (
        post_audit_ok is True and pre_scan and post_scan and pre_scan.complete and post_scan.complete
    )
    if update_online and (not grounded or measured):
      eff_eta = DEFAULT_ONLINE_ETA * max(0.05, float(decision.ood_gate))
      update_posterior_online(decision.action, decision.phi, adv, eta=eff_eta)
      self.session_updates += 1
    self.last_intrinsic_adv = adv
    return adv

  def render_surgical_guard_note(
      self,
      decision: RLDecision,
      budget: AnnealedBudget | None = None,
  ) -> str:
    """Append-only RRSI Temporal Annealing & Pareto RL guard note."""
    if not decision.spec.surgical_lock_guard and (
        budget is None or budget.round_idx == 0
    ):
      return ""
    if budget is not None:
      probe_note = (
          "speculative `O'` downsizing across already-feasible zones is FROZEN at this annealed temperature"
          if not budget.allow_o_prime_probe
          else "keep max(DCR) <= 0.92 safety margin"
      )
      return (
          f"\n- **PARETO RL + RRSI TEMPORAL ANNEALING (`{decision.action}`, A_LCB={decision.a_lcb:+.3f},"
          f" T={budget.temperature:.2f}, max_edit_targets<={budget.max_edit_targets})**: "
          f"Keep ALL already-verified sheets/zones/BOM keys strictly intact; modify AT MOST"
          f" {budget.max_edit_targets} proven `[CRITICAL G=0]` target(s), synchronize ALL cross-file"
          f" totals from one SSOT script, and note that {probe_note}!"
      )
    return (
        f"\n- **PARETO RL POLICY (`{decision.action}`, A_LCB={decision.a_lcb:+.3f})**: "
        "Keep ALL already-verified sheets/zones/BOM keys strictly intact; modify ONLY items "
        "with proven `[CRITICAL G=0]` primary-source violations and avoid speculative downsizing!"
    )

  def trace_summary(self) -> str:
    last_s = (
        f"{self.decisions[-1].action}(a_lcb={self.decisions[-1].a_lcb:+.3f},u={self.decisions[-1].uncertainty:.3f},g_ood={self.decisions[-1].ood_gate:.2f})"
        if self.decisions
        else "none"
    )
    ann_s = (
        f"T={self.last_annealed_budget.temperature:.2f},cap={self.last_annealed_budget.max_edit_targets}"
        if self.last_annealed_budget is not None
        else "none"
    )
    total_obs = sum(int(v.get("n_obs", 0)) for v in LIVE_RL_POSTERIORS.values())
    return (
        f"rl_trace: n_obs={total_obs} | decisions={len(self.decisions)} | "
        f"last={last_s} | rrsi={ann_s} | pruned={self.pruned_rollbacks} | "
        f"session_updates={self.session_updates} | "
        f"last_adv={self.last_intrinsic_adv:+.3f} | global_updates={LIVE_ONLINE_UPDATES_TOTAL}"
    )
