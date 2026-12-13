"""Conservative post-call evidence for source opens and MCP mutations.

An open means content was returned. It says nothing about whether the agent
understood a clause, or whether a returned object satisfies the task.
"""

from __future__ import annotations

import json
import posixpath
import re
import shlex
from dataclasses import dataclass
from typing import Any


_INSPECTIONS = {
    "read_file", "inspect_pdf_pages", "inspect_pdf_vectors", "inspect_image",
    "inspect_ifc", "inspect_spreadsheet", "inspect_docx", "inspect_dxf", "inspect_email",
}
_EMPTY = {"", "(no output)", "(empty file)", "(no content)"}


def _shell_open(command: str) -> str:
  """Recognize unambiguous single-file readers. Never credit arbitrary scripts."""
  if re.search(r"[;&|<>$\x60*?~\n\r#{}]", command):
    return ""
  try:
    argv = shlex.split(command)
  except ValueError:
    return ""
  if len(argv) < 2:
    return ""
  cmd, options, path = argv[0], argv[1:-1], argv[-1]
  if cmd == "pdftotext" and options and path == "-":
    path, options = options[-1], options[:-1]
    if options not in ([], ["-layout"]):
      return ""
  elif cmd in {"cat", "head", "tail"}:
    if options not in ([], ["--"]) and not (
        cmd != "cat" and re.fullmatch(r"-n ?\d+|-\d+", " ".join(options))
    ):
      return ""
  elif cmd == "sed" and len(options) == 2 and options[0] == "-n":
    if not re.fullmatch(r"\d+(?:,\d+)?p", options[1]):
      return ""
  else:
    return ""
  return path if not path.startswith("-") else ""


def opened_paths(
    name: str, args: dict[str, Any], text: str, imgs: list[Any] | None = None,
) -> set[str]:
  """Paths with positive evidence, before resolving relative names via session.workdir."""
  if not isinstance(args, dict):
    return set()
  result = (text or "").strip()
  if name == "bash":
    header, _, result = result.partition("\n")
    if header != "exit code 0":
      return set()
    path = _shell_open(str(args.get("command") or ""))
  elif name in _INSPECTIONS:
    path = str(args.get("path") or "").strip()
  else:
    return set()
  if not path or result.lower().startswith(("error:", "traceback (most recent call last)")):
    return set()
  if imgs:
    return {path}
  if result.strip().strip("\x60") in _EMPTY | {path, posixpath.basename(path)}:
    return set()
  if name == "read_file" and (" is a binary file (" in result or "is past the end" in result):
    return set()
  # With vision unavailable a header describing an unseen frame is not content.
  if result.startswith("Image \x60") and "[OCR Text]" not in result:
    return set()
  if name == "inspect_pdf_pages" and result.startswith("PDF \x60"):
    body = [
        line for line in result.splitlines()[1:] if line.strip() and not line.startswith((
            "### Page ", "- Rendered page ", "(no embedded text", "[Visual frame",
        ))
    ]
    if not body:
      return set()
  return {path}


_WRITE = set(
    "send create update delete remove close post submit write edit reply approve reject "
    "set put patch add append assign save upload move rename copy share publish modify "
    "insert upsert cancel forward trash archive mark unshare replace".split()
)
_READ = set(
    "list get read search find select fetch show view inbox download inspect render describe".split()
)
_DISCOVERY = {"list", "search", "find", "inbox", "tree", "schema", "metadata", "describe"}
_CONFIRMED = re.compile(
    r"\b(?:sent|created|updated|saved|posted|submitted|written|uploaded|"
    r"deleted|assigned|appended|published|delivered|modified|completed)\b", re.I,
)
_FAILURE = re.compile(
    r"\b(?:error|failed|failure|invalid|denied|unauthorized|forbidden|cancelled|"
    r"pending|rejected|unable|cannot|not|missing|required|unexpected keyword|"
    r"timed out|no changes|dry[ _-]?run|preview|would|partial|queued|simulated)\b", re.I,
)


