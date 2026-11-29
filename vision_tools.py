# Copyright 2026 PLE-Apex Contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Serve-side multimodal PDF/drawing vision, image crop, Excel, and DOCX tools.

Runs inside `/opt/harness/venv` (serve container) using `pymupdf` (`fitz`),
`Pillow`, `openpyxl`, and `python-docx`. Files <= 10 MB are fetched directly
via `session.read_file` with zero task-container dependency; larger PDFs fall
back to rendering requested page(s) inside `/tmp/ple_render/` in the task
container and pulling the compact PNG back.
"""

from __future__ import annotations

import base64
import collections
import email
import email.policy
import io
import json
import math
import posixpath
import re
from typing import Any

import docx
import ezdxf
import openpyxl
from PIL import Image
import pymupdf as fitz
import taskbridge

MAX_IMAGE_DIM = 1600
MAX_PAGES_PER_CALL = 4
EXCEL_ERRORS = frozenset({
    "#REF!",
    "#DIV/0!",
    "#VALUE!",
    "#NAME?",
    "#N/A",
    "#NUM!",
    "#NULL!",
})


def _resolve(session: taskbridge.Session, path: str) -> str:
  return (
      path
      if path.startswith("/")
      else posixpath.join(session.workdir, path)
  )


def _parse_pages(spec: str, total_pages: int) -> list[int]:
  """Parses 1-based page specs like '1', '1,3', '2-4' into 0-based indices."""
  indices: list[int] = []
  for part in str(spec or "1").split(","):
    part = part.strip()
    if not part:
      continue
    if "-" in part:
      a_str, b_str = part.split("-", 1)
      try:
        a, b = int(a_str.strip()), int(b_str.strip())
      except ValueError:
        continue
      step = 1 if b >= a else -1
      for p in range(a, b + step, step):
        if 1 <= p <= total_pages and (p - 1) not in indices:
          indices.append(p - 1)
    else:
      try:
        p = int(part)
      except ValueError:
        continue
      if 1 <= p <= total_pages and (p - 1) not in indices:
        indices.append(p - 1)
  return indices[:MAX_PAGES_PER_CALL]


def _encode_pil_png(img: Image.Image, max_dim: int = MAX_IMAGE_DIM) -> tuple[str, int, int]:
  """Resizes `img` if needed and encodes as base64 data URL."""
  if img.mode not in ("RGB", "RGBA"):
    img = img.convert("RGB")
  w, h = img.size
  if max(w, h) > max_dim:
    scale = max_dim / float(max(w, h))
    img = img.resize(
        (max(1, int(w * scale)), max(1, int(h * scale))),
        Image.Resampling.LANCZOS,
    )
    w, h = img.size
  buf = io.BytesIO()
  img.save(buf, format="PNG", optimize=True)
  b64 = base64.b64encode(buf.getvalue()).decode("ascii")
  return f"data:image/png;base64,{b64}", w, h


def _validate_crop(crop: Any) -> tuple[float, float, float, float] | None:
  if not crop or not isinstance(crop, (list, tuple)) or len(crop) != 4:
    return None
  try:
    x0, y0, x1, y1 = [float(v) for v in crop]
  except (TypeError, ValueError):
    return None
  x0 = max(0.0, min(1.0, x0))
  y0 = max(0.0, min(1.0, y0))
  x1 = max(0.0, min(1.0, x1))
  y1 = max(0.0, min(1.0, y1))
  if x1 <= x0 + 0.01 or y1 <= y0 + 0.01:
    return None
  return (x0, y0, x1, y1)


async def _render_large_pdf_in_task(
    session: taskbridge.Session,
    path: str,
    pages_spec: str,
    dpi: int,
    crop_box: tuple[float, float, float, float] | None,
) -> tuple[str, list[dict[str, str]]]:
  """Fallback when PDF > 10 MB: renders requested pages inside task container."""
  helper = r"""
import json, os, shutil, subprocess, sys
path, pages_spec, dpi = sys.argv[1], sys.argv[2], int(sys.argv[3])
out_dir = "/tmp/ple_pdf_render"
os.makedirs(out_dir, exist_ok=True)
if shutil.which("pdfinfo"):
    info = subprocess.run(["pdfinfo", path], capture_output=True, text=True).stdout
