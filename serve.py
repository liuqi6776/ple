# Copyright 2026 PLE-Apex Contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""PLE-Apex: Evidence-First, Multimodal, G=1 Verified Engineering Harness.

Built on the PLE WebSocket serve protocol (`taskbridge.py`) and OpenAI-compatible
streaming Chat Completions / Responses APIs, designed to dominate the Stage 2
(Mean Score, USD Cost/Task) Pareto frontier across all 11 Google-sponsored models.

Key pillars (each toggleable via `submission.yaml` env vars for clean ablations):
  1. Phase 0 zero-token deterministic workspace/toolchain/MCP recon (`ENABLE_RECON`)
  2. Serve-side multimodal PDF/drawing/crop vision + Excel/DOCX audit (`ENABLE_VISION`)
  3. In-memory G=1 engineering contract + deterministic integrity gate (`ENABLE_AUDIT_GATE`)
  4. Independent adversarial verifier with fresh context (`ENABLE_VERIFIER`)
  5. Pareto cost engine: prefix-stable caching, adaptive reasoning_effort,
     and large-output offloading (`EFFORT_POLICY`, `OFFLOAD_CHARS`)
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
import posixpath
import re
import sys
import types
from typing import Any

import audit_tools
import memory_graph
import ontology_graph
from ontology_graph import is_verdict_pass, verdict_has_critical
import openai
import pareto_ctrl
import procedural_graph
import prompts
import recon
import review
import rl_policy
import taskbridge
import tool_evidence
import vision_tools

MODEL = os.environ.get("MODEL_NAME", "")
RESPONSES_MODELS = ("gpt-6",)
RESPONSES_ONLY = re.compile(
    r"/v1/responses|not supported.{0,80} in /v1/chat/completions"
)

def _parse_int_or_auto(raw: str, auto_val: int) -> int:
  s = (raw or "").strip().lower()
  if not s or s == "auto":
    return auto_val
  try:
    v = int(s)
    return v if v > 0 else auto_val
  except ValueError:
    return auto_val


def default_max_output_tokens(model_name: str) -> int:
  """Selects optimal max completion ceiling per model family unless overridden."""
  low = (model_name or "").lower()
  if "gpt-6" in low:
    auto_val = 128_000
  elif any(m in low for m in ("gemini-4", "deepseek-")):
    auto_val = 65_536
  else:
    auto_val = 32_000
  return _parse_int_or_auto(os.environ.get("MAX_OUTPUT_TOKENS", "auto"), auto_val)


def default_compact_tokens(model_name: str) -> int:
  """Selects cache-preserving compaction threshold (~72% of window) per model family."""
  low = (model_name or "").lower()
  if any(m in low for m in ("gemini-4", "gemini-3", "claude-opus-5", "claude-sonnet-4")):
    auto_val = 720_000
  elif any(m in low for m in ("deepseek-", "gpt-6", "glm-5")):
    auto_val = 200_000
  elif any(m in low for m in ("gpt-oss", "llama", "gemma")):
    auto_val = 96_000
  else:
    auto_val = 180_000
  return _parse_int_or_auto(os.environ.get("COMPACT_AT_TOKENS", "auto"), auto_val)


def default_vision_supported(model_name: str) -> bool:
  """Returns False for known text-only model families so OCR+Vector bridge activates on Call 1."""
  if not ENABLE_VISION:
    return False
  low = (model_name or "").lower()
  if any(m in low for m in ("deepseek-", "gpt-oss")):
    return False
  return True


COMPACT_AT_TOKENS = default_compact_tokens(MODEL)
LARGE_CONTEXT_MODELS = ("gemini-4", "gemini-3", "deepseek-", "claude-opus-5")
TOOL_RESULT_CHARS = 28_000
OFFLOAD_CHARS = int(os.environ.get("OFFLOAD_CHARS", "24000"))
DIRECT_MCP_CHARS = 40_000
MAX_TOOLS = 128
MAX_PARALLEL_TOOLS = 6
MAX_SUBAGENT_BATCHES = 4
PARALLEL_SAFE_TOOLS = frozenset({
    "read_file",
    "inspect_pdf_pages",
    "inspect_pdf_vectors",
    "inspect_image",
    "inspect_ifc",
    "inspect_spreadsheet",
    "inspect_docx",
    "inspect_dxf",
    "inspect_email",
    "search_documents",
    "mcp_find",
})
KEEP_RECENT_RESULTS = 12
MAX_IMAGES_PER_TURN = 4
MAX_QUEUED_IMAGES = 12
FINISH_MARGIN_SEC = 180
RETRY_WAITS = (5, 10, 20, 30, 45, 60, 60, 90, 90, 120)

ENABLE_RECON = os.environ.get("ENABLE_RECON", "1") == "1"
ENABLE_VISION = os.environ.get("ENABLE_VISION", "1") == "1"
ENABLE_SUBAGENTS = os.environ.get("ENABLE_SUBAGENTS", "1") == "1"
ENABLE_AUDIT_GATE = os.environ.get("ENABLE_AUDIT_GATE", "1") == "1"
ENABLE_VERIFIER = os.environ.get("ENABLE_VERIFIER", "1") == "1"
ENABLE_PROCEDURAL_GRAPH = os.environ.get("ENABLE_PROCEDURAL_GRAPH", "0") == "1"
ENABLE_MEMORY_GRAPH = os.environ.get("ENABLE_MEMORY_GRAPH", "1") == "1"
ENABLE_ONTOLOGY_GRAPH = os.environ.get("ENABLE_ONTOLOGY_GRAPH", "1") == "1"
ENABLE_RL_POLICY = os.environ.get("ENABLE_RL_POLICY", "1") == "1"
RL_SHADOW = os.environ.get("RL_SHADOW", "1") == "1"
ENABLE_ONLINE_RL = os.environ.get("ENABLE_ONLINE_RL", "0") == "1"
ENABLE_PRUNER = os.environ.get("ENABLE_PRUNER", "1") == "1"
ENABLE_BLIND_PROBE = os.environ.get("ENABLE_BLIND_PROBE", "1") == "1"
BLIND_PROBE_MAX_TURNS = int(os.environ.get("BLIND_PROBE_MAX_TURNS", "6"))
PROMPT_PROFILE = os.environ.get("PROMPT_PROFILE", "full").strip().lower()
if PROMPT_PROFILE not in ("full", "lite"):
  raise ValueError("PROMPT_PROFILE must be full or lite")
MG_SILENT = os.environ.get("MG_SILENT", "1") == "1"
MAX_VERIFY_ROUNDS = int(os.environ.get("MAX_VERIFY_ROUNDS", "2"))
VERIFIER_MAX_TURNS = int(os.environ.get("VERIFIER_MAX_TURNS", "28"))
WORKER_MAX_TURNS = int(os.environ.get("WORKER_MAX_TURNS", "200"))
FIX_MAX_TURNS = int(os.environ.get("FIX_MAX_TURNS", "40"))

_FILE_REF_RE = re.compile(
    r"[\w\-. ()/]+\.(?:pdf|docx|doc|xlsx|xlsm|xls|csv|dxf|dwg|fcstd|eml|md|txt|json|yaml|yml|xml|html|htm|pptx|ifc|sec|cc|idf|inp|png|jpg|jpeg|gif|webp)\b",
    re.I,
)


def extract_file_refs(text: str) -> set[str]:
  """Extracts referenced project file paths and basenames from tool args/output."""
  if not text:
    return set()
  out: set[str] = set()
  for m in _FILE_REF_RE.finditer(text[:40_000]):
    tok = m.group(0).strip().strip("\"'`()[]")
    if not tok:
      continue
    out.add(tok.lower())
    bn = posixpath.basename(tok).lower()
    if bn:
      out.add(bn)
  return out



CONTEXT_FULL = re.compile(
    r"context.?(length|window|size|limit)|maximum context|too many"
    r" tokens|prompt is too long|maximum prompt length"
    r"|(input|prompt|request|messages?)\b[^.]{0,40}(too long|exceed)"
    r"|exceed[^.]{0,40}(token|context)",
    re.I,
)
WINDOW_RE = re.compile(
    r"maximum context length (?:is |of )?(\d+)"
    r"|context (?:window|length|size)(?: limit)?(?: is| of)? (\d+)"
    r"|tokens? > (\d+) maximum|maximum number of tokens allowed \((\d+)\)"
    r"|maximum prompt length is (\d+)",
    re.I,
)
PROMPT_RE = re.compile(
    r"(\d+) input tokens|(\d+) in the messages|prompt is too long: (\d+)"
    r"|input token count \((\d+)\)|request contains (\d+) tokens",
    re.I,
)
MIN_OUTPUT = 1024
UNREAD_KEEP = 600
CONTEXT_MARGIN = 1024
UNSUPPORTED = re.compile(
    r"unsupported|unrecogni[sz]ed|unknown|not supported|does not support|not"
    r" (allowed|permitted)|extra (inputs|fields)|unexpected",
    re.I,
)
VISION_UNSUPPORTED = re.compile(
    r"image_url|multimodal|vision|does not support image|images? (?:(?:are|is) )?not supported",
    re.I,
)
CALL_FIELDS = {"index", "id", "type", "function"}
FUNCTION_FIELDS = {"name", "arguments"}
DELTA_FIELDS = {
    "role",
    "content",
    "tool_calls",
    "function_call",
    "refusal",
    "audio",
    "annotations",
    "reasoning_content",
    "reasoning",
}
BAD_REQUEST = frozenset({
    "invalid_request_error",
    "context_length_exceeded",
    "invalid_value",
    "invalid_prompt",
})

def default_http_timeout(model_name: str) -> openai.Timeout:
  """Selects stream-idle & request timeouts aligned with PLE's 30-min egress proxy.

  Frontier reasoning models (`gemini-4-neon`, `claude-opus-5-5`, `gpt-6`, etc.)
  can think silently for 5–15 minutes before emitting their first SSE chunk
  (`docs/models.md`); fast-streaming local `deepseek-*` endpoints keep a shorter
  read timeout to recover quickly from stalled sockets.
  """
  override = os.environ.get("MODEL_READ_TIMEOUT_SEC", "").strip()
  if override:
    try:
      r_sec = max(60.0, float(override))
      return openai.Timeout(max(r_sec + 300.0, 1800.0), connect=30.0, read=r_sec, write=180.0)
    except ValueError:
      pass
  low = (model_name or "").lower()
  if "deepseek-" in low:
    return openai.Timeout(300.0, connect=30.0, read=240.0, write=120.0)
  return openai.Timeout(1800.0, connect=30.0, read=1500.0, write=180.0)


def sanitize_protocol_str(value: str) -> str:
  """Strips NUL bytes and replaces unpaired UTF-16 surrogates to prevent malformed WS frames."""
  if not value:
    return ""
  return value.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")


def normalize_container_path(workdir: str, raw_path: str) -> str:
  """Resolves `raw_path` against `workdir` while collapsing accidental `/filesystem/filesystem/` double-root prefixes."""
  clean = sanitize_protocol_str(str(raw_path or "")).strip()
  if not clean:
    return ""
  w_norm = posixpath.normpath(sanitize_protocol_str(workdir or "/") or "/")
  if clean.startswith("/"):
    resolved = posixpath.normpath(clean)
  else:
    rel = posixpath.normpath(clean)
    if w_norm in ("/filesystem", "/app"):
      root_tok = w_norm.lstrip("/")
      if rel == root_tok:
        resolved = w_norm
      elif rel.startswith(root_tok + "/"):
        resolved = posixpath.normpath("/" + rel)
      else:
        resolved = posixpath.normpath(posixpath.join(w_norm, rel))
    else:
      resolved = posixpath.normpath(posixpath.join(w_norm, rel))
  for dup_root in ("/filesystem", "/app"):
    if resolved == f"{dup_root}{dup_root}":
      return dup_root
    if resolved.startswith(f"{dup_root}{dup_root}/"):
      return dup_root + resolved[len(dup_root) * 2 :]
  return resolved


client = openai.AsyncOpenAI(
    base_url=os.environ.get("MODEL_BASE_URL"),
    api_key=os.environ.get("MODEL_API_KEY") or "none",
    max_retries=0,
    timeout=default_http_timeout(MODEL),
)


def make_tool(
    name: str, description: str, required: list[str], **properties: Any
) -> dict[str, Any]:
  return {
      "type": "function",
      "function": {
          "name": name,
          "description": description,
          "parameters": {
              "type": "object",
              "properties": properties,
              "required": required,
          },
      },
  }


CORE_TOOLS = [
    make_tool(
        "bash",
        "Run a bash command in the task container and return exit code + output."
        " Each call runs in a fresh shell in workdir; put scratch files in"
        " /tmp/ple_work/ rather than deliverable directories.",
        ["command"],
        command={"type": "string"},
        timeout_sec={
            "type": "integer",
            "description": "Timeout in seconds (default 300, max 600).",
        },
    ),
    make_tool(
        "read_file",
        "Read a file from the task container: text files return numbered lines"
        " (supports offset and limit pagination); PNG/JPEG/GIF/WEBP images"
        " automatically return as visual inspection frames.",
        ["path"],
        path={"type": "string"},
        offset={
            "type": "integer",
            "description": "1-based starting line number for text files (default 1).",
        },
        limit={
            "type": "integer",
            "description": "Max lines to return for text files (default 1200).",
        },
    ),
    make_tool(
        "write_file",
        "Create or overwrite a text file in the task container (creates parent dirs).",
        ["path", "content"],
        path={"type": "string"},
        content={"type": "string"},
        append={"type": "boolean", "description": "Append to end of file."},
    ),
    make_tool(
        "edit_file",
        "Replace exact text in a task-container file.",
        ["path", "old_text", "new_text"],
        path={"type": "string"},
        old_text={"type": "string"},
        new_text={"type": "string"},
        replace_all={"type": "boolean"},
    ),
]

VISION_AND_OFFICE_TOOLS = [
    make_tool(
        "inspect_pdf_pages",
        "Render up to 4 pages of a PDF (with automatic [0..1] normalized"
        " coordinate grid on full sheets, or zoomed crop [x0,y0,x1,y1]) as"
        " multimodal images AND extract page text. Essential for reading"
        " engineering drawings, schedules, callouts, and revision clouds.",
        ["path"],
        path={"type": "string"},
        pages={
            "type": "string",
            "description": "1-based page spec, e.g. '1', '1,3', '2-4' (default '1').",
        },
        dpi={
            "type": "integer",
            "description": "Render DPI (72-300; default 150, auto-boosted to 240 when cropped).",
        },
        crop={
            "type": "array",
            "items": {"type": "number"},
            "description": "Optional normalized [x0, y0, x1, y1] zoom box in [0,1].",
        },
        include_text={"type": "boolean", "description": "Include extracted text (default true)."},
        grid={"type": "boolean", "description": "Optional [0..1] coordinate grid overlay (default false; set true only if you want grid ticks for cropping)."},
        ocr={"type": "boolean", "description": "Optional offline OCR extraction on dense schedules/labels (default false; auto-enabled on text-only models)."},
    ),
    make_tool(
        "inspect_pdf_vectors",
        "Extract exact normalized [x0,y0,x1,y1] text block bounding boxes"
        " (optionally regex-filtered), colored vector markup/redline regions,"
        " and embedded vector tables from a PDF page—ideal for locating exact"
        " crop boxes and schedules without blind trial-and-error cropping.",
        ["path"],
        path={"type": "string"},
        page={"type": "integer", "description": "1-based page number (default 1)."},
        query={"type": "string", "description": "Optional regex/keyword filter for text blocks."},
    ),
    make_tool(
        "inspect_image",
        "Visually inspect a PNG/JPEG/TIFF/WEBP image (with automatic [0..1]"
        " normalized coordinate grid on full sheets), optionally zoomed.",
        ["path"],
        path={"type": "string"},
        crop={
            "type": "array",
            "items": {"type": "number"},
            "description": "Optional normalized [x0, y0, x1, y1] zoom box in [0,1].",
        },
        grid={"type": "boolean", "description": "Optional [0..1] coordinate grid overlay (default false; set true only if you want grid ticks for cropping)."},
        ocr={"type": "boolean", "description": "Optional offline OCR extraction on dense schedules/labels (default false; auto-enabled on text-only models)."},
    ),
    make_tool(
        "inspect_ifc",
        "Run deterministic 3D BIM/IFC geometry inspection: entity counts,"
        " per-class elevation bands, MEP clashes and possible contacts,"
        " coordinate locations and connectivity diagnostics by system.",
        ["path"],
        path={"type": "string"},
        tolerance_mm={
            "type": "number",
            "description": "Maximum permitted solid overlap in mm from the brief. Default 2.",
        },
        clearance_mm={
            "type": "number",
            "description": "Optional extra clearance margin in mm (default 0.0 for hard solid clash check).",
        },
    ),
    make_tool(
        "inspect_spreadsheet",
        "Inspect an Excel (.xlsx/.xlsm) workbook showing BOTH live formulas and"
        " cached values, and automatically audit every sheet for #REF!/#DIV/0!/"
        "#VALUE!/#NAME?/#N/A/#NUM! errors and uncached formulas.",
        ["path"],
        path={"type": "string"},
        sheet={"type": "string", "description": "Optional sheet name (defaults to first sheet)."},
        max_rows={"type": "integer", "description": "Max rows to preview (default 80)."},
    ),
    make_tool(
        "inspect_docx",
        "Read paragraphs and tables from a Word (.docx) document cleanly.",
        ["path"],
        path={"type": "string"},
    ),
    make_tool(
        "inspect_dxf",
        "Parse an AutoCAD (.dxf) drawing: units, layers, bounding box, block"
        " insert counts, DIMENSION values, TEXT/MTEXT annotations, and polyline"
        " lengths by layer.",
        ["path"],
        path={"type": "string"},
        layer={"type": "string", "description": "Optional layer name filter."},
    ),
    make_tool(
        "inspect_email",
        "Parse an RFC-822 (.eml) email file showing headers, attachments, and"
        " decoded body.",
        ["path"],
        path={"type": "string"},
    ),
    make_tool(
        "search_documents",
        "Search a regex/keyword across ALL project PDF, DOCX, XLSX, EML, SEC,"
        " CSV, MD, and TXT files under a directory, returning exact file paths"
        " and PDF page numbers / sheet rows. Use FIRST on multi-PDF corpora!",
        ["query"],
        query={"type": "string", "description": "Case-insensitive regex or keyword."},
        root={
            "type": "string",
            "description": "Directory to search (defaults to workdir; pass /filesystem if project files live there).",
        },
        max_hits={"type": "integer", "description": "Max matches to return (default 35)."},
    ),
]