def _tokens(name: str) -> list[str]:
  name = re.sub(r"([a-z])([A-Z])", r"\1_\2", name)
  return re.findall(r"[a-z0-9]+", name.lower())


def mcp_is_write(tool: dict[str, Any]) -> bool:
  """Recognized mutation name, independent of whether a call succeeded."""
  tokens = _tokens(str(tool.get("name", "")))
  return bool(_WRITE.intersection(tokens)) or "open_work" in "_".join(tokens)


def mcp_is_read(tool: dict[str, Any]) -> bool:
  """Positive allowlist for read-only roles. Generic executors are ambiguous."""
  annotations = tool.get("annotations") or {}
  hint = annotations.get("readOnlyHint") if isinstance(annotations, dict) else None
  if mcp_is_write(tool) or hint is False:
    return False
  tokens = set(_tokens(str(tool.get("name", ""))))
  return hint is True or bool(_READ & tokens and not tokens & {"execute", "run", "query", "sql"})


@dataclass(frozen=True)
class MCPEvent:
  tool: str
  write: bool
  # Exact server/app, resource type and object identity returned by the service.
  target: tuple[str, str, str] | None
  source: bool = False


def _target(name: str, payload: dict[str, Any]) -> tuple[str, str, str] | None:
  server, _, raw = name.rpartition("__")
  parts = _tokens(raw)
  for i, verb in enumerate(parts):
    if verb not in _READ | _WRITE:
      continue
    if _DISCOVERY.intersection(parts):
      return None
    resource = "_".join(parts[i + 1:])
    if not resource:
      return None
    for obj in (payload, payload.get("data"), payload.get("result")):
      if not isinstance(obj, dict):
        continue
      item = obj.get(resource, obj)
      if not isinstance(item, dict):
        continue
      for key in (resource + "_id", "id", "path"):
        val = item.get(key)
        if type(val) in (int, str) and str(val).strip():
          return (server + "__" + "_".join(parts[:i]), resource, key.split("_")[-1] + ":" + str(val))
    break
  return None


def _preview(payload: dict[str, Any]) -> bool:
  return any(
      str(payload.get(k, "")).lower() in {"true", "1", "yes"}
      for k in ("dry_run", "dryRun", "preview", "validate_only", "validateOnly", "simulate")
  )


def _failure(payload: dict[str, Any]) -> bool:
  if any(str(payload.get(k)).lower() in {"false", "0"} for k in ("ok", "success")):
    return True
  if any(payload.get(k) for k in ("error", "errors", "isError", "is_error")):
    return True
  if _FAILURE.search(str(payload.get("message", ""))[:300]):
    return True
  for key in ("status", "status_code", "statusCode"):
    status = str(payload.get(key, ""))
    if _FAILURE.search(status.replace("_", " ")) or re.match(r"^[45]\d\d(?:\D|$)", status):
      return True
  return _preview(payload)


def _source_read(tool: dict[str, Any], payloads: list[dict[str, Any]], plain: str) -> bool:
  """Discovery and bare status/ID responses cannot anchor a source citation."""
  tokens = set(_tokens(str(tool.get("name", ""))))
  if _DISCOVERY & tokens or not mcp_is_read(tool):
    return False
  if plain:
    return not re.match(r"(?i)^(?:none|null|no .*found|no (?:rows|results)|ok|\[MCP .*omitted)\b", plain)
  excluded = {"id", "path", "ok", "status", "success", "error", "count", "total", "truncated"}
  for payload in payloads:
    for key, val in payload.items():
      if key in excluded or key.endswith("_id") or not val:
        continue
      if isinstance(val, dict) and not (set(val) - excluded):
        continue
      return True
  return False


def _parts(text: str) -> tuple[list[dict[str, Any]], str] | None:
  """Text, JSON or text/JSON followed by newline-delimited structuredContent."""
  if text.startswith("[MCP "):
    return ([], text) if "attached" in text or " OCR]:" in text else None
  if text.startswith(("{", "[")):
    try:
      parsed = json.loads(text)
    except (ValueError, RecursionError):
      pass
    else:
      if not parsed:
        return None
      return [parsed] if isinstance(parsed, dict) else [], ""
  before, sep, last = text.rpartition("\n")
  if sep and last.startswith("{"):
    try:
      extra = json.loads(last)
      if before.startswith(("{", "[")):
        obj = json.loads(before)
        return ([obj, extra] if isinstance(obj, dict) else [extra]), ""
      return [extra], before
    except (ValueError, RecursionError):
      return None
  return None if text.startswith(("{", "[")) else ([], text)