else:
    info = ""
total = 0
for line in info.splitlines():
    if line.lower().startswith("pages:"):
        try:
            total = int(line.split(":", 1)[1].strip())
        except ValueError:
            pass
# Parse requested 1-based pages
req = []
for part in pages_spec.split(","):
    part = part.strip()
    if "-" in part:
        a, b = part.split("-", 1)
        req.extend(range(int(a), int(b) + 1))
    elif part:
        req.append(int(part))
req = [p for p in req if p >= 1 and (total == 0 or p <= total)][:3] or [1]
rendered = []
for p in req:
    prefix = os.path.join(out_dir, f"page_{p}")
    png = f"{prefix}.png"
    if os.path.exists(png):
        os.remove(png)
    if shutil.which("pdftoppm"):
        subprocess.run(["pdftoppm", "-png", "-r", str(dpi), "-f", str(p), "-l", str(p), "-singlefile", path, prefix], check=True)
        if os.path.exists(png):
            rendered.append({"page": p, "png": png})
    else:
        import fitz
        doc = fitz.open(path)
        total = len(doc)
        if p <= total:
            pix = doc[p - 1].get_pixmap(dpi=dpi)
            pix.save(png)
            rendered.append({"page": p, "png": png})
print(json.dumps({"total_pages": total, "rendered": rendered}))
"""
  cmd = (
      f"python3 -c {json.dumps(helper)} {json.dumps(path)}"
      f" {json.dumps(pages_spec)} {int(dpi)}"
  )
  res = await session.exec(cmd, timeout_sec=90)
  if res.get("exit_code") != 0:
    return (
        f"error: failed rendering >10MB PDF {path}: {res.get('output', '')[:600]}",
        [],
    )
  raw = res["output"].strip()
  data = json.loads(raw[raw.find("{") :])
  images: list[dict[str, str]] = []
  notes = [f"PDF `{path}` (large >10MB file, total pages: {data.get('total_pages') or '?'})"]
  for item in data.get("rendered") or []:
    png_bytes = await session.read_file(item["png"])
    img = Image.open(io.BytesIO(png_bytes))
    if crop_box:
      w, h = img.size
      img = img.crop((
          int(crop_box[0] * w),
          int(crop_box[1] * h),
          int(crop_box[2] * w),
          int(crop_box[3] * h),
      ))
    url, rw, rh = _encode_pil_png(img)
    label = f"{path} p.{item['page']}" + (f" crop={crop_box}" if crop_box else "")
    images.append({"label": label, "data_url": url})
    notes.append(f"- Rendered page {item['page']} ({rw}x{rh}px)")
  return "\n".join(notes), images


async def inspect_pdf_pages(
    session: taskbridge.Session,
    path: str,
    pages: str = "1",
    dpi: int = 150,
    crop: list[float] | None = None,
    include_text: bool = True,
) -> tuple[str, list[dict[str, str]]]:
  """Renders PDF pages (with optional zoom crop) and extracts text."""
  full_path = _resolve(session, path)
  crop_box = _validate_crop(crop)
  dpi = max(72, min(300, int(dpi or 150)))
  if crop_box and dpi < 220:
    dpi = 240  # Crisp callout/dimension reading when zoomed in

  read_res = await session.read_result(full_path)
  if not read_res.get("ok"):
    return f"error: cannot read {full_path}: {read_res.get('error')}", []
  if read_res.get("truncated"):
    return await _render_large_pdf_in_task(
        session, full_path, pages, dpi, crop_box
    )

  pdf_bytes = base64.b64decode(read_res["content_b64"])
  try:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
  except Exception as exc:
    return f"error: failed to parse PDF {full_path}: {exc}", []

  total_pages = len(doc)
  page_indices = _parse_pages(pages, total_pages)
  if not page_indices:
    doc.close()
    return (
        f"error: no valid pages in {pages!r} (PDF has {total_pages} pages)",
        [],
    )

  notes = [
      f"PDF `{full_path}` — {total_pages} total page(s); rendered page(s) {[i + 1 for i in page_indices]} at {dpi} DPI"
      + (f" with crop {crop_box}" if crop_box else "")
  ]
  images: list[dict[str, str]] = []
  for idx in page_indices:
    page = doc[idx]
    rect = page.rect
    clip_rect = None
    if crop_box:
      clip_rect = fitz.Rect(
          rect.x0 + crop_box[0] * rect.width,
          rect.y0 + crop_box[1] * rect.height,
          rect.x0 + crop_box[2] * rect.width,
          rect.y0 + crop_box[3] * rect.height,
      )
    pix = page.get_pixmap(dpi=dpi, clip=clip_rect, alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    url, rw, rh = _encode_pil_png(img)
    label = f"{full_path} p.{idx + 1}/{total_pages}" + (
        f" crop={list(crop_box)}" if crop_box else ""
    )
    images.append({"label": label, "data_url": url})
    notes.append(
        f"\n### Page {idx + 1} ({rect.width:.0f}x{rect.height:.0f} pt -> image {rw}x{rh} px)"
    )
    if include_text:
      txt = (page.get_text("text", clip=clip_rect) or "").strip()
      if txt:
        if len(txt) > 3500:
          txt = txt[:3500] + "\n[... page text clipped ...]"
        notes.append(txt)
      else:
        notes.append("(no embedded text layer; inspect attached rendered image)")
  doc.close()
  notes.append(
      "\n[Visual frame(s) attached below for multimodal inspection. Use `crop=[x0,y0,x1,y1]` to zoom into tiny dimensions, schedules, or title blocks.]"
  )
  return "\n".join(notes), images


async def inspect_image(
    session: taskbridge.Session,
    path: str,
    crop: list[float] | None = None,
) -> tuple[str, list[dict[str, str]]]:
  """Loads a PNG/JPEG/TIFF/WEBP image from the task container (optionally cropped)."""
  full_path = _resolve(session, path)
  crop_box = _validate_crop(crop)
  raw = await session.read_file(full_path)
  try:
    img = Image.open(io.BytesIO(raw))
    orig_w, orig_h = img.size
  except Exception as exc:
    return f"error: cannot decode image {full_path}: {exc}", []

  if crop_box:
    img = img.crop((
        int(crop_box[0] * orig_w),
        int(crop_box[1] * orig_h),
        int(crop_box[2] * orig_w),
        int(crop_box[3] * orig_h),
    ))
  url, rw, rh = _encode_pil_png(img)
  label = f"{full_path}" + (f" crop={list(crop_box)}" if crop_box else "")
  note = (
      f"Image `{full_path}` (original {orig_w}x{orig_h}px -> sent {rw}x{rh}px"
      + (f", crop={list(crop_box)}" if crop_box else "")
      + "). Visual frame attached below."
  )
  return note, [{"label": label, "data_url": url}]


async def inspect_spreadsheet(
    session: taskbridge.Session,
    path: str,
    sheet: str | None = None,
    max_rows: int = 80,
    max_cols: int = 24,
) -> str:
  """Inspects an `.xlsx`/`.xlsm` workbook showing values, formulas, and formula errors."""
  full_path = _resolve(session, path)
  raw = await session.read_file(full_path)
  try:
    wb_f = openpyxl.load_workbook(io.BytesIO(raw), data_only=False, read_only=True)
    wb_v = openpyxl.load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
  except Exception as exc:
    return f"error: cannot open workbook {full_path}: {exc}"

  try:
    sheet_names = list(wb_f.sheetnames)
    errors: list[str] = []
    uncached_formulas = 0
    for sname in sheet_names:
      ws_f, ws_v = wb_f[sname], wb_v[sname]
      for r_idx, (row_f, row_v) in enumerate(
          zip(ws_f.iter_rows(values_only=True), ws_v.iter_rows(values_only=True)),
          start=1,
      ):
        if r_idx > 2000:
          break
        for c_idx, (vf, vv) in enumerate(zip(row_f, row_v), start=1):
          if isinstance(vv, str) and vv.strip() in EXCEL_ERRORS:
            col_let = openpyxl.utils.get_column_letter(c_idx)
            errors.append(f"{sname}!{col_let}{r_idx}={vv.strip()} (formula={vf})")
          elif isinstance(vf, str) and vf.startswith("=") and vv is None:
            uncached_formulas += 1

    target = sheet if (sheet and sheet in sheet_names) else sheet_names[0]
    lines = [
        f"Workbook `{full_path}` | Sheets ({len(sheet_names)}): {', '.join(sheet_names)}",
        f"Formula Errors Found: {len(errors)}"
        + (f" -> {', '.join(errors[:25])}" if errors else " (CLEAN)"),
    ]
    if uncached_formulas:
      lines.append(
          f"WARNING: {uncached_formulas} formula cell(s) have empty cached values (recalculate with LibreOffice headless before finalizing!)."
      )
    if sheet and sheet not in sheet_names:
      lines.append(f"Note: requested sheet {sheet!r} not found; showing {target!r}.")

    ws_f, ws_v = wb_f[target], wb_v[target]
    lines.append(
        f"\n### Sheet `{target}` (dim: {ws_f.max_row} rows x {ws_f.max_column} cols, showing up to {max_rows}x{max_cols})"
    )
    shown = 0
    for r_idx, (row_f, row_v) in enumerate(
        zip(
            ws_f.iter_rows(max_row=max_rows, max_col=max_cols, values_only=True),
            ws_v.iter_rows(max_row=max_rows, max_col=max_cols, values_only=True),
        ),
        start=1,
    ):
      if all(v is None for v in row_f) and all(v is None for v in row_v):
        continue
      cells = []
      for c_idx, (vf, vv) in enumerate(zip(row_f, row_v), start=1):
        if vf is None and vv is None:
          cells.append("")
        elif isinstance(vf, str) and vf.startswith("="):
          cells.append(f"{vv} [{vf}]")
        else:
          s = str(vv if vv is not None else vf).replace("\n", " ")
          cells.append(s[:60])
      # Trim trailing empty cells
      while cells and cells[-1] == "":
        cells.pop()
      lines.append(f"R{r_idx}: " + " | ".join(cells))
      shown += 1
    if shown == 0:
      lines.append("(sheet appears empty)")
    return "\n".join(lines)
  finally:
    wb_f.close()
    wb_v.close()


async def inspect_docx(
    session: taskbridge.Session,
    path: str,
    max_chars: int = 14000,
) -> str:
  """Extracts paragraphs and tables cleanly from a `.docx` file."""
  full_path = _resolve(session, path)
  raw = await session.read_file(full_path)
  try:
    document = docx.Document(io.BytesIO(raw))
  except Exception as exc:
    return f"error: cannot open DOCX {full_path}: {exc}"

  out = [
      f"DOCX `{full_path}` — {len(document.paragraphs)} paragraph(s), {len(document.tables)} table(s)"
  ]
  for p in document.paragraphs:
    t = p.text.strip()
    if t:
      style = p.style.name if p.style else ""
      prefix = f"[{style}] " if style.startswith("Heading") else ""
      out.append(f"{prefix}{t}")
  for t_idx, tbl in enumerate(document.tables, start=1):
    out.append(f"\n--- Table {t_idx} ({len(tbl.rows)}x{len(tbl.columns)}) ---")
    for r_idx, row in enumerate(tbl.rows[:60], start=1):
      vals = [c.text.strip().replace("\n", " ")[:80] for c in row.cells]
      out.append(f"R{r_idx}: " + " | ".join(vals))
  text = "\n".join(out)
  if len(text) > max_chars:
    return text[:max_chars] + f"\n[... {len(text) - max_chars} chars truncated ...]"
  return text


DXF_UNITS = {
    0: "unitless",
    1: "inches",
    2: "feet",
    3: "miles",
    4: "millimeters",
    5: "centimeters",
    6: "meters",
}


async def inspect_dxf(
    session: taskbridge.Session,
    path: str,
    layer: str | None = None,
    max_texts: int = 120,
) -> str:
  """Extracts CAD layers, block counts, dimensions, texts, and line lengths from a `.dxf`."""
  full_path = _resolve(session, path)
  raw = await session.read_file(full_path)
  try:
    text_stream = io.StringIO(raw.decode("utf-8", errors="replace"))
    doc = ezdxf.read(text_stream)
  except Exception as exc:
    return f"error: cannot parse DXF {full_path}: {exc}"

  msp = doc.modelspace()
  insunits = int(doc.header.get("$INSUNITS", 0) or 0)
  unit_label = DXF_UNITS.get(insunits, f"code={insunits}")

  layer_counts: collections.Counter[str] = collections.Counter()
  layer_lengths: collections.defaultdict[str, float] = collections.defaultdict(float)
  block_counts: collections.Counter[str] = collections.Counter()
  texts: list[str] = []
  dims: list[str] = []
  xs: list[float] = []
  ys: list[float] = []

  def _add_pt(pt: Any) -> None:
    try:
      xs.append(float(pt[0]))
      ys.append(float(pt[1]))
    except Exception:
      pass

  for ent in msp:
    try:
      ent_layer = str(ent.dxf.layer)
    except Exception:
      ent_layer = "0"
    if layer and ent_layer.lower() != layer.lower():
      continue
    dxftype = ent.dxftype()
    layer_counts[ent_layer] += 1

    if dxftype == "LINE":
      s, e = ent.dxf.start, ent.dxf.end
      _add_pt(s); _add_pt(e)
      layer_lengths[ent_layer] += math.dist((s[0], s[1]), (e[0], e[1]))
    elif dxftype == "LWPOLYLINE":
      pts = [(p[0], p[1]) for p in ent.get_points("xy")]
      for p in pts:
        _add_pt(p)
      for a, b in zip(pts, pts[1:]):
        layer_lengths[ent_layer] += math.dist(a, b)
      if ent.closed and len(pts) > 2:
        layer_lengths[ent_layer] += math.dist(pts[-1], pts[0])
    elif dxftype == "INSERT":
      bname = str(ent.dxf.name)
      block_counts[f"{bname} ({ent_layer})"] += 1
      _add_pt(ent.dxf.insert)
      for attrib in getattr(ent, "attribs", []):
        t = str(attrib.dxf.text or "").strip()
        if t and len(texts) < max_texts:
          texts.append(f"[{ent_layer}|ATTRIB:{attrib.dxf.tag}] {t}")
    elif dxftype == "TEXT":
      t = str(ent.dxf.text or "").strip()
      _add_pt(ent.dxf.insert)
      if t and len(texts) < max_texts:
        texts.append(f"[{ent_layer}|TEXT] {t}")
    elif dxftype == "MTEXT":
      try:
        t = str(ent.plain_text() or "").strip().replace("\n", " / ")
      except Exception:
        t = str(ent.text or "").strip()
      _add_pt(ent.dxf.insert)
      if t and len(texts) < max_texts:
        texts.append(f"[{ent_layer}|MTEXT] {t[:180]}")
    elif dxftype == "DIMENSION":
      try:
        meas = ent.get_measurement()
      except Exception:
        meas = None
      txt = str(getattr(ent.dxf, "text", "") or "").strip()
      if len(dims) < 80:
        dims.append(f"[{ent_layer}] val={meas} text={txt!r}")

  bbox = (
      f"X:[{min(xs):.2f}, {max(xs):.2f}] (dX={max(xs)-min(xs):.2f}), "
      f"Y:[{min(ys):.2f}, {max(ys):.2f}] (dY={max(ys)-min(ys):.2f})"
      if xs and ys
      else "unavailable"
  )
  lines = [
      f"DXF `{full_path}` | version={doc.dxfversion} | units={unit_label} | bbox={bbox}"
      + (f" | filter_layer={layer}" if layer else ""),
      f"Layers ({len(layer_counts)} with entities):",
  ]
  for lname, cnt in layer_counts.most_common(40):
    ln = layer_lengths.get(lname, 0.0)
    extra = f", total_line_len={ln:.2f}" if ln > 0 else ""
    lines.append(f"  - `{lname}`: {cnt} entities{extra}")
  if block_counts:
    lines.append(f"\nBlock Inserts ({sum(block_counts.values())} total):")
    for bname, cnt in block_counts.most_common(40):
      lines.append(f"  - `{bname}`: {cnt}")
  if dims:
    lines.append(f"\nDimensions ({len(dims)} shown):")
    for d in dims[:50]:
      lines.append(f"  - {d}")
  if texts:
    lines.append(f"\nText / MTEXT / Attributes ({len(texts)} shown):")
    for t in texts[:max_texts]:
      lines.append(f"  - {t}")
  return "\n".join(lines)


async def inspect_email(
    session: taskbridge.Session,
    path: str,
    max_chars: int = 14000,
) -> str:
  """Parses an RFC-822 `.eml` file cleanly (headers, attachments, decoded body)."""
  full_path = _resolve(session, path)
  raw = await session.read_file(full_path)
  try:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
  except Exception as exc:
    return f"error: cannot parse email {full_path}: {exc}"

  out = [
      f"Email `{full_path}`",
      f"- **Date**: {msg.get('Date', '')}",
      f"- **From**: {msg.get('From', '')}",
      f"- **To**: {msg.get('To', '')}",
  ]
  if msg.get("Cc"):
    out.append(f"- **Cc**: {msg.get('Cc')}")
  out.append(f"- **Subject**: {msg.get('Subject', '')}")

  attachments: list[str] = []
  bodies: list[str] = []
  if msg.is_multipart():
    for part in msg.walk():
      disp = str(part.get_content_disposition() or "")
      fname = part.get_filename()
      ctype = part.get_content_type()
      if fname or disp == "attachment":
        payload = part.get_payload(decode=True) or b""
        attachments.append(f"{fname or '(unnamed)'} ({ctype}, {len(payload)} bytes)")
      elif ctype == "text/plain":
        try:
          bodies.append(part.get_content())
        except Exception:
          pass
      elif ctype == "text/html" and not bodies:
        try:
          html = part.get_content()
          bodies.append(re.sub(r"<[^>]+>", " ", html))
        except Exception:
          pass
  else:
    try:
      bodies.append(str(msg.get_content()))
    except Exception:
      bodies.append(raw.decode("utf-8", errors="replace"))

  if attachments:
    out.append(f"- **Attachments ({len(attachments)})**: " + ", ".join(attachments))
  out.append("\n### Body")
  body_text = "\n---\n".join(b.strip() for b in bodies if b and b.strip()) or "(empty body)"
  out.append(body_text)
  text = "\n".join(out)
  if len(text) > max_chars:
    return text[:max_chars] + f"\n[... {len(text) - max_chars} chars truncated ...]"
  return text


SEARCH_DOCS_SCRIPT = r"""
import email, email.policy, json, os, re, shutil, subprocess, sys, zipfile

