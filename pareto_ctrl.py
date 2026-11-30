# Copyright 2026 PLE-Apex Contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Pareto cost, caching, adaptive reasoning-effort, and telemetry controller.

Tracks exact competition USD cost per phase using the fixed PLE pricing table,
selects phase-aware `reasoning_effort` levels without breaking model quirks,
and applies prompt-cache breakpoints for models that require them (Claude).
"""

from __future__ import annotations

import dataclasses
import os
from typing import Any

# Fixed competition pricing in USD per 1M tokens (cached read, uncached input,
# output). Matches Kaggle PLE pricing clarification (Thread 761530).
MODEL_PRICING_PER_M: dict[str, tuple[float, float, float]] = {
    # model_name_substring: (input_usd, output_usd, cached_input_usd)
    "gemini-4-neon": (3.00, 15.00, 0.15),
    "gemini-4-carbon": (4.00, 20.00, 0.20),
    "gemini-4-hydrogen": (1.50, 7.50, 0.075),
    "gemini-4-argon": (4.00, 20.00, 0.20),
    "gemini-3.8-flash": (1.50, 7.50, 0.15),
    "gemini-3.1-pro": (2.00, 12.00, 0.20),
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "gemma-4-26b": (0.15, 0.60, 0.015),
    "gpt-oss-120b": (0.09, 0.36, 0.09),
    "glm-5.2": (1.40, 4.40, 0.14),
    "llama-4-maverick": (0.35, 1.15, 0.35),
    # OpenAI GPT-6 / GPT-5 local-dev pricing (<=272K standard tier)
    "gpt-6.2-astra": (8.00, 40.00, 0.40),
    "gpt-6-astra": (10.00, 50.00, 1.00),
    "gpt-6.2-sol": (2.00, 10.00, 0.10),
    "gpt-6.1-sol": (2.00, 10.00, 0.10),
    "gpt-6-sol": (2.00, 10.00, 0.20),
    "gpt-6.1-terra": (1.00, 5.00, 0.05),
    "gpt-6-luna": (0.10, 0.50, 0.01),
    "gpt-5.6-terra": (2.00, 12.00, 0.20),
    "gpt-5.4-mini": (0.75, 4.50, 0.075),
    "gpt-5.4-nano": (0.20, 1.25, 0.02),
    # DeepSeek local-dev pricing (approx USD / 1M tokens)
    "deepseek-v4-pro": (0.55, 2.19, 0.14),
    "deepseek-flash": (0.28, 0.42, 0.028),
    "deepseek-reasoner": (0.28, 0.42, 0.028),
    "deepseek-chat": (0.28, 0.42, 0.028),
}

MAX_EFFORT_MODELS = ("claude", "glm", "gpt-6", "deepseek-v4")
NO_EFFORT_MODELS = ("gemma", "llama")
NO_MEDIUM_EFFORT_MODELS = ("deepseek",)
LOW_EFFORT_TOOLS = frozenset({
    "read_file",
    "inspect_spreadsheet",
    "inspect_docx",
    "inspect_dxf",
    "inspect_email",
    "inspect_pdf_vectors",
    "inspect_ifc",
    "search_documents",
    "mcp_find",
    "update_contract",
})
VISUAL_TOOLS = frozenset({"inspect_image", "inspect_pdf_pages"})


def pricing_for(model_name: str) -> tuple[float, float, float]:
  """Returns `(input_usd, output_usd, cached_input_usd)` per 1M tokens."""
  low = (model_name or "").lower()
  for key, prices in MODEL_PRICING_PER_M.items():
    if key in low:
      return prices
  return (3.00, 15.00, 0.15)


def max_effort_label(model_name: str) -> str:
  """Returns the highest valid `reasoning_effort` for `model_name`."""
  low = (model_name or "").lower()
  return "max" if any(m in low for m in MAX_EFFORT_MODELS) else "high"


def supports_cache_markers(model_name: str) -> bool:
  """Claude requires explicit `cache_control` breakpoints."""
  return "claude" in (model_name or "").lower()


def mark_for_cache(
    messages: list[dict[str, Any]], model_name: str
) -> list[dict[str, Any]]:
  """Returns a shallow copy with Claude ephemeral cache breakpoints if needed.

  Marks message 0 (system prompt) and the newest message (2 of Claude's 4
  breakpoints) while keeping the stored conversation completely unchanged so
  prefix hashes remain stable across turns.
  """
  if not supports_cache_markers(model_name) or not messages:
    return messages
  out = list(messages)
  for idx in {0, len(out) - 1}:
    m = out[idx]
    content = m.get("content")
    if isinstance(content, str) and content:
      out[idx] = {
          **m,
          "content": [{
              "type": "text",
              "text": content,
              "cache_control": {"type": "ephemeral"},
          }],
      }
    elif isinstance(content, list) and content:
      parts = list(content)
      last = dict(parts[-1]) if isinstance(parts[-1], dict) else parts[-1]
      if isinstance(last, dict):
        last["cache_control"] = {"type": "ephemeral"}
        parts[-1] = last
      out[idx] = {**m, "content": parts}
    else:
      out[idx] = {**m, "cache_control": {"type": "ephemeral"}}
  return out


@dataclasses.dataclass
class PhaseStats:
  calls: int = 0
  input_tokens: int = 0
  cached_tokens: int = 0
  output_tokens: int = 0
  cost_usd: float = 0.0


class ParetoTracker:
  """Tracks token usage, cache hit ratio, and USD cost across phases."""

  def __init__(self, model_name: str, policy: str | None = None):
    self.model_name = model_name
    self.policy = (
        policy or os.environ.get("EFFORT_POLICY", "adaptive")
    ).strip().lower()
    self.override_effort = os.environ.get("REASONING_EFFORT", "").strip().lower()
    self.in_price, self.out_price, self.cache_price = pricing_for(model_name)
    self.by_phase: dict[str, PhaseStats] = {}
    self.total = PhaseStats()

  def record(
      self,
      phase: str,
      input_tokens: int,
      output_tokens: int,
      cached_tokens: int,
  ) -> float:
    """Records one model completion's usage and returns its incremental USD."""
    uncached = max(0, input_tokens - cached_tokens)
    cost = (
        (uncached * self.in_price)
        + (cached_tokens * self.cache_price)
        + (output_tokens * self.out_price)
    ) / 1_000_000.0
    for bucket in (
        self.total,
        self.by_phase.setdefault(phase, PhaseStats()),
    ):
      bucket.calls += 1
      bucket.input_tokens += input_tokens
      bucket.cached_tokens += cached_tokens
      bucket.output_tokens += output_tokens
      bucket.cost_usd += cost
    return cost

  def normalize_effort(self, effort: str, *, prefer_high: bool = False) -> str:
    """Clamps `effort` to levels supported by `self.model_name`."""
    low = (self.model_name or "").lower()
    if any(m in low for m in NO_EFFORT_MODELS):
      return ""
    if effort == "medium" and any(m in low for m in NO_MEDIUM_EFFORT_MODELS):
      return "high" if prefer_high else "low"
    return effort

  def choose_effort(
      self,
      *,
      role: str,
      phase: str,
      turn_index: int,
      last_tool_names: list[str],
      has_new_images: bool = False,
      wrapping_up: bool = False,
  ) -> str:
    """Selects `reasoning_effort` (`low` / `medium` / `high` / `max`).

    Policies:
      - `high` / `max`: always use the model's maximum effort (ablation baseline).
      - `medium`: always use medium effort.
      - `low`: always use low effort.
      - `adaptive`: allocate maximum reasoning to Turn 1 planning, core
        engineering design/computation/optimization, visual drawing analysis,
        and independent adversarial verification; drop to `medium`/`low` on
        routine read-only I/O gathering and final summary wrap-up.
    """
    high = max_effort_label(self.model_name)
    if self.override_effort:
      return self.normalize_effort(self.override_effort, prefer_high=True)
    if any(m in (self.model_name or "").lower() for m in NO_EFFORT_MODELS):
      return ""
    if self.policy in ("high", "max"):
      return high
    if self.policy in ("medium", "low"):
      return self.normalize_effort(self.policy, prefer_high=(self.policy == "medium"))

    # Adaptive Pareto scheduling
    if wrapping_up:
      return self.normalize_effort("medium", prefer_high=False)
    if role == "verifier":
      # Independent G=1 auditor uses peak reasoning on Turn 0 triage,
      # medium on pure file/MCP read lookups (saving ~50% cost on MCP worlds),
      # and high on independent math/code/verdict synthesis.
      if turn_index == 0:
        return high
      if has_new_images:
        return "high"
      if last_tool_names and all(
          t in LOW_EFFORT_TOOLS or t == "mcp_call" for t in last_tool_names
      ):
        return self.normalize_effort("medium", prefer_high=False)
      return "high"

    # Worker role: reserve peak `max` effort for Turn 0 planning and confirmed
    # `FIX` phases; keep pure read I/O at `low` (crucial for Gemini 4 thinking-
    # token cost control), use `medium` for repeated visual-only scans and early
    # discovery, and allocate `high` to active coding/computation/synthesis so
    # models that skip `update_contract` are never starved at low effort.
    if turn_index == 0:
      return high
    phase_up = (phase or "").upper()
    is_pure_read_io = bool(last_tool_names) and all(
        t in LOW_EFFORT_TOOLS for t in last_tool_names
    )
    is_visual_only = bool(last_tool_names) and all(
        t in VISUAL_TOOLS for t in last_tool_names
    )
    is_write_code = any(t in ("write_file", "edit_file") for t in last_tool_names)
    is_active_eng = is_write_code or ("bash" in last_tool_names)

    if has_new_images:
      # First visual intake or visual+code synthesis gets `high`; repeated
      # multi-sheet visual scanning uses `medium` to avoid thinking-token bloat.
      if is_visual_only and (phase_up == "DISCOVERY" or turn_index >= 4):
        return self.normalize_effort("medium", prefer_high=False)
      return "high"

    if phase_up == "FIX":
      if is_pure_read_io:
        return "low"
      return high
    if phase_up in ("DESIGN", "COMPUTE", "OPTIMIZE"):
      if is_pure_read_io:
        return "low"
      if is_visual_only:
        return self.normalize_effort("medium", prefer_high=False)
      return "high"
    if phase_up == "DISCOVERY":
      if is_pure_read_io:
        return "low"
      if is_write_code:
        return "high"
      if is_active_eng or turn_index >= 18:
        # On models supporting `medium` (Gemini 4 / GPT-6 / Claude), keep routine
        # discovery bash probes at `medium` until DESIGN/COMPUTE; on models
        # without `medium` (DeepSeek), promote to `high` to prevent starvation.
        return self.normalize_effort("medium", prefer_high=True)
      return self.normalize_effort("medium", prefer_high=False)
    if phase_up in ("DELIVER", "AUDIT"):
      if is_pure_read_io:
        return "low"
      return self.normalize_effort("medium", prefer_high=True)
    return high

  def summary_line(self) -> str:
    """Returns a compact telemetry string for session logs and Writeup plots."""
    cache_pct = (
        100.0 * self.total.cached_tokens / self.total.input_tokens
        if self.total.input_tokens
        else 0.0
    )
    parts = [
        f"total=${self.total.cost_usd:.3f}",
        f"calls={self.total.calls}",
        f"in={self.total.input_tokens}",
        f"cached={self.total.cached_tokens}({cache_pct:.0f}%)",
        f"out={self.total.output_tokens}",
    ]
    for name, st in sorted(self.by_phase.items()):
      parts.append(f"{name}=${st.cost_usd:.3f}({st.calls}c)")
    return "pareto: " + " | ".join(parts)
