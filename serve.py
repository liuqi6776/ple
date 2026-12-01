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
import json
import os
import posixpath
import re
import sys
import types
from typing import Any

import audit_tools
import openai
import pareto_ctrl
import prompts
import recon
import taskbridge
import vision_tools

MODEL = os.environ.get("MODEL_NAME", "")
RESPONSES_MODELS = ("gpt-6",)
RESPONSES_ONLY = re.compile(
    r"/v1/responses|not supported.{0,80} in /v1/chat/completions"
)

COMPACT_AT_TOKENS = int(os.environ.get("COMPACT_AT_TOKENS", "160000"))
LARGE_CONTEXT_MODELS = ("gemini-4", "gemini-3", "deepseek-")
TOOL_RESULT_CHARS = 24_000
OFFLOAD_CHARS = int(os.environ.get("OFFLOAD_CHARS", "14000"))
DIRECT_MCP_CHARS = 40_000
MAX_TOOLS = 128
MAX_PARALLEL_TOOLS = 6
PARALLEL_SAFE_TOOLS = frozenset({
    "read_file",
    "inspect_pdf_pages",
    "inspect_pdf_vectors",
    "inspect_image",
    "inspect_spreadsheet",
    "inspect_docx",
    "inspect_dxf",
    "inspect_email",
    "inspect_ifc",
    "search_documents",
    "mcp_find",
})
KEEP_RECENT_RESULTS = 10
MAX_LIVE_IMAGES = 6
FINISH_MARGIN_SEC = 180
RETRY_WAITS = (5, 10, 20, 30, 45, 60, 60, 90, 90, 120)

ENABLE_RECON = os.environ.get("ENABLE_RECON", "1") == "1"
ENABLE_VISION = os.environ.get("ENABLE_VISION", "1") == "1"
ENABLE_AUDIT_GATE = os.environ.get("ENABLE_AUDIT_GATE", "1") == "1"
ENABLE_VERIFIER = os.environ.get("ENABLE_VERIFIER", "1") == "1"
MAX_VERIFY_ROUNDS = int(os.environ.get("MAX_VERIFY_ROUNDS", "2"))
VERIFIER_MAX_TURNS = int(os.environ.get("VERIFIER_MAX_TURNS", "28"))
WORKER_MAX_TURNS = int(os.environ.get("WORKER_MAX_TURNS", "180"))
FIX_MAX_TURNS = int(os.environ.get("FIX_MAX_TURNS", "40"))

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
    r"image_url|multimodal|vision|does not support image|images? (are|is) not supported",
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