query = sys.argv[1]
root = sys.argv[2]
max_hits = int(sys.argv[3])
pat = re.compile(query, re.I)

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".cache", "site-packages"}
TEXT_EXTS = {".md", ".txt", ".csv", ".json", ".yaml", ".yml", ".xml", ".sec", ".ies", ".idf", ".py", ".ini", ".toml", ".sql"}

hits = []
scanned = 0

def snippet(text, m):
    s = max(0, m.start() - 90)
    e = min(len(text), m.end() + 140)
    return text[s:e].replace("\n", " ").replace("\r", " ").strip()

def search_pdf(fpath):
    try:
        import pymupdf
        doc = pymupdf.open(fpath)
        for i, page in enumerate(doc, 1):
            txt = page.get_text("text") or ""
            m = pat.search(txt)
            if m:
                hits.append({"path": fpath, "loc": f"p.{i}/{len(doc)}", "snippet": snippet(txt, m)})
                if len(hits) >= max_hits:
                    break
        doc.close()
        return
    except Exception:
        pass
    try:
        import pypdf
        reader = pypdf.PdfReader(fpath)
        for i, page in enumerate(reader.pages, 1):
            txt = page.extract_text() or ""
            m = pat.search(txt)
            if m:
                hits.append({"path": fpath, "loc": f"p.{i}/{len(reader.pages)}", "snippet": snippet(txt, m)})
                if len(hits) >= max_hits:
                    break
        return
    except Exception:
        pass
    if shutil.which("pdftotext"):
        try:
            out = subprocess.run(["pdftotext", fpath, "-"], capture_output=True, text=True, timeout=15).stdout
            for i, page_txt in enumerate(out.split("\x0c"), 1):
                m = pat.search(page_txt)
                if m:
                    hits.append({"path": fpath, "loc": f"p.{i}", "snippet": snippet(page_txt, m)})
                    if len(hits) >= max_hits:
                        break
        except Exception:
            pass

