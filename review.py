"""Small, task-independent checks for the optional source-only review stage."""
from __future__ import annotations

import ast
import json
import math
import operator
import re
from typing import Any


_RISK = re.compile(
    r"\b(?:validat\w*|reconcil\w*|compli\w*|verif\w*|simulat\w*|calculat\w*|"
    r"assess\w*|sizing|capacity|thresholds?|load[s]?|design|rout(?:e|ing)|"
    r"optimi[sz]\w*|clearances?|tolerance[s]?|revis\w*|addend\w*)\b",
    re.I,
)


def probe_budget(task: str, left: float | None, margin: float, max_turns: int,
                 verifier_turns: int) -> tuple[int, float]:
  """Reserve most of the review budget for inspecting the actual deliverables."""
  if not _RISK.search(task) or (left is not None and left - margin < 1500):
    return 0, 0.0
  turns = min(max_turns, verifier_turns // 4, 8)
  if turns < 2:
    return 0, 0.0
  return turns, min(240.0, (left - margin) * 0.06 if left is not None else 240.0)


def calculate(expression: str) -> str:
  """Limited scalar arithmetic for the probe, which has no shell or file writes."""
  ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
         ast.Div: operator.truediv, ast.Pow: math.pow}
  funcs = {"sqrt": math.sqrt, "abs": abs, "min": min, "max": max}

  def value(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
      result = float(node.value)
    elif isinstance(node, ast.Name) and node.id == "pi":
      result = math.pi
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
      result = value(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
    elif isinstance(node, ast.BinOp) and type(node.op) in ops:
      result = ops[type(node.op)](value(node.left), value(node.right))
    elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
          and node.func.id in funcs and not node.keywords):
      result = funcs[node.func.id](*(value(a) for a in node.args))
    else:
      raise ValueError("unsupported expression")
    if not math.isfinite(result):
      raise ValueError("non-finite result")
    return result

  try:
    if len(expression) > 500:
      raise ValueError("expression too long")
    return str(value(ast.parse(expression.strip(), mode="eval").body))
  except (SyntaxError, ArithmeticError, TypeError, ValueError, RecursionError):
    return "error: use finite numbers, + - * / ** sqrt abs min max pi"


def rows(items: Any, fields: tuple[str, ...], limit: int) -> list[dict[str, str]]:
  """Retain bounded, structured claims only. No claim is an automatic pass."""
  result = []
  if isinstance(items, list):
    for item in items[:limit]:
      if isinstance(item, dict) and all(
          isinstance(item.get(k), str) and item[k].strip() for k in fields
      ):
        result.append({k: item[k].strip()[:400] for k in fields})
  return result


EVIDENCE_FIELDS = ("requirement", "source", "method", "result", "location")


def merge_evidence(previous: list[dict], items: Any) -> list[dict[str, str]]:
  # A correction replaces the previous claim at the same target, across compactions.
  index = {(r["requirement"], r["location"]): r for r in previous}
  for row in rows(items, EVIDENCE_FIELDS, 24):
    index[row["requirement"], row["location"]] = row
  return list(index.values())[-24:]


def parse_probe(raw: str) -> list[dict[str, str]]:
  if not raw or len(raw) > 16000:
    return []
  try:
    obj = json.loads(re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw, flags=re.I))
  except (ValueError, RecursionError):
    return []
  if not isinstance(obj, dict):
    return []
  checks = rows(obj.get("checks"), ("requirement", "source", "method", "expected", "status"), 3)
  return [r for r in checks if r["status"].lower() == "derived"]


def comparison(checks: list[dict[str, str]], verdict: str) -> dict[int, str]:
  """Do not infer agreement from missing or conflicting comparison lines."""
  outcomes = {i: "MISSING" for i in range(1, len(checks) + 1)}
  for match in re.finditer(
      r"^\s*(?:[-*]\s*)?CHECK\s+([1-3])\s*:\s*(MATCH|CONFLICT|UNKNOWN)\b([^\n]*)",
      verdict, re.I | re.M,
  ):
    i, label = int(match[1]), match[2].upper()
    if i in outcomes:
      if not match[3].strip(" .-:—") and label == "MATCH":
        label = "UNKNOWN"
      if outcomes[i] == "CONFLICT" or label == "CONFLICT":
        outcomes[i] = "CONFLICT"
      elif outcomes[i] in (label, "MISSING"):
        outcomes[i] = label
      else:
        outcomes[i] = "UNKNOWN"
  return outcomes