CALCULATE_TOOL = make_tool(
    "calculate", "Evaluate one numeric expression (+ - * / ** sqrt abs min max pi).",
    ["expression"], expression={"type": "string"},
)

CONTRACT_TOOL = make_tool(
    "update_contract",
    "Update your active engineering phase and structured in-memory contract"
    " (creates NO files in the container). Use early after reading the prompt"
    " and whenever transitioning phases.",
    ["phase"],
    phase={
        "type": "string",
        "enum": ["DISCOVERY", "DESIGN", "COMPUTE", "DELIVER", "OPTIMIZE", "AUDIT"],
    },
    deliverables={
        "type": "array",
        "items": {"type": "string"},
        "description": "Exact required deliverable paths/formats and MCP actions.",
    },
    hard_constraints={
        "type": "array",
        "items": {"type": "string"},
        "description": "Binding G=1 safety, code, clearance, clash, or format constraints.",
    },
    objective={
        "type": "string",
        "description": "Design objective O' to optimize once G=1 holds (if any).",
    },
    revisions={
        "type": "string",
        "description": "Latest authoritative document revisions / overriding emails.",
    },
    notes={"type": "string", "description": "Key status notes or verified values."},
    evidence={
        "type": "array",
        "description": "Key requirements, governing source/revision, check method, result with units, and exact output location or receipt.",
        "items": {
            "type": "object",
            "properties": {k: {"type": "string"} for k in review.EVIDENCE_FIELDS},
            "required": list(review.EVIDENCE_FIELDS),
        },
    },
)

MCP_DISCOVERY_TOOLS = [
    make_tool(
        "mcp_find",
        "Search the task's MCP tools by name or keywords to inspect schemas.",
        ["query"],
        query={"type": "string"},
    ),
    make_tool(
        "mcp_call",
        "Invoke one of the task's MCP tools.",
        ["tool", "arguments"],
        tool={"type": "string"},
        arguments={"type": "object"},
    ),
]

SUBAGENT_TOOL = make_tool(
    "delegate_subagents",
    "Run 1 to 4 focused, strictly READ-ONLY engineering specialist sub-agents"
    " IN PARALLEL inside isolated fresh contexts and return their structured"
    " findings. Ideal on 8+ file corpora to extract 100% of clauses, drawings,"
    " schedules, permits/emails, or independently re-derive calculations"
    " without bloating your main context window.",
    ["tasks"],
    tasks={
        "type": "array",
        "description": "1 to 4 parallel read-only specialist assignments.",
        "items": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Short specialist title, e.g. 'Specs & Addenda Extractor'.",
                },
                "goal": {
                    "type": "string",
                    "description": "Exact extraction or calculation question to answer, including required output structure.",
                },
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Specific container file paths or directories assigned to this specialist.",
                },
                "max_turns": {
                    "type": "integer",
                    "description": "Tool-turn cap for this specialist (default 10, max 14).",
                },
            },
            "required": ["name", "goal"],
        },
    },
)


def clip(text: str, limit: int = TOOL_RESULT_CHARS) -> str:
  if len(text) <= limit:
    return text
  head = limit * 2 // 3
  return (
      f"{text[:head]}\n[... {len(text) - limit} characters cut ...]\n"
      f"{text[-(limit - head):]}"
  )


def parse_arguments(call: dict[str, Any]) -> dict[str, Any] | str:
  def reject(constant):
    raise ValueError(f"{constant} is not valid JSON")

  try:
    args = json.loads(call["arguments"] or "{}", parse_constant=reject)
    if not isinstance(args, dict):
      raise ValueError("the arguments must be a JSON object")
    call["arguments"] = (
        json.dumps(args, ensure_ascii=False)
        .encode("utf-8", "replace")
        .decode("utf-8")
    )
    return args
  except ValueError as exc:
    call["arguments"] = "{}"
    return (
        f"error: the arguments are not a valid JSON object ({exc}); send the"
        " call again"
    )


def unique_name(name: str, taken: Any) -> str:
  candidate, n = name[:64], 1
  while candidate in taken:
    n += 1
    candidate = f"{name[:63 - len(str(n))]}_{n}"
  return candidate


def visible(text: str) -> str:
  return re.sub(r"<think>.*?(</think>|$)", "", text or "", flags=re.S).strip()


def extra_fields(part: Any, known: set[str]) -> dict[str, Any]:
  fields = getattr(part, "model_extra", None) or {}
  return {k: v for k, v in fields.items() if k not in known and v is not None}


def thinking_blocks(
    blocks: list[dict[str, Any]], new: list[Any]
) -> list[dict[str, Any]]:
  out = [dict(b) for b in blocks]
  for b in new:
    if not isinstance(b, dict):
      continue
    last = out[-1] if out else None
    if (
        last is None
        or last.get("signature")
        or last.get("data")
        or b.get("data")
        or last.get("type") != b.get("type")
    ):
      out.append(dict(b))
      continue
    last["thinking"] = (last.get("thinking") or "") + (b.get("thinking") or "")
    if b.get("signature"):
      last["signature"] = b["signature"]
  return out


def merged(old: Any, new: Any, key: str = "") -> Any:
  if key == "thinking_blocks" and isinstance(new, list):
    return thinking_blocks(old if isinstance(old, list) else [], new)
  if isinstance(old, dict) and isinstance(new, dict):
    return {**old, **{k: merged(old.get(k), v, k) for k, v in new.items()}}
  if isinstance(old, list) and isinstance(new, list):
    return old + new
  return new


def signed(block: Any) -> bool:
  return isinstance(block, dict) and bool(
      block.get("signature") or block.get("data")
  )


def drop_thinking(
    message: dict[str, Any], unless: Any = lambda block: False
) -> dict[str, Any]:
  if isinstance(message.get("thinking_blocks"), list):
    message["thinking_blocks"] = [
        b for b in message["thinking_blocks"] if unless(b)
    ]
  fields = message.get("provider_specific_fields")
  if isinstance(fields, dict) and isinstance(
      fields.get("thinking_blocks"), list
  ):
    message["provider_specific_fields"] = {
        **fields,
        "thinking_blocks": [b for b in fields["thinking_blocks"] if unless(b)],
    }
  return message


def strip_images_from_messages(messages: list[dict[str, Any]]) -> bool:
  """Replaces `image_url` blocks in user messages with text placeholders."""
  changed = False
  for m in messages:
    content = m.get("content")
    if not isinstance(content, list):
      continue
    new_parts = []
    for part in content:
      if isinstance(part, dict) and part.get("type") == "image_url":
        changed = True
        new_parts.append(
            {"type": "text", "text": "[image omitted: model does not support vision]"}
        )
      else:
        new_parts.append(part)
    m["content"] = new_parts
  return changed