def search_docx(fpath):
    try:
        with zipfile.ZipFile(fpath) as zf:
            xml = zf.read("word/document.xml").decode("utf-8", errors="replace")
        txt = re.sub(r"<[^>]+>", " ", xml)
        m = pat.search(txt)
        if m:
            hits.append({"path": fpath, "loc": "docx", "snippet": snippet(txt, m)})
    except Exception:
        pass

def search_xlsx(fpath):
    try:
        import openpyxl
        wb = openpyxl.load_workbook(fpath, data_only=True, read_only=True)
        for sname in wb.sheetnames:
            for r_idx, row in enumerate(wb[sname].iter_rows(values_only=True), 1):
                if r_idx > 1500:
                    break
                line = " | ".join(str(c) for c in row if c is not None)
                m = pat.search(line)
                if m:
                    hits.append({"path": fpath, "loc": f"{sname}!R{r_idx}", "snippet": snippet(line, m)})
                    break
            if len(hits) >= max_hits:
                break
        wb.close()
    except Exception:
        pass

for dirpath, dirnames, filenames in os.walk(root):
    dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".ple"))
    for fname in sorted(filenames):
        if len(hits) >= max_hits:
            break
        fpath = os.path.join(dirpath, fname)
        ext = os.path.splitext(fname)[1].lower()
        try:
            if os.path.getsize(fpath) > 40 * 1024 * 1024:
                continue
        except OSError:
            continue
        scanned += 1
        if ext == ".pdf":
            search_pdf(fpath)
        elif ext == ".docx":
            search_docx(fpath)
        elif ext in (".xlsx", ".xlsm"):
            search_xlsx(fpath)
        elif ext == ".eml":
            try:
                with open(fpath, "rb") as ef:
                    txt = ef.read().decode("utf-8", errors="replace")
                m = pat.search(txt)
                if m:
                    hits.append({"path": fpath, "loc": "eml", "snippet": snippet(txt, m)})
            except Exception:
                pass
        elif ext in TEXT_EXTS:
            try:
                with open(fpath, "r", encoding="utf-8", errors="replace") as tf:
                    txt = tf.read(2_000_000)
                m = pat.search(txt)
                if m:
                    line_no = txt.count("\n", 0, m.start()) + 1
                    hits.append({"path": fpath, "loc": f"L{line_no}", "snippet": snippet(txt, m)})
            except Exception:
                pass