client = openai.AsyncOpenAI(
    base_url=os.environ.get("MODEL_BASE_URL"),
    api_key=os.environ.get("MODEL_API_KEY") or "none",
    max_retries=0,
    timeout=900,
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
            "description": "Timeout in seconds (default 120, max 600).",
        },
    ),
    make_tool(
        "read_file",
        "Read a UTF-8 text file from the task container.",
        ["path"],
        path={"type": "string"},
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
    ),
    make_tool(
        "inspect_ifc",
        "Run deterministic 3D BIM/IFC geometry inspection: entity counts,"
        " per-class Z-elevation bands (meters), and cross-category 3D"
        " bounding-box solid clashes or clearance violations.",
        ["path"],
        path={"type": "string"},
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

  async def call(self, name: str, arguments: dict[str, Any]) -> str:
    result = await self.call_tool(name, arguments)
    parts = []
    content = (
        result.get("content") if isinstance(result.get("content"), list) else []
    )
    for item in content:
      kind = item.get("type") if isinstance(item, dict) else None
      if kind == "text":
        parts.append(str(item.get("text", "")))
      elif kind == "resource":
        parts.append(json.dumps(item.get("resource"))[:TOOL_RESULT_CHARS])
      elif kind == "resource_link":
        parts.append(json.dumps(item)[:TOOL_RESULT_CHARS])
      else:
        parts.append(f"[{kind or 'unknown'} content not shown]")
    if not parts and result.get("structuredContent") is not None:
      parts.append(json.dumps(result["structuredContent"]))
    text = "\n".join(parts) or "(no content)"
    return f"error: {text}" if result.get("isError") else text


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
  """Runs one streaming tool-calling conversation (Worker or Verifier)."""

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
  ):
    self.role = role
    self.session = session
    self.tracker = tracker
    self.tools = tools
    self.mcp = mcp_map
    self.shared = shared_state
    self.finish_margin = finish_margin
    self.read_only = read_only

    self.messages: list[dict[str, Any]] = []
    self.prompt_tokens = 0
    self.output_ceiling = int(os.environ.get("MAX_OUTPUT_TOKENS", "32000"))
    self.context_window: int | None = None
    self.max_output = self.output_ceiling
    self.token_limit = "max_completion_tokens"
    self.effort_supported = True
    self.responses = MODEL.lower().startswith(RESPONSES_MODELS)
    self.turn_index = 0
    self.tool_call_count = 0
    self.last_tool_names: list[str] = []
    self.pending_images: list[dict[str, str]] = []
    self.has_new_images = False
    self.length_backoff = 0
    self.visual_call_count = 0
    self._visual_nudged = False
    self._last_compact_tokens = 0

  def start(self, system_prompt: str, user_prompt: str) -> None:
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

  async def run_until_answer(
      self,
      *,
      reserve: float,
      update_final: bool = False,
      max_turns: int = 200,
      stage_phase: str | None = None,
  ) -> str:
    nudges, head, stage_turns = 0, "", 0
    while stage_turns < max_turns:
      left = self.session.time_left()
      if left is not None and left < reserve:
        return await self.finish("Time is almost up for this stage.", reserve=self.finish_margin)
      phase = (
          "verify"
          if self.role == "verifier"
          else (stage_phase or str(self.shared.get("phase") or "DISCOVERY").lower())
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
        await self.session.log(
            f"transient model error exhausted retries ({str(exc)[:220]}); wrapping up gracefully"
        )
        return await self.finish(
            "Model endpoint experienced repeated transient errors.",
            reserve=self.finish_margin,
        )

      self.turn_index += 1
      stage_turns += 1
      arguments = [parse_arguments(call) for call in reply.calls.values()]
      if reply.text or reply.calls:
        self.messages.append(reply.message())
      text = visible(head + reply.text)
      if update_final and text:
        self.session.final_message = text

      if not reply.calls:
        if not visible(reply.text):
          # Empty reply with no tool call (whether finish=='length' from reasoning
          # exhaustion or finish=='stop'/other from bloated/wedged context): step
          # down reasoning effort, compact bloated context, and avoid burning
          # tokens in an empty-reply spiral.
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
            if nudges == 1 and (self.prompt_tokens > 100_000 or len(self.messages) > 24):
              await self.compact(force=True)
              self._last_compact_tokens = self.prompt_tokens
            self.append_user(
                f"Your previous turn produced no visible output or tool call"
                f" (finish={reply.finish}). Keep reasoning brief and IMMEDIATELY"
                " emit your next concrete tool call (e.g., run Python via bash"
                " to finish and package deliverables) or provide your concise"
                " final summary if all deliverables are verified on disk."
            )
            continue
          return text or ("" if self.role == "verifier" else self.session.final_message)
        if visible(reply.text) and reply.finish == "length":
          nudges, head, self.length_backoff = 0, head + reply.text, 0
          self.append_user(
              f"Your reply hit the {self.max_output}-token output limit."
              " Continue where it stopped, and write long content to files"
              " with write_file rather than in a reply."
          )
          continue
        return text or ("" if self.role == "verifier" else self.session.final_message)

      nudges, head, self.length_backoff = 0, "", 0
      self.last_tool_names = []
      self.pending_images = []
      call_pairs = list(zip(reply.calls.values(), arguments))

      # Execute contiguous PARALLEL_SAFE_TOOLS batches concurrently (up to 6 at
      # once under PLE's 8-request limit) while preserving exact call order and
      # running mutating tools sequentially.
      sem = asyncio.Semaphore(MAX_PARALLEL_TOOLS)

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
          self.pending_images.extend(imgs)
        self.messages.append(
            {"role": "tool", "tool_call_id": call["id"], "content": result}
        )

      # Attach any multimodal visual inspection frames cleanly as a user turn
      if self.pending_images and self.shared.get("vision_supported", True):
        parts: list[dict[str, Any]] = [
            {
                "type": "text",
                "text": "[Visual inspection frame(s): "
                + ", ".join(img["label"] for img in self.pending_images)
                + "]",
            }
        ]
        for img in self.pending_images[:4]:
          parts.append(
              {"type": "image_url", "image_url": {"url": img["data_url"]}}
          )
        self.messages.append({"role": "user", "content": parts})
        self.has_new_images = True
        self.pending_images = []

      # Auto-promote phase if model starts writing/editing or passes early
      # discovery without explicitly calling update_contract (cross-model safety)
      if self.role == "worker" and str(self.shared.get("phase") or "DISCOVERY").upper() == "DISCOVERY":
        if any(t in ("write_file", "edit_file") for t in self.last_tool_names) or stage_turns >= 20:
          self.shared["phase"] = "COMPUTE"

      # Periodically append lightweight remaining-time and milestone reminders
      left = self.session.time_left()
      reminders = []
      if left is not None:
        mins = max(0, int((left - reserve) // 60))
        if mins <= 30 or stage_turns % 5 == 0:
          reminders.append(f"{mins} minutes left in this stage")
      if self.role == "worker" and max_turns >= 80:
        if stage_turns == 35:
          reminders.append(
              "Milestone (turn 35): lock your design/computation and build a complete compliant v1 deliverable early at its exact target path"
          )
        elif stage_turns == 75:
          reminders.append(
              "Milestone (turn 75): ensure all required deliverable files are written on disk, reconciled across files, and programmatically verified for G=1"
          )
        elif stage_turns == max_turns - 15:
          reminders.append(
              "CRITICAL: only 15 turns left in this stage — write and verify every required deliverable file at its exact target path IMMEDIATELY"
          )
      if self.role == "verifier" and max_turns >= 12:
        if stage_turns == max_turns // 2:
          reminders.append(
              f"Audit midpoint (turn {stage_turns}/{max_turns}): ensure ALL 5 audit gates are covered — including compliance/constraint register coverage & row rules, citation/licensing rules, cross-file numeric reconciliation, CAD/PDF integrity, and core physics/math re-computation"
          )
        elif stage_turns == max_turns - 5:
          reminders.append(
              "Audit wrap-up (5 tool turns left): finish remaining high-risk checks now and emit your concrete VERDICT: PASS or VERDICT: FIX_REQUIRED with numbered [CRITICAL G=0] / [OPTIMIZATION O'] items"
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
      if reminders:
        note_str = "\n[" + " | ".join(reminders) + "]"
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
    if self.role == "verifier":
      prompt_text = (
          f"{why} Stop calling tools now and immediately emit your structured"
          " audit verdict strictly in the required format: either `VERDICT: PASS`"
          " (ONLY if every critical gate passed with zero confirmed defects) or"
          " `VERDICT: FIX_REQUIRED` followed by a numbered list of every confirmed"
          " `[CRITICAL G=0]` defect and material `[OPTIMIZATION O']` opportunity"
          " (naming exact file, sheet/row, clause, and discrepancy)."
      )
      finish_phase = "verify"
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
    if self.role == "verifier":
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
      strip_images_from_messages(self.messages)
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
    base_threshold = COMPACT_AT_TOKENS
    if (
        base_threshold == 160000
        and any(m in MODEL.lower() for m in LARGE_CONTEXT_MODELS)
    ):
      base_threshold = 240_000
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
    return (
        path
        if path.startswith("/")
        else posixpath.join(self.session.workdir, path)
    )

  async def _maybe_offload(self, label: str, text: str) -> str:
    """Offloads very large outputs to `/tmp/ple_outputs/` to keep prompt lean."""
    if len(text) <= OFFLOAD_CHARS:
      return text
    seq = self.shared["offload_seq"] = self.shared.get("offload_seq", 0) + 1
    out_path = f"/tmp/ple_outputs/{label}_{seq}.txt"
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

  async def _run_tool_with_images(
      self, name: str, args: dict[str, Any]
  ) -> tuple[str, list[dict[str, str]]]:
    await self.session.log(f"[{self.role}] {name} {json.dumps(args)[:350]}")
    try:
      if name == "update_contract":
        c = self.shared.setdefault("contract", {})
        if "phase" in args:
          self.shared["phase"] = str(args["phase"]).upper()
          c["phase"] = self.shared["phase"]
        for k in ("deliverables", "hard_constraints", "objective", "revisions", "notes"):
          if k in args and args[k] is not None:
            c[k] = args[k]
        return f"Contract updated (phase={self.shared.get('phase')}).", []

      if name == "inspect_pdf_pages":
        text, imgs = await vision_tools.inspect_pdf_pages(
            self.session,
            path=str(args["path"]),
            pages=str(args.get("pages", "1")),
            dpi=int(args.get("dpi", 150)),
            crop=args.get("crop"),
            include_text=bool(args.get("include_text", True)),
            grid=args.get("grid"),
        )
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
        text, imgs = await vision_tools.inspect_image(
            self.session,
            path=str(args["path"]),
            crop=args.get("crop"),
            grid=args.get("grid"),
        )
        return clip(text), imgs

      if name == "inspect_ifc":
        out = await vision_tools.inspect_ifc(
            self.session,
            path=str(args["path"]),
            clearance_mm=float(args.get("clearance_mm", 0.0)),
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
        if self.read_only and re.search(
            r"(?:^|__|_)(?:send|create|update|delete|remove|close|post|submit|write|edit|reply|approve|reject|set|put|patch|add|append|open_work|assign)(?:_|$)",
            t["name"].lower(),
        ):
          return (
              f"error: verifier is strictly read-only and may not invoke"
              f" state-mutating MCP tool `{name}`. Use only read/list/get tools."
          ), []
        if not self.read_only:
          self.shared.setdefault("mcp_calls", []).append(name)
        norm_args = normalize_mcp_args(t.get("inputSchema") or {}, args)
        out = await server.call(t["name"], norm_args)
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
        return await self._maybe_offload("mcp", out), []

      if name == "mcp_find":
        return self._find_mcp(str(args.get("query", ""))), []

      if name == "bash":
        cap = int(self.session.limits.get("exec_timeout_sec") or 600)
        left = self.session.time_left()
        if left is not None:
          cap = min(cap, max(1, int(left - self.finish_margin)))
        res = await self.session.exec(
            str(args["command"]),
            taskbridge.positive_int(args.get("timeout_sec"), 120, cap),
        )
        note = " (timed out)" if res.get("timed_out") else ""
        out = f"exit code {res['exit_code']}{note}\n{res['output'] or '(no output)'}"
        return await self._maybe_offload("bash", out), []

      if name == "read_file":
        full = self._resolve_path(str(args["path"]))
        data = await self.session.read_file(full)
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
        text = data.decode("utf-8", "replace") or "(empty file)"
        return await self._maybe_offload("read", text), []

      if name == "write_file":
        if self.read_only:
          return "error: verifier is read-only; do not write deliverables", []
        full = self._resolve_path(str(args["path"]))
        size = await self.session.write_file(
            full, str(args["content"]), append=bool(args.get("append", False))
        )
        return f"{full} now holds {size} bytes", []

      if name == "edit_file":
        if self.read_only:
          return "error: verifier is read-only; do not edit deliverables", []
        full = self._resolve_path(str(args["path"]))
        text = (await self.session.read_file(full)).decode("utf-8")
        old_text = str(args["old_text"])
        new_text = str(args["new_text"])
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
      # Deterministic fallback handoff from live contract so wedged 300k+ contexts
      # always shrink safely even during transient API hiccups.
      c_str = json.dumps(self.shared.get("contract") or {}, indent=2, ensure_ascii=False)
      text = f"Contract state preserved across compaction:\n```json\n{c_str}\n```"
    if not text:
      return bool(pruned_imgs or cuts)
    self.messages = (
        self.messages[:2]
        + [
            {
                "role": "assistant",
                "content": "Engineering handoff notes (earlier turns compacted):\n" + text,
            },
            {
                "role": "user",
                "content": "Continue seamlessly from the handoff notes and complete all required deliverables.",
            },
        ]
        + self.messages[cut:]
    )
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


def build_readonly_mcp_args(schema: dict[str, Any]) -> dict[str, Any] | None:
  """Builds minimal read-only listing arguments from a tool's JSON schema."""
  if not isinstance(schema, dict):
    return {}
  props = schema.get("properties") or {}
  req = list(schema.get("required") or [])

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
        spec = p.get(rk) if isinstance(p.get(rk), dict) else {}
        if "default" in spec:
          out[rk] = spec["default"]
        elif spec.get("type") == "object":
          sub = fill_obj(spec.get("properties") or {}, list(spec.get("required") or []))
          if sub is None:
            return None
          out[rk] = sub
        else:
          return None
    return out

  if "request" in props and isinstance(props["request"], dict) and (
      props["request"].get("type") == "object" or "properties" in props["request"]
  ):
    sub_schema = props["request"]
    sub = fill_obj(
        sub_schema.get("properties") or {},
        list(sub_schema.get("required") or []),
    )
    if sub is None:
      return None
    return {"request": sub}
  return fill_obj(props, req)


def normalize_mcp_args(
    schema: dict[str, Any], args: dict[str, Any]
) -> dict[str, Any]:
  """Auto-wraps or unwraps single-key `{"request": {...}}` MCP tool arguments."""
  if not isinstance(schema, dict) or not isinstance(args, dict):
    return args
  props = schema.get("properties") or {}
  if not isinstance(props, dict):
    return args
  prop_keys = list(props.keys())
  if (
      prop_keys == ["request"]
      and isinstance(props.get("request"), dict)
      and (
          props["request"].get("type") == "object"
          or "properties" in props["request"]
      )
      and "request" not in args
  ):
    return {"request": args}
  if (
      "request" not in props
      and list(args.keys()) == ["request"]
      and isinstance(args.get("request"), dict)
  ):
    return args["request"]
  return args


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
    if not MCP_RECON_ALLOW.search(raw) or raw in seen_raw:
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


class PLEApexHarness:
  """Top-level orchestrator for one PLE task session."""

  def __init__(self, session: taskbridge.Session):
    self.session = session
    self.tracker = pareto_ctrl.ParetoTracker(MODEL)
    self.mcp_map: dict[str, tuple[MCPServer, dict[str, Any]]] = {}
    self.mcp_tools_extra: list[dict[str, Any]] = []
    self.mcp_prompt_section = ""
    self.mcp_summary_line = ""
    self.shared_state: dict[str, Any] = {
        "phase": "DISCOVERY",
        "contract": {},
        "mcp_calls": [],
        "vision_supported": ENABLE_VISION,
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
    base_count = len(CORE_TOOLS) + (len(VISION_AND_OFFICE_TOOLS) if ENABLE_VISION else 0) + 1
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

  async def run(self) -> str:
    await self._connect_mcp()
    left = self.session.time_left()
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
    worker_tools = list(CORE_TOOLS) + [CONTRACT_TOOL]
    if ENABLE_VISION:
      worker_tools += VISION_AND_OFFICE_TOOLS
    worker_tools += self.mcp_tools_extra

    verifier_tools = [CORE_TOOLS[0], CORE_TOOLS[1]]  # bash + read_file
    if ENABLE_VISION:
      verifier_tools += VISION_AND_OFFICE_TOOLS
    verifier_tools += self.mcp_tools_extra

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
    )
    worker_sys = prompts.WORKER_SYSTEM.format(
        workdir=self.session.workdir,
        mcp=self.mcp_prompt_section,
        minutes=int(left / 60) if left else "unlimited",
    )
    user_turn = self.session.instruction
    if recon_md:
      user_turn += f"\n\n{recon_md}"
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
        or worker.tool_call_count >= 4
        or len(self.mcp_map) >= 3
    )

    # Pre-Done Deterministic Integrity Gate + Checkpoint Ratchet + Optional Verifier
    has_clean_snapshot = False
    prior_verdict = ""
    last_audit_md = ""
    if is_nontrivial and (ENABLE_AUDIT_GATE or ENABLE_VERIFIER):
      for round_idx in range(max(1, MAX_VERIFY_ROUNDS)):
        audit_ok, changed_files, audit_md = True, [], ""
        if ENABLE_AUDIT_GATE:
          for audit_try in range(2):
            audit_ok, changed_files, audit_md = (
                await audit_tools.run_deterministic_audit(
                    self.session,
                    baseline_ts,
                    self.shared_state.get("mcp_calls", []),
                )
            )
            last_audit_md = audit_md or last_audit_md
            await self.session.log(
                f"audit round {round_idx + 1}.{audit_try + 1}: ok={audit_ok}"
                + ("" if audit_ok else f" | {audit_md.splitlines()[-1][:300]}")
            )
            if audit_ok:
              if changed_files:
                if await audit_tools.snapshot_deliverables(self.session, changed_files):
                  has_clean_snapshot = True
              break
            left = self.session.time_left()
            if left is not None and left < finish_margin + 120:
              break
            self.shared_state["phase"] = "FIX"
            worker.append_user(
                "The automated deterministic deliverable integrity gate FAILED"
                f" before final verification:\n\n{audit_md}\n\nFix EVERY failed"
                " check immediately (make sure all required deliverables are"
                " written at the exact requested paths, 3D IFC models have ZERO"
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
          if not audit_ok and has_clean_snapshot:
            restored = await audit_tools.restore_deliverables(self.session)
            await self.session.log(
                f"ratchet: restored {restored} clean deliverable file(s) after failed fix audit"
            )

        left = self.session.time_left()
        if not ENABLE_VERIFIER:
          break
        missing_primary = (
            ENABLE_AUDIT_GATE
            and not audit_ok
            and (
                "NO DELIVERABLE FILES" in audit_md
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
          continue
        min_ver_time = 300 if round_idx == 0 else 540
        if left is not None and left < finish_margin + min_ver_time:
          break

        verifier = RoleRunner(
            role="verifier",
            session=self.session,
            tracker=self.tracker,
            tools=verifier_tools,
            mcp_map=self.mcp_map,
            shared_state=self.shared_state,
            finish_margin=finish_margin,
            read_only=True,
        )
        ver_sys = prompts.VERIFIER_SYSTEM.format(
            workdir=self.session.workdir,
            mcp=self.mcp_prompt_section,
        )
        contract_str = json.dumps(
            self.shared_state.get("contract") or {}, indent=2, ensure_ascii=False
        )
        prior_block = ""
        if round_idx > 0 and prior_verdict:
          prior_block = (
              f"\n\n## Prior Verification Round {round_idx} Findings (Now Fixed by Engineer)\n"
              "Verify FIRST that every confirmed defect below was actually resolved across"
              " ALL deliverables without breaking cross-file consistency, AND audit any"
              " remaining high-risk gates not completed in the previous round:\n"
              f"{clip(prior_verdict, 6000)}"
          )
        ver_prompt = (
            f"## Original Task Prompt\n{self.session.instruction}\n\n"
            f"{recon_md}\n\n"
            f"{audit_md}\n\n"
            f"## Engineer's Recorded Contract\n```json\n{contract_str}\n```\n\n"
            f"## Engineer's Final Summary\n{summary}"
            f"{prior_block}"
        )
        verifier.start(ver_sys, ver_prompt)
        ver_share = 0.45 if round_idx == 0 else 0.35
        ver_reserve = (
            finish_margin
            if left is None
            else max(finish_margin, left * ver_share if left > 900 else finish_margin)
        )
        ver_turns = (
            VERIFIER_MAX_TURNS
            if round_idx == 0
            else min(14, VERIFIER_MAX_TURNS)
        )
        verdict = await verifier.run_until_answer(
            reserve=ver_reserve, update_final=False, max_turns=ver_turns
        )
        await self.session.log(f"verifier round {round_idx + 1}: {verdict[:2500]}")

        verdict_clean = verdict.strip()
        prior_verdict = verdict_clean
        upper_v = verdict_clean.upper()
        has_major = ("[CRITICAL" in upper_v) or ("[OPTIMIZATION" in upper_v)
        passed = (
            not verdict_clean
            or "VERDICT: PASS" in upper_v
            or verdict_clean.strip("*_. \r\n\t").upper() == "PASS"
            or ("FIX_REQUIRED" in upper_v and not has_major)
        )
        if passed:
          break

        left = self.session.time_left()
        if left is not None and left < finish_margin + 180:
          break
        self.shared_state["phase"] = "FIX"
        worker.append_user(
            "An independent Principal Engineer audited your deliverables and"
            f" returned:\n\n{verdict_clean}\n\nVerify each item against the"
            " primary source files; resolve every confirmed `[CRITICAL G=0]`"
            " defect and high-impact `[OPTIMIZATION O']` opportunity (do not"
            " break already-verified constraints if a reviewer item rests on a"
            " misreading). Re-run your checks and regenerate final deliverables"
            " (including repackaging any ZIP archive and recalculating any"
            " Excel formulas!), then reply with a clean, authoritative final"
            " engineering summary of the delivered files, MCP actions, and"
            " verified key numbers with units (do not include internal reviewer"
            " tags such as `FIX_REQUIRED`)."
        )
        summary = (
            await worker.run_until_answer(
                reserve=finish_margin,
                update_final=True,
                max_turns=FIX_MAX_TURNS,
                stage_phase="fix",
            )
            or summary
        )
        # Final quick deterministic integrity check after worker fixes
        if ENABLE_AUDIT_GATE:
          post_ok, post_changed, post_md = await audit_tools.run_deterministic_audit(
              self.session,
              baseline_ts,
              self.shared_state.get("mcp_calls", []),
          )
          await self.session.log(
              f"post-fix audit round {round_idx + 1}: ok={post_ok}"
              + ("" if post_ok else f" | {post_md.splitlines()[-1][:300]}")
          )
          if post_ok and post_changed:
            if await audit_tools.snapshot_deliverables(self.session, post_changed):
              has_clean_snapshot = True
          elif not post_ok and (self.session.time_left() or 9999) > finish_margin + 120:
            worker.append_user(
                "Post-fix deterministic deliverable check FAILED:\n\n"
                f"{post_md}\n\nRepair immediately and reply with your clean final summary."
            )
            summary = (
                await worker.run_until_answer(
                    reserve=finish_margin, update_final=True, max_turns=15
                )
                or summary
            )
            final_ok, _, _ = await audit_tools.run_deterministic_audit(
                self.session,
                baseline_ts,
                self.shared_state.get("mcp_calls", []),
            )
            if not final_ok and has_clean_snapshot:
              restored = await audit_tools.restore_deliverables(self.session)
              await self.session.log(
                  f"ratchet: restored {restored} clean deliverable file(s) after post-fix regression"
              )
          elif not post_ok and has_clean_snapshot:
            restored = await audit_tools.restore_deliverables(self.session)
            await self.session.log(
                f"ratchet: restored {restored} clean deliverable file(s) before exit"
            )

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