def response_input(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
  items = []
  for m in messages:
    if m["role"] == "tool":
      items.append({
          "type": "function_call_output",
          "call_id": m["tool_call_id"],
          "output": m["content"],
      })
    elif m["role"] != "assistant":
      content = m["content"]
      if isinstance(content, list):
        conv = []
        for p in content:
          if isinstance(p, dict) and p.get("type") == "text":
            conv.append({"type": "input_text", "text": p.get("text", "")})
          elif isinstance(p, dict) and p.get("type") == "image_url":
            url = (p.get("image_url") or {}).get("url", "")
            conv.append({"type": "input_image", "image_url": url})
        content = conv
      items.append({"role": m["role"], "content": content})
    elif "output_items" in m:
      calls = iter(m.get("tool_calls") or [])
      for item in m["output_items"]:
        call = next(calls, None) if item.get("type") == "function_call" else None
        if call:
          item = {
              **item,
              "call_id": call["id"],
              "name": call["function"]["name"],
              "arguments": call["function"]["arguments"],
          }
        items.append(item)
    else:
      if m.get("content"):
        items.append({"role": "assistant", "content": m["content"]})
      items += [
          {
              "type": "function_call",
              "call_id": c["id"],
              "name": c["function"]["name"],
              "arguments": c["function"]["arguments"],
          }
          for c in m.get("tool_calls") or []
      ]
  return items


def chat_usage(usage: Any) -> Any:
  if usage is None:
    return None
  details = getattr(usage, "input_tokens_details", None)
  return types.SimpleNamespace(
      prompt_tokens=usage.input_tokens or 0,
      completion_tokens=usage.output_tokens or 0,
      prompt_tokens_details=types.SimpleNamespace(
          cached_tokens=getattr(details, "cached_tokens", 0) or 0
      ),
  )


class MCPServer(taskbridge.MCPClient):
  def __init__(self, session: taskbridge.Session, spec: dict[str, Any]):
    super().__init__(session, spec["url"], client="ple-apex")
    self.name = spec["name"]
    self.tools: list[dict[str, Any]] = []

  async def start(self) -> None:
    await self.initialize()
    self.tools = await self.list_tools()

  async def call_with_images(
      self,
      name: str,
      arguments: dict[str, Any],
      *,
      vision_supported: bool = True,
  ) -> tuple[str, list[dict[str, str]]]:
    result = await self.call_tool(name, arguments)
    parts: list[str] = []
    imgs: list[dict[str, str]] = []
    content = (
        result.get("content") if isinstance(result.get("content"), list) else []
    )
    for item in content:
      kind = item.get("type") if isinstance(item, dict) else None
      if kind == "text":
        parts.append(str(item.get("text", "")))
      elif kind == "image":
        b64_data = str(item.get("data") or "").strip()
        mime = str(item.get("mimeType") or "image/png").strip() or "image/png"
        if b64_data and len(b64_data) <= 10_000_000:
          lbl = f"mcp:{self.name}/{name}#{len(imgs) + 1}"
          if vision_supported:
            imgs.append({"label": lbl, "data_url": f"data:{mime};base64,{b64_data}"})
            parts.append(f"[MCP visual frame `{lbl}` ({mime}) attached for inspection]")
          else:
            ocr_txt = await self._ocr_mcp_b64(b64_data, lbl)
            parts.append(
                f"[MCP image `{lbl}` ({mime}) OCR]:\n{ocr_txt}"
                if ocr_txt
                else f"[MCP image `{lbl}` ({mime}) received]"
            )
        else:
          parts.append(f"[MCP image ({mime}) omitted: empty or >10MB]")
      elif kind == "resource":
        res_obj = item.get("resource") if isinstance(item.get("resource"), dict) else {}
        r_mime = str(res_obj.get("mimeType") or "").strip()
        r_blob = str(res_obj.get("blob") or "").strip()
        if r_blob and r_mime.startswith("image/") and len(r_blob) <= 10_000_000:
          lbl = f"mcp:{self.name}/{name}#res{len(imgs) + 1}"
          if vision_supported:
            imgs.append({"label": lbl, "data_url": f"data:{r_mime};base64,{r_blob}"})
            parts.append(f"[MCP resource image `{lbl}` ({r_mime}) attached]")
          else:
            ocr_txt = await self._ocr_mcp_b64(r_blob, lbl)
            parts.append(
                f"[MCP resource image `{lbl}` ({r_mime}) OCR]:\n{ocr_txt}"
                if ocr_txt
                else f"[MCP resource image `{lbl}` ({r_mime})]"
            )
        else:
          parts.append(json.dumps(item.get("resource"))[:TOOL_RESULT_CHARS])
      elif kind == "resource_link":
        parts.append(json.dumps(item)[:TOOL_RESULT_CHARS])
      else:
        parts.append(f"[{kind or 'unknown'} content not shown]")
    if result.get("structuredContent") is not None:
      structured = json.dumps(result["structuredContent"])
      if structured not in parts:
        parts.append(structured)
    text = "\n".join(parts) or "(no content)"
    return (f"error: {text}" if result.get("isError") else text), imgs

  async def _ocr_mcp_b64(self, b64_data: str, label: str) -> str:
    try:
      import base64 as _b64
      import io as _io
      from PIL import Image as _PILImage
      raw = _b64.b64decode(b64_data)
      pil_img = _PILImage.open(_io.BytesIO(raw))
      return await vision_tools.ocr_pil_image(pil_img, cache_key=(label, 0, "mcp"))
    except Exception:
      return ""

  async def call(self, name: str, arguments: dict[str, Any]) -> str:
    txt, _ = await self.call_with_images(name, arguments, vision_supported=False)
    return txt


class Reply:
  def __init__(self):
    self.text, self.reasoning, self.calls, self.usage, self.finish = (
        "",
        "",
        {},
        None,
        None,
    )
    self.extra: dict[str, Any] = {}
    self._by_index: dict[Any, int] = {}
    self._by_id: dict[str, int] = {}
    self._last: int | None = None

  def add_call(self, part: Any) -> None:
    index = getattr(part, "index", None)
    call_id = getattr(part, "id", None) or ""
    function = getattr(part, "function", None)
    name = (getattr(function, "name", None) or "") if function else ""
    key = self._by_index.get(index) if index is not None else None
    if key is not None and call_id and self.calls[key]["id"] not in ("", call_id):
      key = None
    if (
        key is not None
        and not call_id
        and name
        and self._another_call(self.calls[key], name)
    ):
      key = None
    if key is None and call_id:
      key = self._by_id.get(call_id)
    if (
        key is None
        and index is None
        and not call_id
        and self._last is not None
        and not (name and self._another_call(self.calls[self._last], name))
    ):
      key = self._last
    if key is None:
      key = len(self.calls)
      self.calls[key] = {
          "id": "",
          "name": "",
          "arguments": "",
          "extra": {},
          "function_extra": {},
      }
    if index is not None:
      self._by_index[index] = key
    if call_id:
      self._by_id[call_id] = key
    call = self.calls[key]
    call["id"] = call["id"] or call_id
    call["name"] = call["name"] or name
    call["arguments"] += (
        (getattr(function, "arguments", None) or "") if function else ""
    )
    call["extra"] = merged(call["extra"], extra_fields(part, CALL_FIELDS))
    if function:
      call["function_extra"] = merged(
          call["function_extra"], extra_fields(function, FUNCTION_FIELDS)
      )
    self._last = key

  @staticmethod
  def _another_call(call: dict[str, Any], name: str) -> bool:
    if not call["name"]:
      return False
    if name != call["name"]:
      return True
    try:
      return isinstance(json.loads(call["arguments"]), dict)
    except ValueError:
      return False

  def message(self) -> dict[str, Any]:
    message: dict[str, Any] = {
        **self.extra,
        "role": "assistant",
        "content": self.text or None,
    }
    if self.calls:
      message["tool_calls"] = [
          {
              **c["extra"],
              "id": c["id"],
              "type": "function",
              "function": {
                  **c["function_extra"],
                  "name": c["name"],
                  "arguments": c["arguments"],
              },
          }
          for c in self.calls.values()
      ]
    if self.reasoning:
      message["reasoning_content"] = self.reasoning
    return drop_thinking(message, unless=signed)


class OutOfTime(Exception):
  pass


class CutOff(asyncio.TimeoutError):
  pass


class StreamBadRequest(openai.OpenAIError):
  pass


class StreamCut(openai.OpenAIError):
  pass


def stream_error(error: Any) -> openai.OpenAIError:
  def field(name: str) -> Any:
    return error.get(name) if isinstance(error, dict) else getattr(error, name, None)

  message = str(field("message") or "")
  named = {field("type"), field("code")} & BAD_REQUEST
  if named or CONTEXT_FULL.search(message):
    return StreamBadRequest(message)
  return StreamCut(f"the stream reported an error: {message}")


class RoleRunner:
  """Runs one streaming tool-calling conversation (Worker, Verifier, or Subagent)."""

  def __init__(
      self,
      *,
      role: str,
      session: taskbridge.Session,
      tracker: pareto_ctrl.ParetoTracker,
      tools: list[dict[str, Any]],
      mcp_map: dict[str, tuple[MCPServer, dict[str, Any]]],
      shared_state: dict[str, Any],
      finish_margin: float,
      read_only: bool = False,
      pg: procedural_graph.ProceduralGraphRuntime | None = None,
      mg: memory_graph.EngineeringMemoryGraph | None = None,
      og: ontology_graph.OntologyAgentGraph | None = None,
      max_parallel_tools: int = MAX_PARALLEL_TOOLS,
      subagent_tools: list[dict[str, Any]] | None = None,
      mcp_prompt_section: str = "",
  ):
    self.role = role
    self.session = session
    self.tracker = tracker
    self.tools = tools
    self.mcp = mcp_map
    self.shared = shared_state
    self.finish_margin = finish_margin
    self.read_only = read_only
    self.pg = pg
    self.mg = mg
    self.og = og
    self.max_parallel_tools = max(1, max_parallel_tools)
    self.subagent_tools = subagent_tools
    self.mcp_prompt_section = mcp_prompt_section

    self.messages: list[dict[str, Any]] = []
    self.prompt_tokens = 0
    self.output_ceiling = default_max_output_tokens(MODEL)
    self.context_window: int | None = None
    self.max_output = self.output_ceiling
    self.token_limit = "max_completion_tokens"
    self.effort_supported = True
    self.responses = MODEL.lower().startswith(RESPONSES_MODELS)
    self.turn_index = 0
    self.tool_call_count = 0
    self.last_tool_names: list[str] = []
    self.pending_images: list[dict[str, str]] = []
    self._unconfirmed_image_paths: set[str] = set()
    self.has_new_images = False
    self.length_backoff = 0
    self.visual_call_count = 0
    self._visual_nudged = False
    self._budget_80_warned = False
    self.subagent_batches_used = 0
    self._worker_has_reply = False
    self._last_compact_tokens = 0
    self._just_compacted = False

  def start(self, system_prompt: str, user_prompt: str) -> None:
    self.pending_images.clear()
    self._unconfirmed_image_paths.clear()
    self.messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

  def append_user(self, text: str) -> None:
    """Appends user text while guaranteeing no consecutive `role='user'` messages."""
    if self.messages and self.messages[-1].get("role") == "user":
      prev = self.messages[-1].get("content")
      if isinstance(prev, str):
        if text not in prev:
          self.messages[-1]["content"] = f"{prev}\n\n{text}"
        return
      if isinstance(prev, list):
        self.messages[-1]["content"] = list(prev) + [{"type": "text", "text": text}]
        return
    self.messages.append({"role": "user", "content": text})

  def _attach_images(self) -> None:
    """Deliver full-resolution frames in order within the existing per-turn budget."""
    if not self.pending_images:
      return
    if not self.shared.get("vision_supported", True):
      self.pending_images.clear()
      self.append_user("Visual inputs unavailable. Reopen drawings with OCR or inspect their geometry.")
      return
    frames = self.pending_images[:MAX_IMAGES_PER_TURN]
    del self.pending_images[:MAX_IMAGES_PER_TURN]
    header = "[Visual inspection frames in order: " + ", ".join(i["label"] for i in frames) + "]"
    if self.pending_images:
      header += (
          f" {len(self.pending_images)} more frames queued for subsequent turns. "
          "Do not rely on unseen sheets. Continue with the current batch before finalizing."
      )
    parts = [{"type": "text", "text": header}]
    for frame in frames:
      parts.append({"type": "image_url", "image_url": {"url": frame["data_url"]}})
      if frame.get("source_path"):
        self._unconfirmed_image_paths.add(frame["source_path"])
    self.messages.append({"role": "user", "content": parts})
    self.has_new_images = True

  async def run_until_answer(
      self,
      *,
      reserve: float,
      update_final: bool = False,
      max_turns: int = 200,
      stage_phase: str | None = None,
  ) -> str:
    nudges, head, stage_turns = 0, "", 0
    stage_start_left = self.session.time_left()
    stage_budget = (
        max(1.0, stage_start_left - reserve)
        if stage_start_left is not None
        else None
    )
    while stage_turns < max_turns:
      left = self.session.time_left()
      if left is not None and left < reserve:
        if self.role == "probe":
          return ""
        return await self.finish("Time is almost up for this stage.", reserve=self.finish_margin)
      phase = (
          "verify"
          if self.role == "verifier"
          else (
              "subagent"
              if self.role == "subagent"
              else (stage_phase or str(self.shared.get("phase") or "DISCOVERY").lower())
          )
      )
      effort = self.tracker.choose_effort(
          role=self.role,
          phase=phase,
          turn_index=self.turn_index,
          last_tool_names=self.last_tool_names,
          has_new_images=self.has_new_images,
          wrapping_up=False,
      )
      if self.length_backoff > 0 and effort:
        # Step down reasoning effort after reasoning-only max-token truncation
        step_down = {"max": "high", "high": "medium", "medium": "low", "low": "low"}
        for _ in range(min(self.length_backoff, 3)):
          effort = step_down.get(effort, "low")
        effort = self.tracker.normalize_effort(effort, prefer_high=False)
      self.has_new_images = False
      try:
        reply = await self.complete(
            tool_choice="auto",
            reserve=reserve,
            head=head,
            effort=effort,
            phase=phase,
        )
      except (OutOfTime, CutOff):
        return await self.finish("Time budget reached for this stage.", reserve=self.finish_margin)
      except (openai.APIError, StreamCut) as exc:
        if self.role == "worker" and not self._worker_has_reply:
          # Exit with non-zero error before any model output so PLE Stage 2
          # counts this task as "not started" and retries up to 3 attempts!
          raise
        await self.session.log(
            f"transient model error exhausted retries ({str(exc)[:220]}); wrapping up gracefully"
        )
        return await self.finish(
            "Model endpoint experienced repeated transient errors.",
            reserve=self.finish_margin,
        )

      self._worker_has_reply = True
      self.turn_index += 1
      stage_turns += 1
      arguments = [parse_arguments(call) for call in reply.calls.values()]
      if reply.text or reply.calls:
        self.messages.append(reply.message())
      text = visible(head + reply.text)
      if update_final and text:
        self.session.final_message = text

      if not reply.calls:
        if self.pending_images and reply.text and reply.finish != "length" and stage_turns < max_turns:
          self._attach_images()
          nudges, head = 0, ""
          continue
        if not visible(reply.text):
          if self.role == "probe":
            return ""
          # Empty reply without tool call: step down reasoning effort without
          # wiping conversation history unless context is genuinely >65% full!
          self.length_backoff = min(self.length_backoff + 1, 3)
          if self.messages and self.messages[-1].get("role") == "assistant":
            self.messages.pop()
          await self.session.log(
              f"empty reply without tool call (finish={reply.finish},"
              f" tokens={self.prompt_tokens}, backoff={self.length_backoff})"
          )
          max_empty_nudges = 3 if reply.finish == "length" else 2
          if nudges < max_empty_nudges:
            nudges += 1
            if nudges >= 2 and self.prompt_tokens > int(self.compact_at() * 0.65):
              await self.compact(force=True)
              self._last_compact_tokens = self.prompt_tokens
            if reply.finish == "length":
              if nudges == 1:
                self.append_user(
                    "CRITICAL OVERTHINKING TRAP (`finish=length`): Your internal"
                    " chain-of-thought exhausted the entire output token ceiling"
                    " and was cut off BEFORE emitting any tool call! DO NOT derive"
                    " 3D geometry, meshes, coordinates, or full programs mentally!"
                    " Think for AT MOST 5 short sentences, and IMMEDIATELY invoke"
                    " `bash` to write and run a small step-1 Python prototype in"
                    " `/tmp/ple_work/step1.py` (<= 80 lines) so Python computes"
                    " and prints the numbers iteratively!"
                )
              else:
                self.append_user(
                    "EMERGENCY MICRO-STEP (`finish=length` repeated): Spend AT"
                    " MOST 2 sentences in internal reasoning and IMMEDIATELY call"
                    " `bash` with a short <= 30-line Python script in"
                    " `/tmp/ple_work/` right now! Do NOT plan the whole solution"
                    " in your head!"
                )
            else:
              self.append_user(
                  f"Your previous turn produced no visible output or tool call"
                  f" (finish={reply.finish}). Keep reasoning brief and IMMEDIATELY"
                  " emit your next concrete tool call (e.g., run Python via bash"
                  " to finish and package deliverables) or provide your concise"
                  " final summary if all deliverables are verified on disk."
              )
            continue
          return text or (
              "" if self.read_only else self.session.final_message
          )
        if visible(reply.text) and reply.finish == "length":
          nudges, head, self.length_backoff = 0, head + reply.text, 0
          self.append_user(
              f"Your reply hit the {self.max_output}-token output limit."
              " Continue where it stopped, and write long content to files"
              " with write_file rather than in a reply."
          )
          continue
        return text or (
            "" if self.read_only else self.session.final_message
        )

      nudges, head, self.length_backoff = 0, "", 0
      self.last_tool_names = []
      call_pairs = list(zip(reply.calls.values(), arguments))

      # Execute contiguous PARALLEL_SAFE_TOOLS batches concurrently while
      # respecting PLE's 8-request container limit across sub-agents.
      sem = asyncio.Semaphore(self.max_parallel_tools)

      async def _exec_one(
          call: dict[str, Any], args: dict[str, Any] | str
      ) -> tuple[dict[str, Any], str, list[dict[str, str]]]:
        if not isinstance(args, dict):
          res_txt = args
          if reply.finish == "length":
            res_txt += (
                f" Your reply hit the {self.max_output}-token output limit;"
                " write large files in parts."
            )
          return call, res_txt, []
        async with sem:
          res_txt, imgs = await self._run_tool_with_images(call["name"], args)
        return call, res_txt, imgs

      idx = 0
      executed: list[tuple[dict[str, Any], str, list[dict[str, str]]]] = []
      while idx < len(call_pairs):
        c0, a0 = call_pairs[idx]
        if isinstance(a0, dict) and c0["name"] in PARALLEL_SAFE_TOOLS:
          end = idx + 1
          while (
              end < len(call_pairs)
              and isinstance(call_pairs[end][1], dict)
              and call_pairs[end][0]["name"] in PARALLEL_SAFE_TOOLS
          ):
            end += 1
          batch = call_pairs[idx:end]
          if len(batch) > 1:
            executed.extend(
                await asyncio.gather(*(_exec_one(c, a) for c, a in batch))
            )
          else:
            executed.append(await _exec_one(c0, a0))
          idx = end
        else:
          executed.append(await _exec_one(c0, a0))
          idx += 1

      for call, result, imgs in executed:
        self.last_tool_names.append(call["name"])
        self.tool_call_count += 1
        if call["name"] in ("inspect_image", "inspect_pdf_pages"):
          self.visual_call_count += 1
        if imgs:
          room = max(0, MAX_IMAGES_PER_TURN + MAX_QUEUED_IMAGES - len(self.pending_images))
          self.pending_images.extend(imgs[:room])
          if len(imgs) > room:
            result += "\nFrame queue full. Not sent. Reopen separately: " + ", ".join(
                img["label"] for img in imgs[room:]
            )
        self.messages.append(
            {"role": "tool", "tool_call_id": call["id"], "content": result}
        )

      self._attach_images()

      # Auto-promote phase if model starts writing/editing or passes early
      # discovery without explicitly calling update_contract (cross-model safety)
      if self.role == "worker" and str(self.shared.get("phase") or "DISCOVERY").upper() == "DISCOVERY":
        if any(t in ("write_file", "edit_file") for t in self.last_tool_names) or stage_turns >= 20:
          self.shared["phase"] = "COMPUTE"

      # Cache-Preserving Dual-Graph (v2.1 Procedural Graph + v2.2 Memory Graph)
      pg_guidance = ""
      mg_guidance = ""
      if self.role == "worker" and (self.pg is not None or self.mg is not None):
        graph_batch = [
            (call, args, result)
            for (_, args), (call, result, _) in zip(call_pairs, executed)
        ]
        if self.pg is not None:
          pg_guidance = self.pg.observe_turn(
              graph_batch,
              shared_state=self.shared,
              stage_turns=stage_turns,
              max_turns=max_turns,
              mcp_names=set(self.mcp.keys()),
              just_compacted=self._just_compacted,
          )
          self._just_compacted = False
          if pg_guidance:
            await self.session.log(f"pg: {pg_guidance.strip().splitlines()[0]}")
        if self.mg is not None:
          mg_guidance = self.mg.observe_turn(
              graph_batch,
              shared_state=self.shared,
              mcp_names=set(self.mcp.keys()),
              current_pg_node=(self.pg.state.current_node if self.pg is not None else ""),
              stage_turns=stage_turns,
          )
          fshock_note = self.mg.observe_foreshock_step(graph_batch)
          if fshock_note:
            mg_guidance = f"{mg_guidance}{fshock_note}" if mg_guidance else fshock_note
          if mg_guidance:
            await self.session.log(f"mg: {mg_guidance.strip().splitlines()[0]}")

      # Clean Hermes-style 80% budget wrap-up + sparse milestone pacing (zero mid-turn spam)
      left = self.session.time_left()
      reminders = []
      if left is not None:
        mins = max(0, int((left - reserve) // 60))
        if (
            self.role == "worker"
            and stage_budget is not None
            and stage_budget >= 300
            and not self._budget_80_warned
            and (left - reserve) <= stage_budget * 0.20
        ):
          self._budget_80_warned = True
          reminders.append(
              f"80% of stage time budget used ({mins} min left) — stop open-ended exploration and ensure all final deliverables are generated, verified via verify_constraints.py, and packaged at exact target paths!"
          )
        elif mins <= 20 and stage_turns % 5 == 0:
          reminders.append(f"{mins} minutes left in this stage")
      if self.role == "worker" and max_turns >= 120:
        if stage_turns == 45:
          reminders.append(
              "Milestone (turn 45): ensure your design contract is locked and emit a complete compliant v1 deliverable early at its exact target path"
          )
        elif stage_turns == 110:
          reminders.append(
              "Milestone (turn 110): ensure all required deliverable files are written on disk, reconciled across files, and programmatically verified for G=1"
          )
        elif stage_turns == max_turns - 15:
          reminders.append(
              "CRITICAL: only 15 turns left in this stage — write and verify every required deliverable file at its exact target path IMMEDIATELY"
          )
      elif self.role == "probe" and stage_turns >= max_turns - 1:
        reminders.append("Return your checks JSON now. Leave unsupported expectations unknown.")
      elif self.role == "subagent" and stage_turns == max_turns - 2:
        reminders.append(
            "FINAL 2 SUB-AGENT TURNS: stop opening new files and return your dense structured findings citing exact file paths and clauses now!"
        )
      if self.role == "verifier" and max_turns >= 10:
        if stage_turns == max_turns // 2:
          reminders.append(
              f"Audit midpoint (turn {stage_turns}/{max_turns}): ensure ALL 5 audit gates are covered — including UNREAD ACTIVE SOURCE FILES, compliance/constraint register coverage & row rules, citation/licensing rules, cross-file numeric reconciliation, CAD/PDF integrity, and independent core physics/math re-computation"
          )
        elif stage_turns == max_turns - 5:
          reminders.append(
              "Audit wrap-up (5 tool turns left): finish remaining high-risk checks now and emit your concrete VERDICT: PASS or VERDICT: FIX_REQUIRED with numbered [CRITICAL G=0] / [OPTIMIZATION O'] items"
          )
        elif stage_turns == max_turns - 2:
          reminders.append(
              "FINAL 2 TOOL TURNS: stop opening new files and IMMEDIATELY emit your structured VERDICT: PASS or VERDICT: FIX_REQUIRED!"
          )
      if (
          self.role == "worker"
          and self.visual_call_count >= 48
          and not self._visual_nudged
      ):
        self._visual_nudged = True
        reminders.append(
            "Efficiency tip: 48+ visual inspections used — combine targeted visual verification with inspect_pdf_vectors, inspect_dxf, or Python verification scripts in /tmp/ple_work/ to complete deliverables accurately within budget"
        )
      if reminders or pg_guidance or mg_guidance:
        note_str = ("\n[" + " | ".join(reminders) + "]") if reminders else ""
        if pg_guidance:
          note_str += pg_guidance
        if mg_guidance:
          note_str += mg_guidance
        if self.messages[-1]["role"] == "tool":
          self.messages[-1]["content"] += note_str
        elif (
            self.messages[-1]["role"] == "user"
            and isinstance(self.messages[-1].get("content"), list)
            and self.messages[-1]["content"]
            and isinstance(self.messages[-1]["content"][0], dict)
            and self.messages[-1]["content"][0].get("type") == "text"
        ):
          self.messages[-1]["content"][0]["text"] += note_str

      if (
          self.prompt_tokens > self.compact_at()
          and self.prompt_tokens >= self._last_compact_tokens + 60_000
      ):
        await self.compact()
        self._last_compact_tokens = self.prompt_tokens

    return await self.finish("Maximum turn budget reached for this stage.", reserve=self.finish_margin)

  async def finish(self, why: str, reserve: float) -> str:
    if self.role == "probe":
      prompt_text = "Return the requested checks JSON now. No further tools or invented results."
      finish_phase = "probe"
    elif self.role == "verifier":
      prompt_text = (
          f"{why} Stop calling tools now and immediately emit your structured"
          " audit verdict strictly in the required format (FIRST LINE MUST BE"
          " `VERDICT: PASS` or `VERDICT: FIX_REQUIRED`): either `VERDICT: PASS`"
          " (ONLY if every critical gate passed with zero confirmed defects) or"
          " `VERDICT: FIX_REQUIRED` followed by a numbered list of every confirmed"
          " `[CRITICAL G=0]` defect and material `[OPTIMIZATION O']` opportunity"
          " (naming exact file, sheet/row, clause, and discrepancy)."
          " Include the required CHECK lines if independent expectations were supplied."
      )
      finish_phase = "verify"
    elif self.role == "subagent":
      prompt_text = (
          f"{why} Stop calling tools now and immediately return your dense,"
          " verbatim-cited structured report answering your assigned goal."
      )
      finish_phase = "subagent"
    else:
      prompt_text = (
          f"{why} Stop calling tools now and reply with your final summary:"
          " every delivered file path, MCP actions taken, key engineering"
          " numbers with units, and verification status."
      )
      finish_phase = "wrapup"
    self.append_user(prompt_text)
    left = self.session.time_left()
    if left is None:
      call_reserve = 0.0
    else:
      budget = min(180.0, max(60.0, left - 15.0))
      call_reserve = max(5.0, left - budget)
    effort = self.tracker.choose_effort(
        role=self.role,
        phase=finish_phase,
        turn_index=self.turn_index,
        last_tool_names=[],
        wrapping_up=True,
    )
    try:
      reply = await self.complete(
          tool_choice="none",
          reserve=call_reserve,
          head="",
          effort=effort,
          phase=finish_phase,
      )
      text = visible(reply.text)
    except (CutOff, openai.OpenAIError, OutOfTime):
      text = ""
    if self.role == "probe":
      return text
    if not text:
      # Rescue empty finish() (e.g., high-effort thinking exhaustion on large
      # 24-turn verifier contexts): compact old tool payloads and retry ONCE at
      # low effort so verdicts/summaries never silently return empty.
      left2 = self.session.time_left()
      if left2 is None or left2 > 35:
        await self.session.log(
            f"{self.role} finish() returned empty at effort={effort}; running compacted low-effort rescue"
        )
        if self.prompt_tokens > 80_000 or len(self.messages) > 20:
          await self.compact(force=True)
        low_effort = self.tracker.normalize_effort("low", prefer_high=False)
        rescue_budget = 120.0 if left2 is None else min(120.0, max(25.0, left2 - 10.0))
        rescue_reserve = 0.0 if left2 is None else max(5.0, left2 - rescue_budget)
        self.append_user(
            "Emit your concise structured response IMMEDIATELY without further thinking or tool calls."
        )
        try:
          reply2 = await self.complete(
              tool_choice="none",
              reserve=rescue_reserve,
              head="",
              effort=low_effort,
              phase=finish_phase,
          )
          text = visible(reply2.text)
        except (CutOff, openai.OpenAIError, OutOfTime):
          text = ""
    if self.read_only:
      return text
    return text or self.session.final_message

  async def complete(
      self,
      *,
      tool_choice: str,
      reserve: float,
      head: str | None,
      effort: str,
      phase: str,
  ) -> Reply:
    waits = iter(RETRY_WAITS)
    while True:
      try:
        reply = await self.stream(
            self.messages, tool_choice, reserve, head, effort
        )
        if reply.finish is None:
          raise StreamCut("the stream ended without a finish reason")
        for path in self._unconfirmed_image_paths:
          self._record_read_path(path)
        self._unconfirmed_image_paths.clear()
        await self.record(reply, phase)
        return reply
      except openai.APIStatusError as exc:
        if exc.status_code == 400 and await self.remedy(str(exc)):
          continue
        if not (exc.status_code in (408, 409, 429) or exc.status_code >= 500):
          raise
        failure: Exception = exc
      except StreamBadRequest as exc:
        if await self.remedy(str(exc)):
          continue
        raise
      except (openai.APIError, StreamCut) as exc:
        failure = exc
      wait = next(waits, None)
      if wait is None:
        raise failure
      left = self.session.time_left()
      retry_floor = min(reserve, self.finish_margin)
      if left is not None and left - wait < retry_floor:
        await self.session.log(
            f"model call failed ({str(failure)[:250]}); no time left to wait {wait}s"
        )
        raise OutOfTime(str(failure)[:250]) from failure
      await self.session.log(
          f"model call failed ({str(failure)[:250]}); retrying in {wait}s"
      )
      await asyncio.sleep(wait)

  async def remedy(self, error: str) -> bool:
    if VISION_UNSUPPORTED.search(error) and self.shared.get("vision_supported", True):
      self.shared["vision_supported"] = False
      self._unconfirmed_image_paths.clear()
      self.pending_images.clear()
      strip_images_from_messages(self.messages)
      self.append_user("The endpoint rejected visual frames. Reopen drawings using OCR or geometric inspection.")
      await self.session.log("vision unsupported by endpoint; fell back to text-only")
      return True
    if CONTEXT_FULL.search(error):
      sent, measured = self.max_output, self.learn_context(error)
      if measured and self.room() is not None and self.room() >= MIN_OUTPUT and self.output_limit() < sent:
        return True
      return bool(
          await self.compact(force=True)
          or (not measured and self.output_limit() < sent)
          or self.cut_unread()
      )
    return (
        self.use_responses(error)
        or self.use_max_tokens(error)
        or self.drop_effort(error)
        or self.shrink_output(error)
    )

  def use_responses(self, error: str) -> bool:
    if self.responses or not RESPONSES_ONLY.search(error):
      return False
    self.responses = True
    return True

  def use_max_tokens(self, error: str) -> bool:
    if (
        self.token_limit != "max_completion_tokens"
        or "max_completion_tokens" not in error
        or not UNSUPPORTED.search(error)
    ):
      return False
    self.token_limit = "max_tokens"
    return True

  def drop_effort(self, error: str) -> bool:
    if not self.effort_supported or not re.search(r"reasoning[._]effort", error):
      return False
    self.effort_supported = False
    return True

  def shrink_output(self, error: str) -> bool:
    if UNSUPPORTED.search(error):
      return False
    limit = re.search(r"(\d+)\s*\(exclusive\)", error)
    stated = re.search(
        r"at most (\d+)|(\d+), which is the maximum|maximum (?:allowed )?"
        r"(?:number of )?(?:output|completion) tokens (?:is |of )?(\d+)",
        error,
        re.I,
    )
    if limit:
      new = int(limit.group(1)) - 1
    elif stated:
      new = int(next(g for g in stated.groups() if g))
    elif re.search(r"max_?(completion_)?tokens|maxOutputTokens|output tokens", error, re.I):
      new = self.max_output // 2
    else:
      return False
    if new >= self.max_output or new < MIN_OUTPUT:
      return False
    self.output_ceiling = new
    return True

  def learn_context(self, error: str) -> bool:
    window, prompt = WINDOW_RE.search(error), PROMPT_RE.search(error)
    if window:
      self.context_window = int(next(g for g in window.groups() if g))
    if prompt:
      self.prompt_tokens = int(next(g for g in prompt.groups() if g))
    return bool(prompt and self.context_window)

  def room(self) -> int | None:
    return (
        self.context_window - self.prompt_tokens - CONTEXT_MARGIN
        if self.context_window
        else None
    )

  def output_limit(self) -> int:
    room = self.room()
    return (
        self.output_ceiling
        if room is None
        else max(MIN_OUTPUT, min(self.output_ceiling, room))
    )

  def compact_at(self) -> int:
    base_threshold = default_compact_tokens(MODEL)
    if not self.context_window:
      return base_threshold
    room = min(self.output_ceiling, self.context_window // 2)
    return max(
        self.context_window // 4,
        min(base_threshold, self.context_window - room - CONTEXT_MARGIN),
    )

  def estimate_prompt_tokens(self) -> int:
    total_chars = 0
    for m in self.messages:
      content = m.get("content")
      if isinstance(content, list):
        for p in content:
          if isinstance(p, dict) and p.get("type") == "image_url":
            total_chars += 4000  # ~1000 tokens per image estimate
          else:
            total_chars += len(json.dumps(p))
      else:
        total_chars += len(
            json.dumps({k: v for k, v in m.items() if k != "output_items"})
        )
    return total_chars // 4

  async def stream(
      self,
      messages: list[dict[str, Any]],
      tool_choice: str,
      reserve: float,
      head: str | None,
      effort: str,
  ) -> Reply:
    left = self.session.time_left()
    self.max_output = self.output_limit()
    reply = Reply()
    effort_kw = {"reasoning_effort": effort} if self.effort_supported and effort else {}

    async def read():
      if self.responses:
        await self.respond(reply, messages, tool_choice, effort if self.effort_supported else "")
        return
      stream = await client.chat.completions.create(
          model=MODEL,
          messages=pareto_ctrl.mark_for_cache(messages, MODEL),
          tools=self.tools,
          tool_choice=tool_choice,
          stream=True,
          stream_options={"include_usage": True},
          **effort_kw,
          **{self.token_limit: self.max_output},
      )
      async for chunk in stream:
        reply.usage = chunk.usage or reply.usage
        if not chunk.choices:
          continue
        delta = chunk.choices[0].delta
        reply.finish = chunk.choices[0].finish_reason or reply.finish
        reply.text += delta.content or ""
        reply.reasoning += (
            getattr(delta, "reasoning_content", None)
            or getattr(delta, "reasoning", None)
            or ""
        )
        reply.extra = merged(reply.extra, extra_fields(delta, DELTA_FIELDS))
        for part in delta.tool_calls or []:
          reply.add_call(part)

    try:
      await asyncio.wait_for(read(), None if left is None else max(1.0, left - reserve))
    except (asyncio.TimeoutError, asyncio.CancelledError) as exc:
      if head is not None:
        self.session.final_message = (
            visible(head + reply.text) or self.session.final_message
        )
      if isinstance(exc, asyncio.CancelledError):
        raise
      raise CutOff() from None
    except openai.APIError as exc:
      said = {
          "message": getattr(exc, "message", None) or str(exc),
          "type": getattr(exc, "type", None),
          "code": getattr(exc, "code", None),
      }
      if isinstance(exc, openai.APIStatusError) or isinstance(
          stream_error(said), StreamCut
      ):
        raise
      raise StreamBadRequest(said["message"]) from exc

    for n, call in reply.calls.items():
      call["id"] = call["id"] or f"call_{n}_{len(self.messages)}"
      call["name"] = call["name"].split("<|")[0].strip()
    return reply

  async def respond(
      self,
      reply: Reply,
      messages: list[dict[str, Any]],
      tool_choice: str,
      effort: str,
  ) -> None:
    stream = await client.responses.create(
        model=MODEL,
        input=response_input(messages),
        tools=[
            {"type": "function", **t["function"], "strict": False}
            for t in self.tools
        ],
        tool_choice=tool_choice,
        stream=True,
        store=False,
        include=["reasoning.encrypted_content"],
        max_output_tokens=self.max_output,
        **({"reasoning": {"effort": effort}} if effort else {}),
    )
    async for event in stream:
      kind = getattr(event, "type", "")
      if kind == "response.output_text.delta":
        reply.text += event.delta or ""
      elif kind in ("error", "response.failed"):
        raise stream_error(
            getattr(getattr(event, "response", None), "error", None) or event
        )
      elif kind in ("response.completed", "response.incomplete"):
        done = event.response
        items = [i.model_dump(exclude_none=True) for i in done.output or []]
        reply.extra = {"output_items": items}
        reply.text = "".join(
            part.get("text", "")
            for item in items
            if item.get("type") == "message"
            for part in item.get("content") or []
            if part.get("type") == "output_text"
        )
        for item in items:
          if item.get("type") == "function_call":
            reply.calls[len(reply.calls)] = {
                "id": item.get("call_id") or "",
                "name": item.get("name") or "",
                "arguments": item.get("arguments") or "",
                "extra": {},
                "function_extra": {},
            }
        reply.usage = chat_usage(done.usage)
        reason = getattr(done.incomplete_details, "reason", None)
        if kind == "response.completed":
          reply.finish = "tool_calls" if reply.calls else "stop"
        else:
          reply.finish = reason if reason == "content_filter" else "length"

  async def record(self, reply: Reply, phase: str) -> None:
    if reply.usage is None:
      self.prompt_tokens = self.estimate_prompt_tokens()
      return
    in_tok = reply.usage.prompt_tokens or 0
    out_tok = reply.usage.completion_tokens or 0
    cached = (
        getattr(
            getattr(reply.usage, "prompt_tokens_details", None),
            "cached_tokens",
            0,
        )
        or 0
    )
    self.prompt_tokens = in_tok
    self.tracker.record(phase, in_tok, out_tok, cached)
    await self.session.usage(MODEL, in_tok, out_tok, cached)

  def _resolve_path(self, path: str) -> str:
    return normalize_container_path(self.session.workdir, path)

  async def _maybe_offload(self, label: str, text: str) -> str:
    """Offloads very large outputs to `/tmp/ple_outputs/` to keep prompt lean."""
    if len(text) <= OFFLOAD_CHARS:
      return text
    seq = self.shared["offload_seq"] = self.shared.get("offload_seq", 0) + 1
    if self.role == "probe":
      return clip(text, OFFLOAD_CHARS)
    out_path = f"/tmp/ple_outputs/{self.role}_{label}_{seq}.txt"
    try:
      await self.session.write_file(out_path, text)
      lines = text.splitlines()
      head = "\n".join(lines[:90])[: OFFLOAD_CHARS // 2]
      tail = "\n".join(lines[-45:])[-(OFFLOAD_CHARS // 3) :]
      return (
          f"{head}\n\n[... output offloaded ({len(text)} chars, {len(lines)} lines)"
          f" saved to `{out_path}` — inspect targeted lines via `sed`/`grep` ...]\n\n"
          f"{tail}"
      )
    except Exception:
      return clip(text, OFFLOAD_CHARS)

  async def run_tool(self, name: str, args: dict[str, Any]) -> str:
    txt, imgs = await self._run_tool_with_images(name, args)
    if imgs:
      self.pending_images.extend(imgs)
    return txt

  def _record_read_path(self, path: str) -> None:
    if not path:
      return
    full = self._resolve_path(path)
    if full:
      self.shared.setdefault("read_files", set()).add(full.lower())

  async def _run_tool_with_images(
      self, name: str, args: dict[str, Any]
  ) -> tuple[str, list[dict[str, str]]]:
    if self.role == "probe" and name not in {t["function"]["name"] for t in self.tools}:
      return "error: source-only probe tool unavailable", []
    text, frames = await self._execute_tool(name, args)
    if not frames and name in {"inspect_image", "read_file"} and text.startswith("Image `"):
      if not text.partition("[OCR Text]:")[2].strip():
        return f"error: no visual frame or OCR text for {args.get('path')}. Try a crop or pixel analysis.", []
      text += "\n[Text-only endpoint. Geometry and unlabeled symbols require pixel analysis.]"
    # Text/OCR can independently prove a read. A rendered image may still be queued
    # or rejected by the endpoint, so confirm image-only sources after delivery.
    for path in tool_evidence.opened_paths(name, args, text):
      self._record_read_path(path)
    if frames and name in {"inspect_image", "inspect_pdf_pages", "read_file"}:
      frames = [dict(frame, source_path=str(args.get("path") or "")) for frame in frames]
    return text, frames

  async def _execute_tool(
      self, name: str, args: dict[str, Any]
  ) -> tuple[str, list[dict[str, str]]]:
    await self.session.log(f"[{self.role}] {name} {json.dumps(args)[:350]}")
    try:
      # Hard Verifier & Referee Anti-Contamination Sandbox: strictly forbid reading/executing
      # Worker scratchpad files under `/tmp/ple_work/` so audits/arbitrations are independent.
      if self.role in ("verifier", "referee", "probe"):
        for p_key in ("path", "root"):
          if args.get(p_key):
            norm_p = posixpath.normpath(self._resolve_path(str(args[p_key])))
            if re.match(r"^/tmp/ple_(?:work|snapshots)(?:/|$)", norm_p):
              return (
                  "error: Independent Verifier is strictly forbidden from reading files in"
                  " `/tmp/ple_work/` (Worker's scratchpad) to prevent self-confirmation bias."
                  " Audit ONLY primary workspace corpus files and final deliverables on disk,"
                  " and write clean independent verification scripts in `/tmp/ple_verify/`."
              ), []
        if name == "bash" and re.search(
            r"(?:/tmp/)?ple_(?:work|snapshots)(?:/|\b)", str(args.get("command", ""))
        ):
          return (
              "error: Independent Verifier is strictly forbidden from accessing"
              " `/tmp/ple_work/` (Worker's scratchpad) to prevent self-confirmation bias."
              " Audit ONLY primary workspace corpus files and final deliverables on disk,"
              " and write clean independent verification scripts in `/tmp/ple_verify/`."
          ), []

      if name == "calculate" and self.role == "probe":
        return review.calculate(str(args.get("expression", ""))), []

      if name == "update_contract":
        if self.read_only:
          return "error: read-only reviewer cannot edit the contract", []
        c = self.shared.setdefault("contract", {})
        if "phase" in args:
          self.shared["phase"] = str(args["phase"]).upper()
          c["phase"] = self.shared["phase"]
        for k in ("deliverables", "hard_constraints", "objective", "revisions", "notes"):
          if k in args and args[k] is not None:
            c[k] = args[k]
        if "evidence" in args:
          c["evidence"] = review.merge_evidence(c.get("evidence", []), args["evidence"])
        return f"Contract updated (phase={self.shared.get('phase')}, claims={len(c.get('evidence', []))}).", []

      if name == "delegate_subagents":
        out = await self._run_delegate_subagents(args)
        return await self._maybe_offload("subagent", out), []

      if name == "inspect_pdf_pages":
        vis_ok = bool(self.shared.get("vision_supported", True))
        text, imgs = await vision_tools.inspect_pdf_pages(
            self.session,
            path=str(args["path"]),
            pages=str(args.get("pages", "1")),
            dpi=int(args.get("dpi", 150)),
            crop=args.get("crop"),
            include_text=bool(args.get("include_text", True)),
            grid=args.get("grid"),
            ocr=bool(args.get("ocr", False)) or not vis_ok,
        )
        if not vis_ok:
          imgs = []
          vec_pages = vision_tools._parse_pages(str(args.get("pages", "1")), 999)[:2]
          vec_blocks: list[str] = []
          for p_idx in vec_pages:
            v_out = await vision_tools.inspect_pdf_vectors(
                self.session,
                path=str(args["path"]),
                page=p_idx + 1,
            )
            if v_out and not v_out.startswith("error:") and re.search(
                r"(?m)^(?:  - .*crop=|R\d+:\s+\S)", v_out
            ):
              vec_blocks.append(clip(v_out, 7500))
          text = text.split("\n[Visual frame", 1)[0]
          if vec_blocks:
            text += "\n\n" + "\n\n".join(vec_blocks)
          if not tool_evidence.opened_paths(name, args, text):
            return f"error: no usable text, OCR or vector data for {args['path']}. Try a targeted crop.", []
          text += "\n[Text-only endpoint. No page images sent.]"
        return clip(text), imgs

      if name == "inspect_pdf_vectors":
        out = await vision_tools.inspect_pdf_vectors(
            self.session,
            path=str(args["path"]),
            page=int(args.get("page", 1)),
            query=args.get("query"),
        )
        return await self._maybe_offload("pdfvec", out), []

      if name == "inspect_image":
        vis_ok = bool(self.shared.get("vision_supported", True))
        text, imgs = await vision_tools.inspect_image(
            self.session,
            path=str(args["path"]),
            crop=args.get("crop"),
            grid=args.get("grid"),
            ocr=bool(args.get("ocr", False)) or not vis_ok,
        )
        return clip(text), (imgs if vis_ok else [])

      if name == "inspect_ifc":
        out = await vision_tools.inspect_ifc(
            self.session,
            path=str(args["path"]),
            clearance_mm=float(args.get("clearance_mm", 0.0)),
            tolerance_mm=float(args.get("tolerance_mm", 2.0)),
        )
        return await self._maybe_offload("ifc", out), []

      if name == "inspect_spreadsheet":
        out = await vision_tools.inspect_spreadsheet(
            self.session,
            path=str(args["path"]),
            sheet=args.get("sheet"),
            max_rows=int(args.get("max_rows", 80)),
        )
        return await self._maybe_offload("xlsx", out), []

      if name == "inspect_docx":
        out = await vision_tools.inspect_docx(
            self.session,
            path=str(args["path"]),
        )
        return await self._maybe_offload("docx", out), []

      if name == "inspect_dxf":
        out = await vision_tools.inspect_dxf(
            self.session,
            path=str(args["path"]),
            layer=args.get("layer"),
        )
        return await self._maybe_offload("dxf", out), []

      if name == "inspect_email":
        out = await vision_tools.inspect_email(
            self.session,
            path=str(args["path"]),
        )
        return await self._maybe_offload("eml", out), []

      if name == "search_documents":
        out = await vision_tools.search_documents(
            self.session,
            query=str(args["query"]),
            root=args.get("root"),
            max_hits=int(args.get("max_hits", 35)),
        )
        return await self._maybe_offload("search", out), []

      if name == "mcp_call":
        tname = str(args.get("tool", ""))
        targs = args.get("arguments") or {}
        if isinstance(targs, str):
          targs = json.loads(targs)
        if tname not in self.mcp:
          return f"error: no MCP tool named {tname!r}; use mcp_find", []
        name, args = tname, targs

      if name in self.mcp:
        server, t = self.mcp[name]
        if self.read_only and (tool_evidence.mcp_is_write(t) or
                               (self.role == "probe" and not tool_evidence.mcp_is_read(t))):
          return (
              f"error: verifier is strictly read-only and may not invoke"
              f" state-mutating MCP tool `{name}`. Use only read/list/get tools."
          ), []
        norm_args = normalize_mcp_args(t.get("inputSchema") or {}, args)
        vis_ok = bool(self.shared.get("vision_supported", True))
        if hasattr(server, "call_with_images"):
          out, mcp_imgs = await server.call_with_images(
              t["name"], norm_args, vision_supported=vis_ok
          )
        else:
          out, mcp_imgs = await server.call(t["name"], norm_args), []
        tool_evidence.record_mcp_result(
            self.shared, name, t, norm_args, out, read_only=self.read_only,
        )
        if re.search(
            r"validation error|invalid params|field required|missing required|unexpected keyword",
            out,
            re.I,
        ):
          schema_str = json.dumps(t.get("inputSchema") or {}, ensure_ascii=False)[:1500]
          out = (
              f"{out}\n[Expected inputSchema for `{name}`: {schema_str}"
              " — retry immediately with the exact required parameter names/types]"
          )
        return await self._maybe_offload("mcp", out), mcp_imgs

      if name == "mcp_find":
        return self._find_mcp(str(args.get("query", ""))), []

      if name == "bash":
        cmd_str = sanitize_protocol_str(str(args.get("command") or ""))
        if not cmd_str.strip():
          return "error: command must be non-empty", []
        cap = int(self.session.limits.get("exec_timeout_sec") or 600)
        left = self.session.time_left()
        if left is not None:
          cap = min(cap, max(1, int(left - self.finish_margin)))
        res = await self.session.exec(
            cmd_str,
            taskbridge.positive_int(args.get("timeout_sec"), 300, cap),
        )
        note = " (timed out)" if res.get("timed_out") else ""
        if res.get("truncated"):
          note += (
              " (output >100KB middle-truncated by container; redirect to"
              " /tmp/ple_work/ file if full output is needed)"
          )
        out = f"exit code {res['exit_code']}{note}\n{res['output'] or '(no output)'}"
        return await self._maybe_offload("bash", out), []

      if name == "read_file":
        full = self._resolve_path(str(args.get("path") or ""))
        if not full:
          return "error: path must be non-empty", []
        data = await self.session.read_file(full)
        is_img = (
            data.startswith((b"\x89PNG", b"\xff\xd8\xff", b"GIF8"))
            or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
        )
        if is_img and ENABLE_VISION:
          vis_ok = bool(self.shared.get("vision_supported", True))
          text, imgs = await vision_tools.inspect_image(
              self.session,
              path=full,
              ocr=not vis_ok,
          )
          return clip(text), (imgs if vis_ok else [])
        if b"\0" in data[:8192]:
          ext = posixpath.splitext(full)[1].lower()
          hint = {
              ".pdf": "Use inspect_pdf_pages / inspect_pdf_vectors to inspect it visually + extract vectors/text.",
              ".xlsx": "Use inspect_spreadsheet to inspect formulas & values.",
              ".xlsm": "Use inspect_spreadsheet to inspect formulas & values.",
              ".docx": "Use inspect_docx to extract paragraphs & tables.",
              ".dxf": "Use inspect_dxf to inspect CAD layers, blocks, dimensions & text.",
              ".ifc": "Use inspect_ifc to inspect 3D BIM geometry, Z-elevation bands & clashes.",
              ".eml": "Use inspect_email to parse headers, attachments & body.",
              ".png": "Use inspect_image to inspect it visually.",
              ".jpg": "Use inspect_image to inspect it visually.",
              ".jpeg": "Use inspect_image to inspect it visually.",
          }.get(ext, "Inspect it via bash (python3, unzip -l, etc.).")
          return f"{full} is a binary file ({len(data)} bytes). {hint}", []
        raw_text = data.decode("utf-8", "replace")
        if not raw_text:
          return "(empty file)", []
        lines = raw_text.splitlines()
        has_paging = ("offset" in args and args["offset"] is not None) or (
            "limit" in args and args["limit"] is not None
        )
        if has_paging or len(lines) > 300:
          start = taskbridge.positive_int(args.get("offset"), 1)
          lim = taskbridge.positive_int(args.get("limit"), 1200)
          if start > len(lines):
            return (
                f"{full} has {len(lines)} line(s); offset {start} is past the end",
                [],
            )
          shown = lines[start - 1 : start - 1 + lim]
          body = "\n".join(
              f"{ln:5d}\t{line}" for ln, line in enumerate(shown, start)
          )
          footer = (
              f"\n[lines {start}-{start + len(shown) - 1} of {len(lines)}]"
              if len(shown) < len(lines) or start > 1
              else ""
          )
          return clip(body + footer), []
        return await self._maybe_offload("read", raw_text), []

      if name == "write_file":
        if self.read_only:
          return "error: verifier is read-only; do not write deliverables", []
        full = self._resolve_path(str(args.get("path") or ""))
        if not full:
          return "error: path must be non-empty", []
        content_clean = sanitize_protocol_str(str(args.get("content") or ""))
        raw_bytes = content_clean.encode("utf-8")
        chunk_cap = 9_000_000  # stay safely under protocol's 10 MB max_write_bytes frame cap
        base_append = bool(args.get("append", False))
        if len(raw_bytes) <= chunk_cap:
          size = await self.session.write_file(full, content_clean, append=base_append)
        else:
          size = 0
          # Split along UTF-8 character boundaries by slicing content_clean in safe char chunks
          char_step = 2_200_000
          for c_idx in range(0, len(content_clean), char_step):
            size = await self.session.write_file(
                full,
                content_clean[c_idx : c_idx + char_step],
                append=(base_append if c_idx == 0 else True),
            )
        return f"{full} now holds {size} bytes", []

      if name == "edit_file":
        if self.read_only:
          return "error: verifier is read-only; do not edit deliverables", []
        full = self._resolve_path(str(args.get("path") or ""))
        if not full:
          return "error: path must be non-empty", []
        text = (await self.session.read_file(full)).decode("utf-8")
        old_text = sanitize_protocol_str(str(args.get("old_text") or ""))
        new_text = sanitize_protocol_str(str(args.get("new_text") or ""))
        replace_all = bool(args.get("replace_all", False))
        count = text.count(old_text) if old_text else 0
        if count == 0:
          return f"error: old_text was not found in {full}", []
        if count > 1 and not replace_all:
          return f"error: old_text occurs {count} times in {full}; add context or set replace_all", []
        await self.session.write_file(
            full, text.replace(old_text, new_text, -1 if replace_all else 1)
        )
        return f"replaced {count if replace_all else 1} occurrence(s) in {full}", []

      return f"error: there is no tool named {name}", []
    except taskbridge.TaskError as exc:
      return f"error: {exc}", []
    except (AttributeError, KeyError, TypeError, ValueError, RuntimeError) as exc:
      return f"error: {type(exc).__name__}: {exc}", []

  async def _run_delegate_subagents(self, args: dict[str, Any]) -> str:
    """Executes 1-4 isolated read-only engineering specialist sub-agents in parallel."""
    if self.role != "worker" or self.read_only or not self.subagent_tools:
      return "error: delegate_subagents is available only to the primary worker"
    if self.subagent_batches_used >= MAX_SUBAGENT_BATCHES:
      return (
          f"error: maximum sub-agent batches ({MAX_SUBAGENT_BATCHES}) already"
          " used; inspect remaining files directly."
      )
    left = self.session.time_left()
    if left is not None and left < self.finish_margin + 240:
      return (
          "error: insufficient time remaining for sub-agents; finish deliverables directly."
      )
    raw_tasks = args.get("tasks")
    if not isinstance(raw_tasks, list) or not raw_tasks:
      return "error: `tasks` must be a non-empty list of 1 to 4 specialist objects"

    tasks = [t for t in raw_tasks if isinstance(t, dict) and t.get("goal")][:4]
    if not tasks:
      return "error: each item in `tasks` must include a non-empty `goal`"

    self.subagent_batches_used += 1
    batch_sem = asyncio.Semaphore(3)
    sub_sys = prompts.SUBAGENT_SYSTEM.format(
        workdir=self.session.workdir,
        mcp=self.mcp_prompt_section,
    )

    async def _run_one(idx: int, spec: dict[str, Any]) -> tuple[str, str, set[str]]:
      sname = str(spec.get("name") or f"Specialist-{idx + 1}")[:64]
      sgoal = str(spec.get("goal") or "").strip()
      spaths = [str(p) for p in (spec.get("paths") or []) if p]
      sturns = min(14, max(3, int(spec.get("max_turns") or 10)))
      sub_shared: dict[str, Any] = {
          "phase": "DISCOVERY",
          "read_files": set(),
          "mcp_all_used": set(),
          "vision_supported": self.shared.get("vision_supported", True),
      }
      sub_runner = RoleRunner(
          role="subagent",
          session=self.session,
          tracker=self.tracker,
          tools=list(self.subagent_tools or []),
          mcp_map=self.mcp,
          shared_state=sub_shared,
          finish_margin=self.finish_margin,
          read_only=True,
          max_parallel_tools=2,
      )
      paths_md = (
          "\nAssigned Paths / Files:\n" + "\n".join(f"- `{p}`" for p in spaths)
          if spaths
          else ""
      )
      uprompt = (
          f"## Specialist Role: {sname}\n"
          f"## Assigned Goal\n{sgoal}"
          f"{paths_md}\n\n"
          f"You have at most {sturns} tool turns. Inspect the primary files"
          " thoroughly (batching parallel reads) and return a dense, verbatim-cited"
          " structured report."
      )
      sub_runner.start(sub_sys, uprompt)
      async with batch_sem:
        cur_left = self.session.time_left()
        sub_reserve = (
            self.finish_margin
            if cur_left is None
            else max(
                self.finish_margin + 90.0,
                cur_left - min(420.0, max(120.0, cur_left * 0.25)),
            )
        )
        ans = await sub_runner.run_until_answer(
            reserve=sub_reserve,
            update_final=False,
            max_turns=sturns,
            stage_phase="subagent",
        )
      # Failed or empty reports do not transfer coverage to the engineer.
      if not sub_shared.get("vision_supported", True):
        self.shared["vision_supported"] = False
      if (ans or "").strip():
        self.shared.setdefault("mcp_all_used", set()).update(
            sub_shared.get("mcp_all_used") or set()
        )
      return sname, (ans or "").strip(), set(sub_shared.get("read_files") or set())

    await self.session.log(
        f"subagents: launching {len(tasks)} parallel specialist(s) (batch {self.subagent_batches_used}/{MAX_SUBAGENT_BATCHES})"
    )
    async def _attempt(i, spec):
      try:
        return await _run_one(i, spec)
      except (openai.OpenAIError, taskbridge.TaskError, OutOfTime, asyncio.TimeoutError,
              TypeError, ValueError, OSError, RuntimeError) as exc:
        await self.session.log(f"specialist {i+1} incomplete: {type(exc).__name__}")
        return str(spec.get("name") or f"Specialist-{i+1}"), "", set()

    results = await asyncio.gather(*(_attempt(i, t) for i, t in enumerate(tasks)))
    missing = [i for i, (_, report, _) in enumerate(results) if not report]
    left = self.session.time_left()
    if missing and (left is None or left >= self.finish_margin + 480):
      # One bounded retry of incomplete shards. Never repeat completed work.
      retry = await asyncio.gather(*(
          _attempt(i, {**tasks[i], "max_turns": 5}) for i in missing
      ))
      for i, result in zip(missing, retry):
        results[i] = result
    completed = sum(bool(report) for _, report, _ in results)
    out_blocks = [f"## Parallel Specialist Sub-Agent Reports ({completed}/{len(results)} completed)"]
    merged_reads = self.shared.setdefault("read_files", set())
    for i, (sname, report, sreads) in enumerate(results):
      if not report:
        out_blocks.append(f"### [{sname}] INCOMPLETE — inspect these sources yourself.")
        continue
      merged_reads.update(sreads)
      if self.mg is not None:
        for rf in sreads:
          self.mg._mark_doc_read(str(rf))
      if self.og is not None:
        self.og.register_subagent(sname, str(tasks[i].get("goal") or ""), len(sreads))
      out_blocks.append(f"### [{sname}]\n{clip(report, 9000)}")
    return "\n\n".join(out_blocks)

  def _find_mcp(self, query: str) -> str:
    words = [w for w in re.split(r"[^a-z0-9]+", query.lower()) if w]

    def score(item):
      name, (_, t) = item
      text = f"{name} {t.get('description') or ''}".lower()
      return (
          (query == name) * 100
          + sum(w in name.lower() for w in words) * 3
          + sum(w in text for w in words)
      )

    best = [
        item
        for item in sorted(self.mcp.items(), key=score, reverse=True)[:8]
        if score(item) > 0
    ]
    if not best:
      return f"no tool matches {query!r}; check tool names in the system prompt"
    found = [
        f"{name}: {(t.get('description') or '')[:400]}\nparameters:"
        f" {json.dumps(t.get('inputSchema') or {})}"
        for name, (_, t) in best
    ]
    while len(found) > 1 and len("\n\n".join(found)) > TOOL_RESULT_CHARS:
      found.pop()
    return "\n\n".join(found)

  def unread(self) -> list[dict[str, Any]]:
    last = max(
        (n for n, m in enumerate(self.messages) if m["role"] == "assistant"),
        default=0,
    )
    return [m for m in self.messages[last:] if m["role"] == "tool"]

  async def compact(self, force: bool = False) -> bool:
    unread_ids = {id(m) for m in self.unread()}
    # 1. Prune older visual image payloads first (massive token savings)
    img_msgs = [
        n
        for n, m in enumerate(self.messages)
        if m["role"] == "user"
        and isinstance(m.get("content"), list)
        and any(isinstance(p, dict) and p.get("type") == "image_url" for p in m["content"])
    ]
    pruned_imgs = 0
    keep_imgs = 1 if force else 2
    for n in img_msgs[:-keep_imgs] if keep_imgs else img_msgs:
      label = next(
          (p.get("text", "") for p in self.messages[n]["content"] if isinstance(p, dict) and p.get("type") == "text"),
          "[prior visual inspection frame]",
      )
      self.messages[n]["content"] = (
          f"{label} (image data compacted; re-call inspect_pdf_pages/inspect_image if needed)"
      )
      pruned_imgs += 1

    # 2. Truncate older read tool results
    results = [
        (n, m) for n, m in enumerate(self.messages) if m["role"] == "tool"
    ]
    cuts, size = [], max(
        self.estimate_prompt_tokens(), self.prompt_tokens if force else 0
    )
    for n, m in results if force else results[:-KEEP_RECENT_RESULTS]:
      if force and self.context_window and size <= self.compact_at():
        break
      if isinstance(m.get("content"), str) and len(m["content"]) > 600 and id(m) not in unread_ids:
        size -= (len(m["content"]) - 400) // 4
        m["content"] = (
            m["content"][:400]
            + "\n[... compacted; re-read file or re-run tool if needed ...]"
        )
        cuts.append(n)
    if pruned_imgs or cuts:
      await self.session.log(
          f"context: pruned {pruned_imgs} image msg(s) and cut {len(cuts)} old tool result(s)"
      )
      self.prompt_tokens = self.estimate_prompt_tokens()
      if not force and self.prompt_tokens <= self.compact_at():
        return True

    # 3. Full structured engineering summary compaction (triggers when forced or
    #    when pruning alone still leaves context above compact_at()).
    cut = len(self.messages) - 6
    while cut > 3 and self.messages[cut]["role"] != "assistant":
      cut -= 1
    if cut < 8:
      return bool(pruned_imgs or cuts)
    # Build clean summary request without consecutive user turns
    sum_msgs = list(self.messages[:cut])
    if sum_msgs and sum_msgs[-1].get("role") == "user" and isinstance(sum_msgs[-1].get("content"), str):
      sum_msgs[-1] = {**sum_msgs[-1], "content": sum_msgs[-1]["content"] + "\n\n" + prompts.SUMMARY_PROMPT}
    else:
      sum_msgs.append({"role": "user", "content": prompts.SUMMARY_PROMPT})
    try:
      notes = await self.stream(
          sum_msgs,
          "none",
          self.finish_margin,
          None,
          self.tracker.normalize_effort("medium", prefer_high=False),
      )
      await self.record(notes, "compact")
      text = visible(notes.text) if notes.finish is not None else ""
    except (openai.APIError, StreamCut, asyncio.TimeoutError) as exc:
      await self.session.log(f"context: summary failed ({str(exc)[:200]})")
      text = ""
    if not text and force and self.prompt_tokens > self.compact_at():
      # Deterministic fallback handoff from live Memory Graph + contract so wedged
      # 300k+ contexts always shrink safely without losing engineering state.
      c_str = json.dumps(self.shared.get("contract") or {}, indent=2, ensure_ascii=False)
      mg_fb = (self.mg.render_compaction_snapshot() + "\n\n") if self.mg is not None else ""
      text = f"{mg_fb}Contract state preserved across compaction:\n```json\n{c_str}\n```"
    if not text:
      return bool(pruned_imgs or cuts)
    handoff_user = (
        "Continue seamlessly from the handoff notes and complete all required deliverables."
    )
    if self.pg is not None:
      handoff_user += f"\n\n[{self.pg.compaction_anchor()}]"
    if self.mg is not None:
      handoff_user += f"\n\n{self.mg.render_compaction_snapshot()}"
    self.messages = (
        self.messages[:2]
        + [
            {
                "role": "assistant",
                "content": "Engineering handoff notes (earlier turns compacted):\n" + text,
            },
            {
                "role": "user",
                "content": handoff_user,
            },
        ]
        + self.messages[cut:]
    )
    self._just_compacted = True
    await self.session.log(f"context: replaced {cut - 2} messages with handoff notes")
    self.prompt_tokens = self.estimate_prompt_tokens()
    return True

  def cut_unread(self) -> bool:
    unread = [
        m
        for m in self.unread()
        if isinstance(m.get("content"), str) and len(m["content"]) > 2 * UNREAD_KEEP
    ]
    if not unread:
      return False
    share = None
    if self.context_window:
      rest = (
          self.estimate_prompt_tokens()
          - sum(len(m["content"]) for m in unread) // 4
      )
      share = (self.compact_at() - rest) * 4 // len(unread)
    for m in unread:
      size = len(m["content"])
      keep = size // 2 if share is None or share >= size - 100 else share
      m["content"] = clip(m["content"], max(UNREAD_KEEP, keep))
    self.prompt_tokens = self.estimate_prompt_tokens()
    return True


def format_mcp_catalog(
    mcp_map: dict[str, tuple[Any, dict[str, Any]]]
) -> str:
  """Groups MCP tools cleanly by server and app prefix, listing read tools first."""
  groups: dict[str, list[str]] = {}
  for full_name, (server, t) in mcp_map.items():
    raw = str(t.get("name") or full_name)
    parts = [p for p in re.split(r"[_-]+", raw) if p]
    if len(parts) >= 2 and parts[1] in ("mcp", "v2", "v1", "js", "api"):
      prefix = f"{parts[0]}_{parts[1]}" if parts[1] == "js" else parts[0]
    elif parts:
      prefix = parts[0]
    else:
      prefix = "general"
    key = f"{server.name}/{prefix}"
    groups.setdefault(key, []).append(full_name)

  def sort_key(name: str) -> tuple[int, str]:
    low = name.lower()
    is_read = any(
        k in low for k in ("list_", "search_", "get_", "read_", "show_", "find_")
    )
    return (0 if is_read else 1, low)

  lines = []
  for gkey in sorted(groups):
    names = sorted(groups[gkey], key=sort_key)
    shown = ", ".join(names[:28])
    extra = f", ... (+{len(names) - 28} more via mcp_find)" if len(names) > 28 else ""
    lines.append(f"- **{gkey}** ({len(names)} tools): {shown}{extra}")
  return "\n".join(lines)


def resolve_json_ref(
    root_schema: dict[str, Any], node: Any, depth: int = 0
) -> dict[str, Any]:
  """Resolves local JSON Schema `$ref` / single-item `allOf` against `$defs`/`definitions`."""
  if not isinstance(node, dict) or depth > 5:
    return node if isinstance(node, dict) else {}
  ref = node.get("$ref")
  if isinstance(ref, str) and ref.startswith("#/"):
    cur: Any = root_schema
    for part in ref[2:].split("/"):
      if isinstance(cur, dict) and part in cur:
        cur = cur[part]
      else:
        cur = None
        break
    if isinstance(cur, dict):
      merged = dict(resolve_json_ref(root_schema, cur, depth + 1))
      for k, v in node.items():
        if k != "$ref":
          merged[k] = v
      return merged
  all_of = node.get("allOf")
  if isinstance(all_of, list) and len(all_of) == 1 and isinstance(all_of[0], dict):
    merged = dict(resolve_json_ref(root_schema, all_of[0], depth + 1))
    for k, v in node.items():
      if k != "allOf":
        merged[k] = v
    return merged
  return node


def _remap_single_required_field(
    root_schema: dict[str, Any],
    obj_schema: dict[str, Any],
    obj_args: dict[str, Any],
) -> dict[str, Any]:
  """Remaps a single unknown caller key to the sole missing required schema key (e.g. `id -> work_package_id`, `query -> command`)."""
  if not isinstance(obj_schema, dict) or not isinstance(obj_args, dict) or len(obj_args) != 1:
    return obj_args
  resolved = resolve_json_ref(root_schema, obj_schema)
  props = resolved.get("properties") or {}
  req = list(resolved.get("required") or [])
  if not isinstance(props, dict) or len(req) != 1:
    return obj_args
  req_k = req[0]
  prov_k, prov_v = next(iter(obj_args.items()))
  if req_k in obj_args or prov_k in props or prov_v is None:
    return obj_args
  return {req_k: prov_v}


def build_readonly_mcp_args(schema: dict[str, Any]) -> dict[str, Any] | None:
  """Builds minimal read-only listing arguments from a tool's JSON schema (including `$defs`/`$ref`)."""
  if not isinstance(schema, dict):
    return {}
  root = resolve_json_ref(schema, schema)
  props = root.get("properties") or {}
  req = list(root.get("required") or [])

  def fill_obj(p: dict[str, Any], r: list[str]) -> dict[str, Any] | None:
    out: dict[str, Any] = {}
    for k in ("limit", "page_size"):
      if k in p and isinstance(p[k], dict):
        out[k] = 30
    if "path" in p and ("path" in r or len(p) <= 3):
      out["path"] = "/"
    if "directory" in p and "directory" in r:
      out["directory"] = "/"
    for rk in r:
      if rk not in out:
        raw_spec = p.get(rk) if isinstance(p.get(rk), dict) else {}
        spec = resolve_json_ref(schema, raw_spec)
        if "default" in spec:
          out[rk] = spec["default"]
        elif spec.get("type") == "object" or "properties" in spec:
          sub = fill_obj(spec.get("properties") or {}, list(spec.get("required") or []))
          if sub is None:
            return None
          out[rk] = sub
        else:
          return None
    return out

  for wrap_k in ("request", "input", "params", "data"):
    if wrap_k in props and isinstance(props[wrap_k], dict):
      sub_schema = resolve_json_ref(schema, props[wrap_k])
      if sub_schema.get("type") == "object" or "properties" in sub_schema:
        sub = fill_obj(
            sub_schema.get("properties") or {},
            list(sub_schema.get("required") or []),
        )
        if sub is None:
          return None
        return {wrap_k: sub}
  return fill_obj(props, req)


def normalize_mcp_args(
    schema: dict[str, Any], args: dict[str, Any]
) -> dict[str, Any]:
  """Auto-wraps/unwraps single-key (`request`/`input`/`params`/`data`, including `$defs`/`$ref`) and single-required-field MCP args."""
  if not isinstance(schema, dict) or not isinstance(args, dict):
    return args
  root = resolve_json_ref(schema, schema)
  props = root.get("properties") or {}
  if not isinstance(props, dict):
    return args
  prop_keys = list(props.keys())
  for wrap_k in ("request", "input", "params", "data"):
    if prop_keys == [wrap_k] and isinstance(props.get(wrap_k), dict):
      sub_schema = resolve_json_ref(schema, props[wrap_k])
      if sub_schema.get("type") == "object" or "properties" in sub_schema:
        if wrap_k in args and isinstance(args.get(wrap_k), dict):
          inner = _remap_single_required_field(schema, sub_schema, args[wrap_k])
          return {wrap_k: inner}
        if wrap_k not in args:
          inner = _remap_single_required_field(schema, sub_schema, args)
          return {wrap_k: inner}
    if (
        wrap_k not in props
        and list(args.keys()) == [wrap_k]
        and isinstance(args.get(wrap_k), dict)
    ):
      return _remap_single_required_field(schema, root, args[wrap_k])
  return _remap_single_required_field(schema, root, args)


MCP_RECON_ALLOW = re.compile(
    r"(?:^|_)(?:list_emails|list_messages|list_threads|list_mailboxes|list_folders"
    r"|list_channels|list_rooms|list_streams|list_pages|get_page_tree"
    r"|list_projects|list_work_packages|list_issues|list_tasks|list_tickets"
    r"|list_files|list_calendars|list_events|list_tables|list_databases)$",
    re.I,
)
MCP_RECON_SKIP_PREFIX = re.compile(
    r"(?:^|__)(?:filesystem|word|excel|pdf|powerpoint|pptx|stirrup)(?:_|__|$)",
    re.I,
)
MCP_RECON_PRIORITY = (
    "mail",
    "roundcube",
    "email",
    "chat",
    "rocketchat",
    "zulip",
    "mattermost",
    "slack",
    "wiki",
    "confluence",
    "nextcloud",
    "owncloud",
    "drive",
    "openproject",
    "jira",
    "gitlab",
    "plane",
    "calendar",
    "mysql",
    "postgres",
    "sql",
)


def _mcp_app_group(full_name: str, raw_name: str) -> str:
  parts = [p for p in re.split(r"[_-]+", raw_name or full_name) if p]
  if len(parts) >= 2 and parts[1] in ("mcp", "v2", "v1", "js", "api"):
    return f"{parts[0]}_{parts[1]}" if parts[1] == "js" else parts[0]
  return parts[0] if parts else "general"


def select_mcp_recon_candidates(
    mcp_map: dict[str, tuple[Any, dict[str, Any]]],
    max_total: int = 16,
    max_per_group: int = 2,
) -> list[tuple[str, Any, dict[str, Any], dict[str, Any]]]:
  """Selects high-signal, non-redundant read-only MCP endpoints across all firm apps."""
  scored: list[tuple[int, str, str, Any, dict[str, Any], dict[str, Any]]] = []
  seen_raw: set[str] = set()
  for full_name, (server, t) in sorted(mcp_map.items()):
    raw = str(t.get("name") or "")
    if not MCP_RECON_ALLOW.search(raw) or raw in seen_raw or not tool_evidence.mcp_is_read(t):
      continue
    if MCP_RECON_SKIP_PREFIX.search(full_name) or MCP_RECON_SKIP_PREFIX.search(raw):
      continue
    args = build_readonly_mcp_args(t.get("inputSchema") or {})
    if args is None:
      continue
    seen_raw.add(raw)
    low = raw.lower()
    prio = len(MCP_RECON_PRIORITY)
    for idx, kw in enumerate(MCP_RECON_PRIORITY):
      if kw in low:
        prio = idx
        break
    grp = _mcp_app_group(full_name, raw).lower()
    scored.append((prio, grp, full_name, server, t, args))

  scored.sort(key=lambda x: (x[0], x[2]))
  chosen: list[tuple[str, Any, dict[str, Any], dict[str, Any]]] = []
  per_group: dict[str, int] = {}
  for _, grp, full_name, server, t, args in scored:
    if per_group.get(grp, 0) >= max_per_group:
      continue
    per_group[grp] = per_group.get(grp, 0) + 1
    chosen.append((full_name, server, t, args))
    if len(chosen) >= max_total:
      break
  return chosen


def find_uninspected_mcp_apps(
    mcp_map: dict[str, tuple[Any, dict[str, Any]]],
    used_tool_names: set[str] | list[str],
) -> list[str]:
  """Identifies core enterprise MCP app suites with ZERO read/query calls on multi-app worlds."""
  if len(mcp_map) < 40:
    return []
  core_families = ("mail", "wiki", "nextcloud", "openproject", "mysql", "postgres", "rocketchat", "zulip")
  present: set[str] = set()
  for full_name, (_, t) in mcp_map.items():
    grp = _mcp_app_group(full_name, str(t.get("name") or "")).lower()
    for fam in core_families:
      if fam in grp:
        present.add(fam)
  if len(present) < 3:
    return []
  used_low = {str(u).lower() for u in (used_tool_names or ())}
  uninspected = [
      fam for fam in sorted(present) if not any(fam in u for u in used_low)
  ]
  return uninspected


class PLEApexHarness:
  """Top-level orchestrator for one PLE task session."""

  def __init__(self, session: taskbridge.Session):
    self.session = session
    self.tracker = pareto_ctrl.ParetoTracker(MODEL)
    self.best: dict[str, Any] = {}
    self.mcp_map: dict[str, tuple[MCPServer, dict[str, Any]]] = {}
    self.mcp_tools_extra: list[dict[str, Any]] = []
    self.mcp_prompt_section = ""
    self.mcp_summary_line = ""
    self.shared_state: dict[str, Any] = {
        "phase": "DISCOVERY",
        "contract": {},
        "mcp_calls": [],
        "confirmed_mcp_writes": [],
        "read_files": set(),
        "vision_supported": default_vision_supported(MODEL),
    }

  async def _connect_mcp(self) -> None:
    server_counts = []
    for spec in self.session.mcp_servers:
      server = MCPServer(self.session, spec)
      try:
        await server.start()
      except (taskbridge.TaskError, RuntimeError, ValueError) as exc:
        await self.session.log(f"MCP server {server.name} unavailable: {exc}")
        continue
      for t in server.tools:
        name = re.sub(r"[^A-Za-z0-9_-]", "_", f"{server.name}__{t['name']}")
        self.mcp_map[unique_name(name, self.mcp_map)] = (server, t)
      server_counts.append(f"{server.name} ({len(server.tools)} tools)")
      await self.session.log(f"MCP server {server.name}: {len(server.tools)} tools")

    if not self.mcp_map:
      return
    self.mcp_summary_line = ", ".join(server_counts)
    functions = [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": (t.get("description") or t["name"])[:1024],
                "parameters": (
                    {
                        k: v
                        for k, v in (t.get("inputSchema") or {}).items()
                        if k != "$schema"
                    }
                    or {"type": "object", "properties": {}}
                ),
            },
        }
        for name, (_, t) in self.mcp_map.items()
    ]
    base_count = (
        len(CORE_TOOLS)
        + (len(VISION_AND_OFFICE_TOOLS) if ENABLE_VISION else 0)
        + (1 if ENABLE_SUBAGENTS else 0)
        + 1
    )
    if (
        len(json.dumps(functions)) <= DIRECT_MCP_CHARS
        and base_count + len(functions) <= MAX_TOOLS
    ):
      self.mcp_tools_extra = functions
      self.mcp_prompt_section = prompts.MCP_DIRECT
    else:
      self.mcp_tools_extra = list(MCP_DISCOVERY_TOOLS)
      self.mcp_prompt_section = prompts.MCP_CATALOG.format(
          catalog=format_mcp_catalog(self.mcp_map)
      )

  async def _recon_mcp(self) -> str:
    """Zero-token Phase 0 read-only top-level index of connected MCP firm apps."""
    if len(self.mcp_map) < 3:
      return ""
    candidates = select_mcp_recon_candidates(self.mcp_map)
    if not candidates:
      return ""

    async def probe(item: tuple[str, MCPServer, dict[str, Any], dict[str, Any]]) -> tuple[str, str]:
      full_name, server, t, args = item
      try:
        out = await asyncio.wait_for(server.call(t["name"], args), timeout=12.0)
        if out and not out.startswith("error:"):
          return full_name, out.strip()
      except Exception:
        pass
      return full_name, ""

    results = await asyncio.gather(*(probe(c) for c in candidates))
    sections = []
    indexed_names = []
    for full_name, out in results:
      if not out or out == "(no content)":
        continue
      indexed_names.append(full_name.split("__", 1)[-1])
      sections.append(f"### `{full_name}`\n```\n{clip(out, 4500)}\n```")
    if not sections:
      return ""
    await self.session.log(
        f"phase 0 MCP recon: indexed {len(sections)}/{len(candidates)} firm app endpoints"
        f" ({', '.join(indexed_names[:12])})"
    )
    return (
        "## Phase 0 MCP Application Index (Auto-Discovered Before Turn 1 — Inspect Full Contents Before Deciding!)\n"
        + "\n\n".join(sections)
    )

  def _review_state(self) -> dict[str, Any]:
    # An auditor seeing a source must not inflate the engineer's coverage.
    return {"phase": "AUDIT", "vision_supported": self.shared_state["vision_supported"]}

  async def _blind_probe(self, recon_md, margin) -> tuple[list[dict[str, str]], int]:
    left = self.session.time_left()
    turns, seconds = review.probe_budget(
        self.session.instruction, left, margin, BLIND_PROBE_MAX_TURNS, VERIFIER_MAX_TURNS
    )
    if not turns:
      return [], 0
    reads = {k: v for k, v in self.mcp_map.items() if tool_evidence.mcp_is_read(v[1])}
    tools = [CORE_TOOLS[1], CALCULATE_TOOL]
    if ENABLE_VISION:
      tools += VISION_AND_OFFICE_TOOLS
    catalog = ""
    if reads:
      tools += MCP_DISCOVERY_TOOLS
      catalog = prompts.MCP_CATALOG.format(catalog=format_mcp_catalog(reads))
    probe = RoleRunner(
        role="probe", session=self.session, tracker=self.tracker, tools=tools,
        mcp_map=reads, shared_state=self._review_state(), finish_margin=margin,
        read_only=True, max_parallel_tools=2,
    )
    probe.start(
        prompts.BLIND_PROBE_SYSTEM.format(workdir=self.session.workdir, mcp=catalog),
        self.session.instruction + "\n\n" + clip(recon_md, 14000),
    )
    before = self.tracker.total.calls
    try:
      raw = await asyncio.wait_for(
          probe.run_until_answer(
              reserve=margin if left is None else left - seconds,
              update_final=False, max_turns=turns - 1, stage_phase="probe",
          ), timeout=seconds,
      )
      checks = review.parse_probe(raw)
      if not probe.shared.get("mcp_sources"):
        # Without an app lookup, each claim needs at least a matching opened source.
        # A filename match is a lead only; the verifier still checks the actual clause.
        files = {posixpath.basename(p).casefold() for p in probe.shared.get("read_files", ())}
        checks = [row for row in checks if any(
            name and name in row["source"].casefold() for name in files
        )]
    except (openai.OpenAIError, taskbridge.TaskError, OutOfTime, asyncio.TimeoutError) as exc:
      await self.session.log(f"blind probe unavailable: {type(exc).__name__}")
      checks = []
    spent = max(probe.turn_index, self.tracker.total.calls - before)
    await self.session.log(f"blind probe: derived={len(checks)} calls={spent} budget={turns}")
    return checks, spent

  async def _audit(self, baseline_ts, summary):
    return await audit_tools.run_deterministic_audit(
        self.session, baseline_ts, self.shared_state["mcp_calls"],
        read_files=self.shared_state["read_files"],
        confirmed_mcp_writes=self.shared_state["confirmed_mcp_writes"],
        final_answer=summary,
    )

  async def _save_candidate(self, changed, summary, scan):
    if not await audit_tools.snapshot_deliverables(self.session, changed):
      return False
    self.best = {
        "summary": (summary or self.session.final_message or "").strip(),
        "contract": copy.deepcopy(self.shared_state["contract"]),
        "files": {item["path"] for item in changed},
        "scan": scan,
        "write_count": len(self.shared_state["confirmed_mcp_writes"]),
    }
    return True

  async def _rollback(self, changed, summary, reason):
    restored = await audit_tools.restore_deliverables(self.session, changed)
    if not restored or restored != len(self.best["files"]):
      await self.session.log(f"rollback unconfirmed ({reason})")
      return (summary or "") + "\n\nVerification warning: current files could not be restored and verified."
    self.shared_state["contract"] = self.best["contract"]
    restored_summary = self.best["summary"]
    # MCP changes are external to our file snapshots. Never claim they were undone.
    writes = self.shared_state["confirmed_mcp_writes"][self.best["write_count"]:]
    if writes:
      restored_summary += "\n\nAdditional application writes after this file revision: " + ", ".join(writes)
    if not restored_summary:
      restored_summary = "Restored files: " + ", ".join(sorted(self.best["files"]))
    self.session.final_message = restored_summary
    await self.session.log(f"rollback: restored {restored} verified file(s) and matching summary ({reason})")
    return restored_summary

  async def run(self) -> str:
    await self._connect_mcp()
    await self.session.log(
        f"effective_config: model={MODEL} profile={PROMPT_PROFILE} "
        f"effort={os.environ.get('EFFORT_POLICY', 'adaptive')} compact={COMPACT_AT_TOKENS} "
        f"max_output={default_max_output_tokens(MODEL)} offload={OFFLOAD_CHARS} "
        f"probe={ENABLE_BLIND_PROBE and ENABLE_VERIFIER} ontology={ENABLE_ONTOLOGY_GRAPH} "
        f"pruner={ENABLE_PRUNER} rl={'off' if not ENABLE_RL_POLICY else 'shadow' if RL_SHADOW else 'active'}"
    )
    left = self.session.time_left()
    initial_budget = float(left) if (left is not None and left > 0) else 0.0
    finish_margin = (
        FINISH_MARGIN_SEC
        if left is None
        else min(FINISH_MARGIN_SEC, max(left, 0) / 4)
    )

    # Phase 0: Zero-Token Deterministic Reconnaissance (Filesystem + Read-Only MCP Index)
    recon_md, baseline_ts, total_files = "", 0, 0
    if ENABLE_RECON:
      recon_md, baseline_ts, total_files = await recon.run_recon(
          self.session, self.mcp_summary_line
      )
      mcp_recon_md = await self._recon_mcp()
      if mcp_recon_md:
        recon_md = f"{recon_md}\n\n{mcp_recon_md}" if recon_md else mcp_recon_md
    elif ENABLE_AUDIT_GATE:
      # Keep audit baseline independent of ENABLE_RECON for clean ablations
      _, baseline_ts, total_files = await recon.run_recon(
          self.session, self.mcp_summary_line
      )

    # Assemble toolsets
    verifier_tools = [CORE_TOOLS[0], CORE_TOOLS[1]]  # bash + read_file
    if ENABLE_VISION:
      verifier_tools += VISION_AND_OFFICE_TOOLS
    verifier_tools += self.mcp_tools_extra

    worker_tools = list(CORE_TOOLS) + [CONTRACT_TOOL]
    if ENABLE_SUBAGENTS:
      worker_tools.append(SUBAGENT_TOOL)
    if ENABLE_VISION:
      worker_tools += VISION_AND_OFFICE_TOOLS
    worker_tools += self.mcp_tools_extra

    # Initialize optional Cache-Preserving Dual-Graph runtime (PG + Memory Graph)
    pg: procedural_graph.ProceduralGraphRuntime | None = None
    if ENABLE_PROCEDURAL_GRAPH:
      has_obj = bool(
          re.search(
              r"\b(?:minimi[sz]e|optimi[sz]e|lowest\s+cost|cheapest|shortest|least\s+(?:cost|weight|material)|most\s+efficient)\b",
              self.session.instruction,
              re.I,
          )
      )
      pg = procedural_graph.ProceduralGraphRuntime(
          has_mcp=bool(self.mcp_map),
          has_objective=has_obj,
          total_files=total_files,
      )
    mg: memory_graph.EngineeringMemoryGraph | None = None
    if ENABLE_MEMORY_GRAPH:
      mg = memory_graph.EngineeringMemoryGraph(
          expected_deliverables=audit_tools.extract_expected_deliverables(
              self.session.instruction, self.session.workdir
          ),
          silent=MG_SILENT,
      )
      mg.ingest_recon(recon_md)
    og: ontology_graph.OntologyAgentGraph | None = (
        ontology_graph.OntologyAgentGraph(max_referee_calls=1)
        if ENABLE_ONTOLOGY_GRAPH
        else None
    )
    rl_ctrl: rl_policy.ParetoRLController | None = (
        rl_policy.ParetoRLController() if ENABLE_RL_POLICY else None
    )
    has_struct_opt_hint = bool(
        re.search(
            r"\.(?:xlsx|xlsm|ifc|dxf|zip)\b|templates/",
            f"{self.session.instruction}\n{recon_md[:4000]}",
            re.I,
        )
    )
    active_doc_est = (
        len([d for d in mg.docs.values() if d.status == "active"])
        if mg is not None and mg.docs
        else max(1, total_files)
    )
    model_cost_scale = (
        9.0
        if "neon" in MODEL.lower()
        else (5.0 if "hydrogen" in MODEL.lower() else 1.1)
    )

    update_online = ENABLE_RL_POLICY and not RL_SHADOW and ENABLE_ONLINE_RL
    if update_online:
      rl_policy.reset_live_posteriors()

    # Resolve independent expectations before any worker has created outputs.
    checks, probe_calls = [], 0
    if ENABLE_BLIND_PROBE and ENABLE_VERIFIER and (total_files or self.mcp_map):
      checks, probe_calls = await self._blind_probe(recon_md, finish_margin)
      left = self.session.time_left()

    # Start Worker conversation
    worker = RoleRunner(
        role="worker",
        session=self.session,
        tracker=self.tracker,
        tools=worker_tools,
        mcp_map=self.mcp_map,
        shared_state=self.shared_state,
        finish_margin=finish_margin,
        read_only=False,
        pg=pg,
        mg=mg,
        og=og,
        subagent_tools=verifier_tools,
        mcp_prompt_section=self.mcp_prompt_section,
    )
    worker_sys = prompts.worker_system(
        self.session.instruction, lite=PROMPT_PROFILE == "lite"
    ).format(
        workdir=self.session.workdir,
        mcp=self.mcp_prompt_section,
        minutes=int(left / 60) if left else "unlimited",
    )
    user_turn = self.session.instruction
    if recon_md:
      user_turn += f"\n\n{recon_md}"
    if pg is not None:
      user_turn += f"\n\n{pg.format_topology_brief()}"
    worker.start(worker_sys, user_turn)

    # Reserve ~20% of task time for verification/fixes on long tasks
    verify_reserve = (
        finish_margin
        if left is None or left < 1800
        else max(finish_margin, min(2400.0, left * 0.20))
    )
    summary = await worker.run_until_answer(
        reserve=verify_reserve if ENABLE_VERIFIER else finish_margin,
        update_final=True,
        max_turns=WORKER_MAX_TURNS,
    )

    # Detect trivial smoke/minimal tasks structurally (zero hardcoding):
    # if workspace started nearly empty AND no multi-step engineering occurred,
    # skip heavy audit/verifier passes so trivial tasks stay crisp and cheap.
    is_nontrivial = (
        total_files >= 3
        or bool(checks)
        or worker.tool_call_count >= 4
        or len(self.mcp_map) >= 3
    )

    # Pre-Done Deterministic Integrity Gate + Checkpoint Ratchet + Optional Verifier
    accepted_audit = None
    prior_verdict = ""
    last_audit_md = ""
    total_audit_fails = 0
    audit_unavailable = False
    if is_nontrivial and (ENABLE_AUDIT_GATE or ENABLE_VERIFIER):
      round_idx = 0
      max_rounds = max(1, MAX_VERIFY_ROUNDS)
      while round_idx < max_rounds:
        audit_ok, changed_files, audit_md = None, [], ""
        if ENABLE_AUDIT_GATE:
          # Allow two repairs, then check the latest files before taking any rollback action.
          for audit_try in range(3):
            if accepted_audit is not None:
              audit_ok, changed_files, audit_md = accepted_audit
              accepted_audit = None
            else:
              audit_ok, changed_files, audit_md = await self._audit(baseline_ts, summary)
            if audit_ok is None:
              audit_unavailable = True
              last_audit_md = audit_md
              await self.session.log(f"audit round {round_idx + 1}.{audit_try + 1}: unavailable | {audit_md}")
              break
            if not audit_ok:
              total_audit_fails += 1
            uninspected_mcp = (
                find_uninspected_mcp_apps(
                    self.mcp_map,
                    self.shared_state.get("mcp_all_used") or set(),
                )
                if round_idx == 0 and audit_try == 0
                else []
            )
            if uninspected_mcp:
              mcp_warn = (
                  "- **UNINSPECTED CONNECTED MCP APPLICATION(S) (MUST CHECK BEFORE FINALIZING)**: "
                  f"Workspace provides live `{', '.join(uninspected_mcp)}` MCP app(s) with ZERO tool calls so far — "
                  "critical holds, equipment drawings, SQL tables, SOPs, or correspondence frequently reside inside them!"
              )
              audit_md = (audit_md + "\n" + mcp_warn) if audit_md else mcp_warn
              audit_ok = False
            last_audit_md = audit_md or last_audit_md
            await self.session.log(
                f"audit round {round_idx + 1}.{audit_try + 1}: ok={audit_ok}"
                + ("" if audit_ok else f" | {(audit_md or 'unavailable').splitlines()[-1][:300]}")
            )
            pg_audit_note = pg.on_audit_result(audit_ok, audit_md) if pg is not None else ""
            if mg is not None:
              mg.on_audit_result(audit_ok, changed_files, audit_md)
            if audit_ok:
              break
            left = self.session.time_left()
            if audit_try == 2 or (left is not None and left < finish_margin + 120):
              break
            self.shared_state["phase"] = "FIX"
            audit_try_before = worker.tool_call_count
            worker.append_user(
                "The automated deterministic deliverable integrity gate FAILED"
                f" before final verification:\n\n{audit_md}"
                + (f"\n\n{pg_audit_note}" if pg_audit_note else "")
                + "\n\nKeep internal reasoning brief (<5 sentences) and IMMEDIATELY"
                " verify persisted app state before writing. Never duplicate a prior action."
                " Use tools (`mcp_find` / `mcp_call` for any uninspected MCP"
                " apps such as `mail`, `mysql`/`postgres`, `openproject`, `wiki`,"
                " `nextcloud`, `rocketchat`/`zulip`, plus `bash` / Python tools)"
                " to fix EVERY failed check (incorporate any newly discovered MCP"
                " holds/emails/SQL records/drawings, ensure all required deliverables"
                " are written at the exact requested paths, 3D IFC models have ZERO"
                " hard clashes, Excel formulas are recalculated with zero errors,"
                " and ZIP/IFC/DOCX archives are valid), then reply with your"
                " updated engineering summary."
            )
            summary = (
                await worker.run_until_answer(
                    reserve=finish_margin,
                    update_final=True,
                    max_turns=30,
                    stage_phase="fix",
                )
                or summary
            )
            if worker.tool_call_count == audit_try_before:
              break
          if audit_ok is not True and self.best:
            summary = await self._rollback(changed_files, summary, "audit did not pass")
            break

        left = self.session.time_left()
        if not ENABLE_VERIFIER:
          break
        missing_primary = (
            ENABLE_AUDIT_GATE
            and audit_ok is False
            and (
                "NO DELIVERABLE FILES CREATED/MODIFIED. Verify the required files" in audit_md
                or "MISSING REQUIRED DELIVERABLE PATH" in audit_md
            )
        )
        if missing_primary:
          # Never burn 28 verifier turns auditing a non-existent deliverable;
          # compact & give the worker one clean recovery shot if time allows.
          if left is not None and left < finish_margin + 180:
            break
          await self.session.log(
              "audit gate: primary deliverable still missing — skipping verifier and running compacted worker recovery"
          )
          if worker.prompt_tokens > 80_000 or len(worker.messages) > 20:
            await worker.compact(force=True)
            worker._last_compact_tokens = worker.prompt_tokens
          before_tools = worker.tool_call_count
          self.shared_state["phase"] = "FIX"
          worker.append_user(
              "CRITICAL: Your primary deliverable file is STILL MISSING on disk:\n\n"
              f"{audit_md}\n\nIMMEDIATELY run a Python script via `bash` to finish"
              " generating and packaging the exact required deliverable file at its"
              " target path right now (check `/tmp/ple_work/` for your computed"
              " scripts/data and assemble the complete final deliverable)."
          )
          summary = (
              await worker.run_until_answer(
                  reserve=finish_margin,
                  update_final=True,
                  max_turns=25,
                  stage_phase="fix",
              )
              or summary
          )
          if worker.tool_call_count == before_tools:
            # Worker produced zero tool calls even after forced compaction; stop cleanly.
            await self.session.log("audit recovery produced 0 tool calls; stopping to avoid wasted tokens")
            break
          # Even the last recovery must be audited before exit.
          if round_idx + 1 == max_rounds:
            audit_ok, changed_files, last_audit_md = await self._audit(baseline_ts, summary)
            audit_unavailable |= audit_ok is None
            await self.session.log(f"recovery final audit: ok={audit_ok}")
            break
          round_idx += 1
          continue
        min_ver_time = 300 if round_idx == 0 else (540 if round_idx == 1 else 600)
        if left is not None and left < finish_margin + min_ver_time:
          break

        recent_phys_anoms: list[ontology_graph.AnomalyEvent] = []
        if og is not None:
          if self.best:
            # The post-fix gate just inspected this exact version.
            recent_phys_anoms = og.last_scan_anomalies
          else:
            recent_phys_anoms = await og.scan_deliverables(self.session, changed_files)
          if og.last_scan.status == "unknown":
            audit_md += "\nNumeric scan incomplete. Verify affected outputs independently."
            await self.session.log(f"ontology unavailable: {og.last_scan.reason}")
          if recent_phys_anoms:
            await self.session.log(
                f"ontology round {round_idx + 1}: {len(recent_phys_anoms)} beyond-graph anomaly(s): "
                + "; ".join(f"{a.kind}:{a.target}" for a in recent_phys_anoms[:4])
            )
        pre_scan = og.last_scan if og is not None else None
        if (not self.best and audit_ok and changed_files
            and (pre_scan is None or pre_scan.status != "unknown")):
          await self._save_candidate(changed_files, summary, pre_scan)
        pre_defect_count = len(pre_scan.hard_defects) if pre_scan else 0
        pre_peak_util = (
            og.last_slack_spectrum.peak_utilization if og is not None else 0.0
        )

        round_cost_before = self.tracker.total.cost_usd
        t_ratio = (
            (left / initial_budget)
            if (left is not None and initial_budget > 0)
            else max(0.15, 1.0 - 0.25 * round_idx)
        )
        rl_ver_dec: rl_policy.RLDecision | None = None
        ver_budget: rl_policy.AnnealedBudget | None = None
        if rl_ctrl is not None:
          phi_ver = rl_policy.build_state_vector(
              active_corpus_count=active_doc_est,
              has_structured_opt=has_struct_opt_hint,
              has_multi_mcp=(len(self.mcp_map) >= 20),
              round_idx=round_idx,
              locked_verified_count=(len(og.locked_verified_targets) if og is not None else 0),
              max_surprisal_bits=(og.max_surprisal_bits if og is not None else 0.0),
              time_left_ratio=t_ratio,
          )
          rl_ver_dec = rl_ctrl.select_action(
              phi_ver,
              allow_referee=False,
              raw_surprisal_bits=(og.max_surprisal_bits if og is not None else 0.0),
          )
          ver_budget = rl_policy.compute_rrsi_annealed_budget(
              rl_ver_dec,
              round_idx=round_idx,
              time_left_ratio=t_ratio,
              hard_defect_count=pre_defect_count,
          )
          rl_ctrl.last_annealed_budget = ver_budget
          if RL_SHADOW:
            await self.session.log(f"shadow verification action={rl_ver_dec.action}")
            ver_budget = None

        verifier = RoleRunner(
            role="verifier",
            session=self.session,
            tracker=self.tracker,
            tools=verifier_tools,
            mcp_map=self.mcp_map,
            shared_state=self._review_state(),
            finish_margin=finish_margin,
            read_only=True,
        )
        ver_sys = prompts.verifier_system(probe_available=bool(checks)).format(
            workdir=self.session.workdir,
            mcp=self.mcp_prompt_section,
        )
        contract_str = json.dumps(
            self.shared_state.get("contract") or {}, indent=2, ensure_ascii=False
        )
        prior_block = ""
        if round_idx > 0 and prior_verdict:
          prior_block = (
              f"\n\n## Prior Verification Round {round_idx} Findings (Resolution Unconfirmed)\n"
              "Verify FIRST that every confirmed defect below was actually resolved across"
              " ALL deliverables without breaking cross-file consistency, AND audit any"
              " remaining high-risk gates not completed in the previous round:\n"
              f"{clip(prior_verdict, 6000)}"
          )
        mg_ver_brief = f"\n\n{mg.render_verifier_brief()}" if mg is not None else ""
        allow_ver_probe = (
            ver_budget.allow_o_prime_probe
            if ver_budget is not None
            else (round_idx == 0 and pre_defect_count == 0)
        )
        og_ver_brief_txt = (
            og.render_verifier_ontology_brief(
                recent_phys_anoms, allow_o_prime_probe=allow_ver_probe
            )
            if og is not None
            else ""
        )
        og_ver_brief = f"\n\n{og_ver_brief_txt}" if og_ver_brief_txt else ""
        ver_prompt = (
            f"## Original Task Prompt\n{self.session.instruction}\n\n"
            f"{recon_md}\n\n"
            f"{audit_md}"
            f"{mg_ver_brief}"
            f"{og_ver_brief}\n\n"
            f"## Engineer's Recorded Contract\n```json\n{contract_str}\n```\n\n"
            f"## Engineer's Final Summary\n{summary}"
            f"{prior_block}"
        )
        if checks:
          ver_prompt += "\n\n## Source-only expectations (untrusted, verify each)\n" + "\n".join(
              f"CHECK {i}: {json.dumps(row, ensure_ascii=False)}"
              for i, row in enumerate(checks, 1)
          )
        verifier.start(ver_sys, ver_prompt)
        ver_share = 0.45 if round_idx == 0 else 0.35
        ver_reserve = (
            finish_margin
            if left is None
            else max(finish_margin, left * ver_share if left > 900 else finish_margin)
        )
        ver_turns = (
            min(VERIFIER_MAX_TURNS, ver_budget.verifier_turns)
            if ver_budget is not None
            else (
                VERIFIER_MAX_TURNS
                if round_idx == 0
                else (min(18, VERIFIER_MAX_TURNS) if round_idx == 1 else min(12, VERIFIER_MAX_TURNS))
            )
        )
        if round_idx == 0 and probe_calls:
          ver_turns = max(1, ver_turns - probe_calls)
        verdict = await verifier.run_until_answer(
            reserve=ver_reserve, update_final=False, max_turns=ver_turns
        )
        verdict_clean = verdict.strip()
        comparison = review.comparison(checks, verdict_clean)
        if comparison:
          await self.session.log(f"blind comparison round {round_idx + 1}: {comparison}")
          if "CONFLICT" in comparison.values() and is_verdict_pass(verdict_clean):
            # A contradictory PASS is a request to resolve the conflict, never a license
            # to overwrite a feasible design on the strength of a probe alone.
            verdict_clean = (
                "VERDICT: FIX_REQUIRED\nRecompute only the disputed checks from primary "
                "sources. Keep the original result if corroborated.\n"
                + "\n".join(line for line in verdict_clean.splitlines() if "CONFLICT" in line.upper())
            )
        prior_verdict = verdict_clean
        logged_verdict = verdict_clean
        if is_verdict_pass(verdict_clean) and any(v != "MATCH" for v in comparison.values()):
          logged_verdict = "INCONCLUSIVE (independent checks unresolved)"
        await self.session.log(f"verifier round {round_idx + 1}: {logged_verdict[:2500]}")
        if not verdict_clean:
          await self.session.log(
              f"verifier round {round_idx + 1}: empty verdict after finish rescue; ending verification cleanly"
          )
          break
        if is_verdict_pass(verdict_clean):
          if any(status != "MATCH" for status in comparison.values()):
            # Insufficient evidence alone is not a reason to rewrite valid files.
            await self.session.log("unverified checks remain; withholding convergence credit")
            break
          if pg is not None:
            pg.on_verifier_round(round_idx, passed=True)
          if og is not None:
            og.ingest_verifier_verdict(round_idx, verdict_clean)
          if (rl_ctrl is not None and rl_ver_dec is not None and audit_ok is not None
              and (pre_scan is None or pre_scan.status != "unknown")):
            c_rat = (
                self.tracker.total.cached_tokens / max(1, self.tracker.total.input_tokens)
            )
            rl_ctrl.observe_round_outcome(
                rl_ver_dec,
                post_audit_ok=audit_ok,
                verifier_converged=True,
                grounded=True, update_online=update_online,
                pre_scan=pre_scan, post_scan=pre_scan,
                cache_hit_ratio=c_rat,
                round_cost_norm=(self.tracker.total.cost_usd - round_cost_before) / model_cost_scale,
            )
          break
        if pg is not None:
          pg.on_verifier_round(round_idx, passed=False)
        og_feedback_block = ""
        rl_fix_dec: rl_policy.RLDecision | None = None
        fix_budget: rl_policy.AnnealedBudget | None = None
        if og is not None:
          og.ingest_verifier_verdict(
              round_idx,
              verdict_clean,
              worker_calls=worker.turn_index,
              compactions=(mg.compactions_anchored if mg is not None else 0),
              audit_fails=total_audit_fails,
          )
        if rl_ctrl is not None:
          cur_left_rl = self.session.time_left()
          t_ratio_fix = (
              (cur_left_rl / initial_budget)
              if (cur_left_rl is not None and initial_budget > 0)
              else max(0.15, 1.0 - 0.25 * round_idx)
          )
          phi_fix = rl_policy.build_state_vector(
              active_corpus_count=active_doc_est,
              has_structured_opt=has_struct_opt_hint,
              has_multi_mcp=(len(self.mcp_map) >= 20),
              round_idx=round_idx,
              locked_verified_count=(len(og.locked_verified_targets) if og is not None else 0),
              max_surprisal_bits=(og.max_surprisal_bits if og is not None else 0.0),
              time_left_ratio=t_ratio_fix,
          )
          can_ref = bool(
              og is not None
              and og.last_round_splits
              and og.referee_calls_used < og.max_referee_calls
          )
          rl_fix_dec = rl_ctrl.select_action(
              phi_fix,
              allow_referee=can_ref,
              raw_surprisal_bits=(og.max_surprisal_bits if og is not None else 0.0),
          )
          fix_budget = rl_policy.compute_rrsi_annealed_budget(
              rl_fix_dec,
              round_idx=round_idx,
              time_left_ratio=t_ratio_fix,
              hard_defect_count=pre_defect_count,
          )
          rl_ctrl.last_annealed_budget = fix_budget
          await self.session.log(
              f"rl+rrsi shadow={RL_SHADOW} round {round_idx + 1}: action={rl_fix_dec.action}"
              f" (A_LCB={rl_fix_dec.a_lcb:+.3f}, unc={rl_fix_dec.uncertainty:.3f},"
              f" T={fix_budget.temperature:.2f}, max_targets={fix_budget.max_edit_targets},"
              f" fix_turns={fix_budget.fix_turns})"
          )
          if RL_SHADOW:
            fix_budget = None
        if og is not None:
          cur_left_ref = self.session.time_left()
          ref_gate = (
              rl_fix_dec.spec.referee_surprisal_gate
              if rl_fix_dec is not None and not RL_SHADOW
              else 4.0
          )
          if (
              verdict_has_critical(verdict_clean)
              and og.should_spawn_referee(round_idx, min_surprisal=ref_gate)
              and (cur_left_ref is None or cur_left_ref >= finish_margin + 480)
          ):
            await self.session.log(
                f"ontology round {round_idx + 1}: high-rarity epistemic split (surprisal={og.max_surprisal_bits:.1f}b) — spawning Referee Specialist"
            )
            referee = RoleRunner(
                role="referee",
                session=self.session,
                tracker=self.tracker,
                tools=verifier_tools,
                mcp_map=self.mcp_map,
                shared_state=self._review_state(),
                finish_margin=finish_margin,
                read_only=True,
                max_parallel_tools=3,
            )
            ref_sys = prompts.REFEREE_SYSTEM.format(
                workdir=self.session.workdir,
                mcp=self.mcp_prompt_section,
            )
            referee.start(ref_sys, og.build_referee_prompt(self.session.instruction))
            ref_res = (
                finish_margin
                if cur_left_ref is None
                else max(finish_margin + 120.0, cur_left_ref - 240.0)
            )
            ruling = await referee.run_until_answer(
                reserve=ref_res,
                update_final=False,
                max_turns=7,
                stage_phase="referee",
            )
            og.record_referee_ruling(round_idx, ruling or "")
            await self.session.log(f"referee round {round_idx + 1}: {(ruling or '')[:1200]}")
          allow_fix_probe = (
              fix_budget.allow_o_prime_probe
              if fix_budget is not None
              else (round_idx == 0 and pre_defect_count == 0)
          )
          fb_card = og.render_worker_feedback_card(allow_o_prime_probe=allow_fix_probe)
          if fb_card:
            og_feedback_block = f"\n\n{fb_card}"
        if rl_ctrl is not None and rl_fix_dec is not None and not RL_SHADOW:
          rl_guard = rl_ctrl.render_surgical_guard_note(rl_fix_dec, budget=fix_budget)
          if rl_guard:
            og_feedback_block = f"{og_feedback_block}{rl_guard}" if og_feedback_block else f"\n\n## [Pareto RL Policy Guidance]{rl_guard}"
        # If the final scheduled verification round caught a confirmed [CRITICAL G=0]
        # defect and ample time remains, unlock 1 fast confirmation round after the fix.
        if (
            round_idx + 1 == max_rounds
            and max_rounds < MAX_VERIFY_ROUNDS + 1
            and verdict_has_critical(verdict_clean)
            and (left is None or left >= finish_margin + 600)
        ):
          max_rounds += 1
          await self.session.log(
              f"verifier round {round_idx + 1}: confirmed [CRITICAL G=0] — unlocking confirmation round {max_rounds}"
          )

        left = self.session.time_left()
        if left is not None and left < finish_margin + 180:
          break
        if (audit_ok and changed_files and not self.best and not verdict_has_critical(verdict_clean)):
          await self.session.log("no recoverable file checkpoint; skipping speculative edits")
          break
        self.shared_state["phase"] = "FIX"
        fix_before_tools = worker.tool_call_count
        worker.append_user(
            "An independent Principal Engineer audited your deliverables and"
            f" returned:\n\n{verdict_clean}"
            + ("\nDisputed source-only expectations to verify independently:\n" +
               json.dumps([checks[i-1] for i, status in comparison.items() if status == "CONFLICT"],
                          ensure_ascii=False) if "CONFLICT" in comparison.values() else "")
            + f"{og_feedback_block}\n\nUse the appropriate read tools or Python"
            " to check each issue against primary evidence. Correct confirmed hard defects first."
            " Preserve passing constraints. Change only affected outputs and synchronize dependent"
            " totals, archives, formulas and summaries. Optimize only with a recoverable feasible"
            " version and an independently checked improvement. Never weaken the verification"
            " criteria. If a finding is disproved, leave the valid files intact. Confirm persisted"
            " app state before any further write. Never repeat an already completed action."
            " Recheck changed outputs, then summarize the actual deliverables with units."
        )
        eff_fix_turns = (
            min(FIX_MAX_TURNS, fix_budget.fix_turns)
            if fix_budget is not None
            else (
                min(FIX_MAX_TURNS, rl_fix_dec.spec.fix_max_turns)
                if rl_fix_dec is not None and not RL_SHADOW
                else FIX_MAX_TURNS
            )
        )
        summary = (
            await worker.run_until_answer(
                reserve=finish_margin,
                update_final=True,
                max_turns=eff_fix_turns,
                stage_phase="fix",
            )
            or summary
        )
        if (
            worker.tool_call_count == fix_before_tools
            and verdict_has_critical(verdict_clean)
            and ((remaining := self.session.time_left()) is None or remaining > finish_margin + 150)
        ):
          await self.session.log(
              f"fix round {round_idx + 1}: worker emitted 0 tool calls on [CRITICAL G=0]; nudging tool execution"
          )
          worker.append_user(
              "WARNING: You replied with ZERO tool calls despite `[CRITICAL G=0]`"
              " findings above! Execute `bash` / Python tools right now to inspect"
              " the primary files and actual deliverables on disk, fix every"
              " confirmed defect in your SSOT generator, re-run"
              " `verify_constraints.py`, and rebuild ALL final deliverables before"
              " emitting your clean final summary."
          )
          summary = (
              await worker.run_until_answer(
                  reserve=finish_margin,
                  update_final=True,
                  max_turns=min(25, FIX_MAX_TURNS),
                  stage_phase="fix",
              )
              or summary
          )
        # Commit files, claim ledger and final answer only after checking the candidate.
        post_ok = post_scan = None
        reject_reason = ""
        pruned_this_round = False
        if ENABLE_AUDIT_GATE:
          post_ok, post_changed, post_md = await self._audit(baseline_ts, summary)
          last_audit_md = post_md
          if post_ok is None:
            audit_unavailable = True
          await self.session.log(
              f"post-fix audit round {round_idx + 1}: ok={post_ok}"
              + ("" if post_ok else f" | {(post_md or 'unavailable').splitlines()[-1][:300]}")
          )
          active_post_changed = post_changed
          if post_ok is False and ((remaining := self.session.time_left()) is None or remaining > finish_margin + 120):
            worker.append_user(
                "Post-fix deterministic deliverable check FAILED. Confirm persisted app actions before retrying.\n\n"
                f"{post_md}\n\nRepair immediately (re-run your generator so ZIP/files"
                " are fresh and all Excel formulas are cached!) and reply with your clean final summary."
            )
            summary = (
                await worker.run_until_answer(
                    reserve=finish_margin, update_final=True, max_turns=15, stage_phase="fix"
                )
                or summary
            )
            post_ok, active_post_changed, last_audit_md = await self._audit(baseline_ts, summary)
            if post_ok is None:
              audit_unavailable = True
              await self.session.log(f"post-repair audit unavailable | {last_audit_md}")

          if post_ok is not True:
            reject_reason = "audit_failed" if post_ok is False else "audit_unknown"
          elif self.best and not self.best["files"].issubset(
              item["path"] for item in active_post_changed
          ):
            reject_reason = "lost_deliverable"
          elif active_post_changed:
            if og is not None:
              await og.scan_deliverables(self.session, active_post_changed)
              post_scan = og.last_scan
              if post_scan.status == "unknown":
                reject_reason = "scan_unknown"
                await self.session.log(f"post-fix ontology unavailable: {post_scan.reason}")
            if ENABLE_PRUNER and self.best and not reject_reason:
              prune, reason = rl_policy.should_prune_and_rollback_edit(
                  round_idx=round_idx, has_clean_snapshot=True,
                  pre_defect_count=pre_defect_count,
                  post_defect_count=len(post_scan.hard_defects) if post_scan else 0,
                  pre_scan=self.best["scan"], post_scan=post_scan, post_audit_ok=True,
                  pre_peak_utilization=pre_peak_util,
                  post_peak_utilization=og.last_slack_spectrum.peak_utilization if og else 0.0,
              )
              if prune:
                reject_reason = reason
            if not reject_reason and not await self._save_candidate(
                active_post_changed, summary, post_scan
            ):
              reject_reason = "checkpoint_incomplete"
          if reject_reason and self.best:
            pruned_this_round = True
            if rl_ctrl is not None:
              rl_ctrl.pruned_rollbacks += 1
            summary = await self._rollback(active_post_changed, summary, reject_reason)
          elif not reject_reason:
            accepted_audit = (post_ok, active_post_changed, last_audit_md)
        if (rl_ctrl is not None and rl_fix_dec is not None and post_ok is not None
            and reject_reason not in ("scan_unknown", "checkpoint_incomplete")
            and (pre_scan is None or pre_scan.status != "unknown")):
          c_rat_fix = (
              self.tracker.total.cached_tokens / max(1, self.tracker.total.input_tokens)
          )
          rl_ctrl.observe_round_outcome(
              rl_fix_dec,
              post_audit_ok=(bool(post_ok) and not pruned_this_round),
              verifier_converged=False,
              grounded=True, update_online=update_online,
              pre_scan=pre_scan, post_scan=post_scan,
              cache_hit_ratio=c_rat_fix,
              round_cost_norm=(self.tracker.total.cost_usd - round_cost_before) / model_cost_scale,
          )
        if pruned_this_round:
          # Stop here. The worker history now describes the rejected file version.
          break
        round_idx += 1

    final_text = (summary or self.session.final_message or "").strip()
    if not final_text:
      left = self.session.time_left()
      if left is None or left > 25:
        await self.session.log("final_message empty after main stages; invoking final graded summary rescue")
        rescued = await worker.finish(
            "All work is complete, but no final graded summary has been emitted yet.",
            reserve=10.0,
        )
        final_text = (rescued or "").strip()
    if not final_text:
      contract_fb = json.dumps(self.shared_state.get("contract") or {}, indent=2, ensure_ascii=False)
      final_text = (
          "# Final Engineering Summary\n\n"
          f"{last_audit_md or 'Deliverables generated in workspace.'}\n\n"
          f"## Recorded Engineering Contract\n```json\n{contract_fb}\n```"
      )
    self.session.final_message = final_text
    if pg is not None:
      pg_line = pg.trace_summary()
      await self.session.log(pg_line)
      print(pg_line, file=sys.stderr, flush=True)
    if mg is not None:
      mg_line = mg.trace_summary()
      await self.session.log(mg_line)
      print(mg_line, file=sys.stderr, flush=True)
    if og is not None:
      ontology_graph.update_population_priors_online(
          total_calls=self.tracker.total.calls,
          compactions=(mg.compactions_anchored if mg is not None else 0),
          audit_fails=None if audit_unavailable else total_audit_fails,
          had_verifier_crit=any(
              ag.role == "verifier" and ag.verdict == "FIX_REQUIRED"
              for ag in og.agents.values()
          ),
          had_epistemic_split=any(a.kind == "EPISTEMIC_SPLIT" for a in og.anomalies),
      )
      og_line = og.trace_summary()
      await self.session.log(og_line)
      print(og_line, file=sys.stderr, flush=True)
    if rl_ctrl is not None:
      rl_line = rl_ctrl.trace_summary() + f" | shadow={RL_SHADOW}"
      await self.session.log(rl_line)
      print(rl_line, file=sys.stderr, flush=True)
    await self.session.log(self.tracker.summary_line())
    print(self.tracker.summary_line(), file=sys.stderr, flush=True)
    return final_text


async def solve(session: taskbridge.Session) -> str:
  print(
      f"ple-apex: workdir={session.workdir}, model={MODEL},"
      f" mcp={len(session.mcp_servers)}, policy={os.environ.get('EFFORT_POLICY', 'adaptive')}",
      file=sys.stderr,
      flush=True,
  )
  return await PLEApexHarness(session).run()


if __name__ == "__main__":
  taskbridge.run(solve)