print(json.dumps({"scanned": scanned, "hits": hits}, ensure_ascii=False))
"""


async def search_documents(
    session: taskbridge.Session,
    query: str,
    root: str | None = None,
    max_hits: int = 35,
) -> str:
  """Searches regex `query` across PDF, DOCX, XLSX, EML, SEC, and text project files."""
  search_root = _resolve(session, root) if root else session.workdir
  b64 = base64.b64encode(SEARCH_DOCS_SCRIPT.encode("utf-8")).decode("ascii")
  payload = json.dumps({
      "query": query,
      "root": search_root,
      "max_hits": int(max(1, min(60, max_hits))),
  })
  wrapped = (
      "import base64, json, sys\n"
      "cfg = json.load(sys.stdin)\n"
      "sys.argv = ['search', cfg['query'], cfg['root'], str(cfg['max_hits'])]\n"
      f"exec(base64.b64decode('{b64}').decode())\n"
  )
  wb64 = base64.b64encode(wrapped.encode("utf-8")).decode("ascii")
  cmd = (
      f"python3 -c 'import base64; exec(base64.b64decode(\"{wb64}\").decode())'"
      f" <<'__PLE_SEARCH_EOF__'\n{payload}\n__PLE_SEARCH_EOF__"
  )
  res = await session.exec(cmd, timeout_sec=90)
  if res.get("exit_code") != 0 or not res.get("output"):
    return f"error: document search failed ({res.get('exit_code')}): {res.get('output', '')[:500]}"
  raw = res["output"].strip()
  try:
    data = json.loads(raw[raw.find("{") :])
  except ValueError:
    return f"error: unparseable search output: {raw[:500]}"

  hits = data.get("hits") or []
  lines = [
      f"Document search for `{query}` under `{search_root}`: {len(hits)} match(es) across {data.get('scanned', 0)} file(s)"
  ]
  for h in hits:
    lines.append(f"- `{h['path']}` ({h['loc']}): {h['snippet']}")
  if not hits:
    lines.append(
        "(no text matches; note scanned raster PDFs/PNGs require visual inspection via inspect_pdf_pages/inspect_image)"
    )
  return "\n".join(lines)