def mcp_event(
    name: str, tool: dict[str, Any], args: dict[str, Any], text: str,
) -> MCPEvent | None:
  """Validate the MCPServer text envelope before truncation or schema suggestions."""
  text = (text or "").strip()
  if text.lower() in _EMPTY or text.lower().startswith("error:"):
    return None
  write = mcp_is_write(tool)
  if write:
    # A read of e.g. get_send_status must not become a confirmed send.
    tokens = _tokens(str(tool.get("name", "")).split("__")[-1])
    first = next((t for t in tokens if t in _READ | _WRITE), "")
    hints = tool.get("annotations")
    if first in _READ or (isinstance(hints, dict) and hints.get("readOnlyHint") is True):
      return None
  if write and isinstance(args, dict) and any(
      _preview(obj) for obj in (args, *(args.get(k) for k in ("request", "input", "data", "params")))
      if isinstance(obj, dict)
  ):
    return None
  # A write must have a positive receipt. Never infer one from a request's ID.
  parts = _parts(text)
  if parts is None:
    return None
  payloads, plain = parts
  if _FAILURE.search(plain[:300]) or any(
      _failure(obj) for p in payloads for obj in (p, p.get("result"), p.get("data"))
      if isinstance(obj, dict)
  ):
    return None
  if write and not _CONFIRMED.search(plain[:300]) and not any(
        payload.get("success") is True or payload.get("ok") is True
        or str(payload.get("status", "")).lower() in {"ok", "success", "201", "204"}
        or _CONFIRMED.fullmatch(str(payload.get("status", "")))
        for payload in payloads
  ):
    return None
  source = not write and _source_read(tool, payloads, plain)
  targets = {_target(name, payload) for payload in payloads} - {None}
  target = targets.pop() if len(targets) == 1 and (write or source) else None
  return MCPEvent(name, write, target, source)


def record_mcp_result(
    shared: dict[str, Any], name: str, tool: dict[str, Any], args: dict[str, Any],
    text: str, *, read_only: bool,
) -> None:
  """Record only successful calls. Keep matching metadata, never raw MCP bodies."""
  events = shared.setdefault("mcp_evidence", [])
  event = mcp_event(name, tool, args, text)
  if event is None or (read_only and event.write):
    return
  shared.setdefault("mcp_all_used", set()).add(name.lower())
  if event.source:
    shared.setdefault("mcp_sources", set()).add(name.lower())
  if not read_only:
    shared.setdefault("mcp_calls", []).append(name)
    if event.write:
      shared.setdefault("confirmed_mcp_writes", []).append(name)
    events.append(event)


def turn_mcp_events(
    shared: dict[str, Any], cursor: int,
    executed: list[tuple[dict[str, Any], Any, str]], mcp_names: set[str] | None,
) -> tuple[list[MCPEvent], int]:
  """Share the pre-offload event stream with both graphs, or replay saved calls."""
  if "mcp_evidence" in shared:
    events = shared["mcp_evidence"]
    return events[cursor:], len(events)
  replay = []
  for call, args, result in executed:
    if not isinstance(args, dict):
      continue
    cname = str(call.get("name", ""))
    name = str(args.get("tool", "")) if cname == "mcp_call" else cname
    if not name or (cname != "mcp_call" and name not in (mcp_names or set())):
      continue
    params = args.get("arguments", {}) if cname == "mcp_call" else args
    if isinstance(params, str):
      try:
        params = json.loads(params)
      except (ValueError, RecursionError):
        continue
    if isinstance(params, dict):
      event = mcp_event(name, {"name": name}, params, str(result or ""))
      if event:
        replay.append(event)
  return replay, 0
