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

import asyncio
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
from PIL import Image, ImageDraw
import pymupdf as fitz
import taskbridge

MAX_IMAGE_DIM = 1600
MAX_PAGES_PER_CALL = 4
_OCR_ENGINE: Any = False  # lazy singleton: False=uninitialized, None=unavailable
_OCR_CACHE: dict[tuple[str, int, str], str] = {}


def _get_ocr_engine() -> Any:
  """Lazily initializes offline RapidOCR inside `/opt/harness/venv` (zero network)."""
  global _OCR_ENGINE
  if _OCR_ENGINE is not False:
    return _OCR_ENGINE
  try:
    from rapidocr_onnxruntime import RapidOCR  # type: ignore
    _OCR_ENGINE = RapidOCR()
  except Exception:
    _OCR_ENGINE = None
  return _OCR_ENGINE


def _ocr_pil_sync(img: Image.Image) -> str:
  """Runs offline OCR on a PIL image and reconstructs reading-order lines."""
  engine = _get_ocr_engine()
  if engine is None:
    return ""
  try:
    import numpy as np  # type: ignore
    rgb = img.convert("RGB")
    w, h = rgb.size
    if max(w, h) > 2200:
      scale = 2200.0 / float(max(w, h))
      rgb = rgb.resize(
          (max(1, int(w * scale)), max(1, int(h * scale))),
          Image.Resampling.LANCZOS,
      )
    arr = np.asarray(rgb)
    result, _ = engine(arr)
    if not result:
      return ""
    items: list[tuple[float, float, float, str]] = []
    for entry in result:
      if not entry or len(entry) < 2:
        continue
      box, txt = entry[0], str(entry[1] or "").strip()
      if not txt:
        continue
      try:
        ys = [float(pt[1]) for pt in box]
        xs = [float(pt[0]) for pt in box]
        yc = sum(ys) / len(ys)
        bh = max(8.0, max(ys) - min(ys))
        xl = min(xs)
      except Exception:
        yc, bh, xl = 0.0, 14.0, 0.0
      items.append((yc, xl, bh, txt))
    if not items:
      return ""
    items.sort(key=lambda t: (t[0], t[1]))
    lines_out: list[str] = []
    cur_line: list[tuple[float, str]] = []
    cur_y = items[0][0]
    cur_tol = items[0][2] * 0.55
    for yc, xl, bh, txt in items:
      if cur_line and abs(yc - cur_y) > max(cur_tol, bh * 0.55):
        cur_line.sort(key=lambda p: p[0])
        lines_out.append("  ".join(p[1] for p in cur_line))
        cur_line = [(xl, txt)]
        cur_y = yc
        cur_tol = bh * 0.55
      else:
        cur_line.append((xl, txt))
    if cur_line:
      cur_line.sort(key=lambda p: p[0])
      lines_out.append("  ".join(p[1] for p in cur_line))
    return "\n".join(lines_out)
  except Exception:
    return ""


async def ocr_pil_image(
    img: Image.Image, *, cache_key: tuple[str, int, str] | None = None
) -> str:
  """Async wrapper around `_ocr_pil_sync` with bounded in-memory caching."""
  if cache_key is not None and cache_key in _OCR_CACHE:
    return _OCR_CACHE[cache_key]
  txt = await asyncio.to_thread(_ocr_pil_sync, img)
  if cache_key is not None:
    if len(_OCR_CACHE) >= 256:
      _OCR_CACHE.pop(next(iter(_OCR_CACHE)), None)
    _OCR_CACHE[cache_key] = txt
  return txt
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
  clean = str(path or "").replace("\x00", "").encode("utf-8", "replace").decode("utf-8").strip()
  if not clean:
    return ""
  w_norm = posixpath.normpath(str(getattr(session, "workdir", "/") or "/"))
  if clean.startswith("/"):
    resolved = posixpath.normpath(clean)
  else:
    rel = posixpath.normpath(clean)
    if w_norm in ("/filesystem", "/app") and (rel == w_norm.lstrip("/") or rel.startswith(w_norm.lstrip("/") + "/")):
      resolved = posixpath.normpath("/" + rel)
    else:
      resolved = posixpath.normpath(posixpath.join(w_norm, rel))
  for dup_root in ("/filesystem", "/app"):
    if resolved == f"{dup_root}{dup_root}":
      return dup_root
    if resolved.startswith(f"{dup_root}{dup_root}/"):
      return dup_root + resolved[len(dup_root) * 2 :]
  return resolved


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


def _overlay_coord_grid(img: Image.Image) -> Image.Image:
  """Draws subtle [0.0..1.0] normalized coordinate grid ticks & labels for precise cropping."""
  base = img.convert("RGBA")
  w, h = base.size
  if w < 180 or h < 180:
    return img
  overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
  draw = ImageDraw.Draw(overlay)
  line_rgba = (220, 40, 40, 75)
  bg_rgba = (255, 255, 255, 210)
  txt_rgba = (180, 20, 20, 245)

  for step in range(1, 10):
    frac = step / 10.0
    x = int(round(frac * w))
    y = int(round(frac * h))
    draw.line([(x, 0), (x, h)], fill=line_rgba, width=1)
    draw.line([(0, y), (w, y)], fill=line_rgba, width=1)
    lbl = f"{frac:.1f}"
    # Top & bottom X labels
    draw.rectangle([x - 12, 2, x + 14, 15], fill=bg_rgba)
    draw.text((x - 10, 3), lbl, fill=txt_rgba)
    draw.rectangle([x - 12, h - 16, x + 14, h - 3], fill=bg_rgba)
    draw.text((x - 10, h - 15), lbl, fill=txt_rgba)
    # Left & right Y labels
    draw.rectangle([2, y - 7, 26, y + 6], fill=bg_rgba)
    draw.text((4, y - 6), lbl, fill=txt_rgba)
    draw.rectangle([w - 27, y - 7, w - 3, y + 6], fill=bg_rgba)
    draw.text((w - 25, y - 6), lbl, fill=txt_rgba)

  return Image.alpha_composite(base, overlay).convert("RGB")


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
    ocr_txt = await ocr_pil_image(
        img, cache_key=(path, int(item["page"]), str(crop_box or "full"))
    )
    url, rw, rh = _encode_pil_png(img)
    label = f"{path} p.{item['page']}" + (f" crop={crop_box}" if crop_box else "")
    images.append({"label": label, "data_url": url})
    notes.append(f"- Rendered page {item['page']} ({rw}x{rh}px)")
    if ocr_txt:
      notes.append(
          "[OCR Text]:\n"
          + (ocr_txt[:3500] + "\n[... OCR text clipped ...]" if len(ocr_txt) > 3500 else ocr_txt)
      )
  return "\n".join(notes), images


async def inspect_pdf_pages(
    session: taskbridge.Session,
    path: str,
    pages: str = "1",
    dpi: int = 150,
    crop: list[float] | None = None,
    include_text: bool = True,
    grid: bool | None = None,
    ocr: bool = False,
) -> tuple[str, list[dict[str, str]]]:
  """Renders PDF pages (with optional zoom crop & [0..1] coordinate grid) and extracts text."""
  full_path = _resolve(session, path)
  crop_box = _validate_crop(crop)
  show_grid = bool(grid)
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
      + (f" with crop {crop_box}" if crop_box else (" with [0..1] coord grid" if show_grid else ""))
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
    txt = (page.get_text("text", clip=clip_rect) or "").strip() if include_text else ""
    need_ocr = bool(ocr) or (include_text and len(txt) < 40)
    render_dpi = max(dpi, 180) if need_ocr else dpi
    pix = page.get_pixmap(dpi=render_dpi, clip=clip_rect, alpha=False)
    raw_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    img = _overlay_coord_grid(raw_img) if show_grid else raw_img
    url, rw, rh = _encode_pil_png(img)
    label = f"{full_path} p.{idx + 1}/{total_pages}" + (
        f" crop={list(crop_box)}" if crop_box else ""
    )
    images.append({"label": label, "data_url": url})
    notes.append(
        f"\n### Page {idx + 1} ({rect.width:.0f}x{rect.height:.0f} pt -> image {rw}x{rh} px)"
    )
    if include_text or ocr:
      if not need_ocr:
        shown_txt = txt[:3500] + "\n[... page text clipped ...]" if len(txt) > 3500 else txt
        notes.append(shown_txt)
      else:
        ocr_txt = await ocr_pil_image(
            raw_img, cache_key=(full_path, idx + 1, str(crop_box or "full"))
        )
        if txt and ocr_txt:
          comb = f"{txt}\n[OCR Text]:\n{ocr_txt}"
          notes.append(comb[:4000] + ("\n[... OCR text clipped ...]" if len(comb) > 4000 else ""))
        elif ocr_txt:
          shown_ocr = ocr_txt[:4000] + "\n[... OCR text clipped ...]" if len(ocr_txt) > 4000 else ocr_txt
          notes.append(f"[OCR Text (scanned/image-only page)]:\n{shown_ocr}")
        elif txt:
          notes.append(txt)
        else:
          notes.append("(no embedded text layer; inspect attached rendered image)")
  doc.close()
  notes.append(
      "\n[Visual frame(s) attached below."
      + (
          " Read exact [0.0..1.0] coordinates from the grid border to pass `crop=[x0,y0,x1,y1]`."
          if show_grid
          else " Use `crop=[x0,y0,x1,y1]` (or `grid=true` / `inspect_pdf_vectors`) to zoom into fine callouts or schedules."
      )
      + "]"
  )
  return "\n".join(notes), images


async def inspect_image(
    session: taskbridge.Session,
    path: str,
    crop: list[float] | None = None,
    grid: bool | None = None,
    ocr: bool = False,
) -> tuple[str, list[dict[str, str]]]:
  """Loads a PNG/JPEG/TIFF/WEBP image from the task container (optionally cropped/gridded/OCRed)."""
  full_path = _resolve(session, path)
  crop_box = _validate_crop(crop)
  show_grid = bool(grid)
  raw = await session.read_file(full_path)
  try:
    raw_img = Image.open(io.BytesIO(raw))
    orig_w, orig_h = raw_img.size
  except Exception as exc:
    return f"error: cannot decode image {full_path}: {exc}", []

  if crop_box:
    raw_img = raw_img.crop((
        int(crop_box[0] * orig_w),
        int(crop_box[1] * orig_h),
        int(crop_box[2] * orig_w),
        int(crop_box[3] * orig_h),
    ))
  img = _overlay_coord_grid(raw_img) if show_grid else raw_img
  url, rw, rh = _encode_pil_png(img)
  label = f"{full_path}" + (f" crop={list(crop_box)}" if crop_box else "")
  note = (
      f"Image `{full_path}` (original {orig_w}x{orig_h}px -> sent {rw}x{rh}px"
      + (f", crop={list(crop_box)}" if crop_box else (", [0..1] coord grid overlaid" if show_grid else ""))
      + "). Visual frame attached below."
  )
  if ocr:
    ocr_txt = await ocr_pil_image(
        raw_img, cache_key=(full_path, 0, str(crop_box or "full"))
    )
    if ocr_txt:
      shown_ocr = ocr_txt[:3500] + "\n[... OCR text clipped ...]" if len(ocr_txt) > 3500 else ocr_txt
      note += f"\n\n[OCR Text]:\n{shown_ocr}"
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
scanned_pdfs = []
truncated_count = 0
MAX_HITS_PER_FILE = 2

def snippet(text, m):
    s = max(0, m.start() - 90)
    e = min(len(text), m.end() + 140)
    return text[s:e].replace("\n", " ").replace("\r", " ").strip()

def add_hit(fpath, loc, snip):
    global truncated_count
    if len(hits) < max_hits:
        hits.append({"path": fpath, "loc": loc, "snippet": snip})
    else:
        truncated_count += 1

def search_pdf(fpath):
    try:
        import pymupdf
        doc = pymupdf.open(fpath)
        total_chars = 0
        file_hits = 0
        for i, page in enumerate(doc, 1):
            txt = page.get_text("text") or ""
            total_chars += len(txt.strip())
            if file_hits < MAX_HITS_PER_FILE:
                m = pat.search(txt)
                if m:
                    add_hit(fpath, f"p.{i}/{len(doc)}", snippet(txt, m))
                    file_hits += 1
        if len(doc) > 0 and total_chars < 50:
            scanned_pdfs.append(f"{fpath} ({len(doc)}p)")
        doc.close()
        return
    except Exception:
        pass
    try:
        import pypdf
        reader = pypdf.PdfReader(fpath)
        total_chars = 0
        file_hits = 0
        for i, page in enumerate(reader.pages, 1):
            txt = page.extract_text() or ""
            total_chars += len(txt.strip())
            if file_hits < MAX_HITS_PER_FILE:
                m = pat.search(txt)
                if m:
                    add_hit(fpath, f"p.{i}/{len(reader.pages)}", snippet(txt, m))
                    file_hits += 1
        if len(reader.pages) > 0 and total_chars < 50:
            scanned_pdfs.append(f"{fpath} ({len(reader.pages)}p)")
        return
    except Exception:
        pass
    if shutil.which("pdftotext"):
        try:
            out = subprocess.run(["pdftotext", fpath, "-"], capture_output=True, text=True, timeout=15).stdout
            if len(out.strip()) < 50:
                scanned_pdfs.append(fpath)
            file_hits = 0
            for i, page_txt in enumerate(out.split("\x0c"), 1):
                if file_hits >= MAX_HITS_PER_FILE:
                    break
                m = pat.search(page_txt)
                if m:
                    add_hit(fpath, f"p.{i}", snippet(page_txt, m))
                    file_hits += 1
        except Exception:
            pass

def search_docx(fpath):
    try:
        with zipfile.ZipFile(fpath) as zf:
            xml_parts = [
                n for n in zf.namelist()
                if n == "word/document.xml"
                or (n.startswith("word/") and n.endswith(".xml") and any(k in n for k in ("header", "footer", "comments", "footnotes")))
            ]
            combined = []
            for part in xml_parts:
                xml = zf.read(part).decode("utf-8", errors="replace")
                combined.append(re.sub(r"<[^>]+>", " ", xml))
        txt = "\n".join(combined)
        m = pat.search(txt)
        if m:
            add_hit(fpath, "docx", snippet(txt, m))
    except Exception:
        pass

def search_xlsx(fpath):
    try:
        import openpyxl
        file_hits = 0
        for data_only in (True, False):
            wb = openpyxl.load_workbook(fpath, data_only=data_only, read_only=True)
            for sname in wb.sheetnames:
                if file_hits >= MAX_HITS_PER_FILE:
                    break
                for r_idx, row in enumerate(wb[sname].iter_rows(values_only=True), 1):
                    if r_idx > 2500:
                        break
                    line = " | ".join(str(c) for c in row if c is not None)
                    m = pat.search(line)
                    if m:
                        add_hit(fpath, f"{sname}!R{r_idx}", snippet(line, m))
                        file_hits += 1
                        break
            wb.close()
            if file_hits > 0:
                break
    except Exception:
        pass

for dirpath, dirnames, filenames in os.walk(root):
    dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".ple"))
    for fname in sorted(filenames):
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
                    add_hit(fpath, "eml", snippet(txt, m))
            except Exception:
                pass
        elif ext in TEXT_EXTS:
            try:
                with open(fpath, "r", encoding="utf-8", errors="replace") as tf:
                    txt = tf.read(2_000_000)
                m = pat.search(txt)
                if m:
                    line_no = txt.count("\n", 0, m.start()) + 1
                    add_hit(fpath, f"L{line_no}", snippet(txt, m))
            except Exception:
                pass

print(json.dumps({"scanned": scanned, "hits": hits, "truncated_count": truncated_count, "scanned_pdfs": scanned_pdfs[:25]}, ensure_ascii=False))
"""


async def search_documents(
    session: taskbridge.Session,
    query: str,
    root: str | None = None,
    max_hits: int = 50,
) -> str:
  """Searches regex `query` across PDF, DOCX, XLSX, EML, SEC, and text project files."""
  search_root = _resolve(session, root) if root else session.workdir
  b64 = base64.b64encode(SEARCH_DOCS_SCRIPT.encode("utf-8")).decode("ascii")
  payload = json.dumps({
      "query": query,
      "root": search_root,
      "max_hits": int(max(1, min(120, max_hits))),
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

  hits = list(data.get("hits") or [])
  trunc = int(data.get("truncated_count") or 0)
  scanned_pdfs = list(data.get("scanned_pdfs") or [])

  # Serve-side cached offline OCR search over scanned/image-only PDFs (<=10MB, up to 6 pages)
  if scanned_pdfs and _get_ocr_engine() is not None:
    try:
      pat_re = re.compile(query, re.I)
    except re.error:
      pat_re = None
    if pat_re is not None:
      still_unsearched: list[str] = []
      for sp_entry in scanned_pdfs[:12]:
        sp_path = sp_entry.split(" (", 1)[0].strip()
        try:
          rres = await session.read_result(sp_path)
          if not rres.get("ok") or rres.get("truncated"):
            still_unsearched.append(sp_entry)
            continue
          pdoc = fitz.open(stream=base64.b64decode(rres["content_b64"]), filetype="pdf")
          n_pg = len(pdoc)
          f_hits = 0
          for pidx in range(min(n_pg, 6)):
            pix = pdoc[pidx].get_pixmap(dpi=160, alpha=False)
            pimg = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            otxt = await ocr_pil_image(pimg, cache_key=(sp_path, pidx + 1, "full"))
            if otxt and f_hits < 2:
              m = pat_re.search(otxt)
              if m:
                s = max(0, m.start() - 90)
                e = min(len(otxt), m.end() + 140)
                snip = otxt[s:e].replace("\n", " ").strip()
                if len(hits) < max_hits:
                  hits.append({"path": sp_path, "loc": f"p.{pidx + 1}/{n_pg} [OCR]", "snippet": snip})
                else:
                  trunc += 1
                f_hits += 1
          pdoc.close()
          if n_pg > 6:
            still_unsearched.append(f"{sp_path} (pages 7-{n_pg})")
        except Exception:
          still_unsearched.append(sp_entry)
      still_unsearched.extend(scanned_pdfs[12:])
      scanned_pdfs = still_unsearched

  lines = [
      f"Document search for `{query}` under `{search_root}`: {len(hits)} shown"
      + (f" (+{trunc} more truncated; refine query)" if trunc else "")
      + f" across ALL {data.get('scanned', 0)} file(s) (max 2 hits/file)"
  ]
  for h in hits:
    lines.append(f"- `{h['path']}` ({h['loc']}): {h['snippet']}")
  if scanned_pdfs:
    lines.append(
        "\n⚠️ **Unsearchable Scanned / Image-Only PDFs (<50 text chars — MUST inspect visually with `inspect_pdf_pages` if relevant!)**: "
        + ", ".join(f"`{p}`" for p in scanned_pdfs)
    )
  if not hits:
    lines.append(
        "(no text matches; check any scanned PDFs listed above or PNGs visually via inspect_pdf_pages/inspect_image)"
    )
  return "\n".join(lines)


async def inspect_pdf_vectors(
    session: taskbridge.Session,
    path: str,
    page: int = 1,
    query: str | None = None,
) -> str:
  """Extracts exact normalized text boxes [x0,y0,x1,y1], colored vector markups, and tables from a PDF page."""
  full_path = _resolve(session, path)
  read_res = await session.read_result(full_path)
  if not read_res.get("ok"):
    return f"error: cannot read {full_path}: {read_res.get('error')}"
  if read_res.get("truncated"):
    return (
        f"error: {full_path} exceeds 10 MB; inspect vector text via bash python3 (pymupdf/pdfplumber)"
        " or render pages with inspect_pdf_pages."
    )
  pdf_bytes = base64.b64decode(read_res["content_b64"])
  try:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
  except Exception as exc:
    return f"error: cannot open PDF {full_path}: {exc}"

  try:
    total = len(doc)
    p_idx = max(0, min(total - 1, int(page or 1) - 1))
    pg = doc[p_idx]
    w, h = float(pg.rect.width or 1.0), float(pg.rect.height or 1.0)
    pat = re.compile(query, re.I) if query else None

    lines = [
        f"PDF Vector Inspector `{full_path}` — page {p_idx + 1}/{total} ({w:.0f}x{h:.0f} pt)"
        + (f" | filter=`{query}`" if query else "")
    ]

    # 1. Text blocks with normalized [x0, y0, x1, y1] coordinates for exact cropping
    blocks = pg.get_text("blocks") or []
    matched_blocks = []
    for b in blocks:
      if len(b) < 5:
        continue
      x0, y0, x1, y1, txt = b[0], b[1], b[2], b[3], str(b[4] or "").strip()
      if not txt:
        continue
      clean = re.sub(r"\s+", " ", txt)
      if pat and not pat.search(clean):
        continue
      box = [round(x0 / w, 3), round(y0 / h, 3), round(x1 / w, 3), round(y1 / h, 3)]
      matched_blocks.append((box, clean[:140]))
    lines.append(f"\n### Text Blocks ({len(matched_blocks)} matched, showing up to 55):")
    for box, snippet in matched_blocks[:55]:
      lines.append(f"  - `crop={box}`: {snippet}")

    # 2. Colored vector drawings (redlines / revision clouds / colored discipline overlays)
    try:
      drawings = pg.get_drawings() or []
      colored_boxes = []
      for d in drawings:
        col = d.get("color") or d.get("fill")
        if not col or len(col) < 3:
          continue
        r, g, b_c = float(col[0]), float(col[1]), float(col[2])
        # Non-grayscale stroke/fill (redlines, blue/green/orange markups)
        if max(r, g, b_c) - min(r, g, b_c) > 0.25:
          rect = d.get("rect")
          if rect and rect.width > 3 and rect.height > 3:
            box = [
                round(max(0.0, rect.x0 / w), 3),
                round(max(0.0, rect.y0 / h), 3),
                round(min(1.0, rect.x1 / w), 3),
                round(min(1.0, rect.y1 / h), 3),
            ]
            colored_boxes.append((f"rgb({r:.1f},{g:.1f},{b_c:.1f})", box))
      if colored_boxes:
        lines.append(f"\n### Colored Vector Markups / Drawings ({len(colored_boxes)} found, sample):")
        for rgb_s, box in colored_boxes[:20]:
          lines.append(f"  - {rgb_s} at `crop={box}`")
    except Exception:
      pass

    # 3. Embedded PDF tables via PyMuPDF find_tables
    try:
      tabs = pg.find_tables()
      tbl_list = list(getattr(tabs, "tables", []) or [])
      if tbl_list:
        lines.append(f"\n### Detected Vector Tables ({len(tbl_list)}):")
        for ti, tbl in enumerate(tbl_list[:4], 1):
          rows = tbl.extract() or []
          lines.append(f"--- Table {ti} ({len(rows)} rows) ---")
          for ri, row in enumerate(rows[:35], 1):
            cells = [re.sub(r"\s+", " ", str(c or "")).strip()[:50] for c in row]
            lines.append(f"R{ri}: " + " | ".join(cells))
    except Exception:
      pass

    return "\n".join(lines)
  finally:
    doc.close()


IFC_INSPECT_SCRIPT = r"""
import json, sys

path = sys.argv[1]
clearance_m = float(sys.argv[2]) / 1000.0

try:
    import ifcopenshell
    import ifcopenshell.geom
except ImportError as exc:
    print(json.dumps({"error": f"ifcopenshell unavailable: {exc}"}))
    raise SystemExit(0)

model = ifcopenshell.open(path)
settings = ifcopenshell.geom.settings()
settings.set(settings.USE_WORLD_COORDS, True)

STRUCT = {
    "IfcColumn", "IfcBeam", "IfcWall", "IfcWallStandardCase", "IfcSlab",
    "IfcFooting", "IfcRoof", "IfcMember", "IfcPlate", "IfcStair",
    "IfcCovering", "IfcDoor", "IfcWindow", "IfcFurniture",
    "IfcUnitaryEquipment", "IfcElectricDistributionBoard",
    "IfcFireSuppressionTerminal", "IfcBuildingElementProxy",
}
MEP = {
    "IfcPipeSegment", "IfcDuctSegment", "IfcCableCarrierSegment",
    "IfcCableSegment", "IfcDistributionFlowElement", "IfcFlowSegment",
    "IfcFlowTerminal", "IfcFlowController", "IfcEnergyConversionDevice",
    "IfcFlowMovingDevice", "IfcFlowStorageDevice", "IfcDistributionElement",
}

boxes = []
z_bands = {}
counts = {}
subtypes = {}
for elem in model.by_type("IfcProduct"):
    cls = elem.is_a()
    if cls in ("IfcSite", "IfcBuilding", "IfcBuildingStorey", "IfcSpace", "IfcOpeningElement", "IfcGrid"):
        continue
    counts[cls] = counts.get(cls, 0) + 1
    pt = str(getattr(elem, "PredefinedType", None) or "").strip()
    if pt:
        key_pt = f"{cls}[{pt}]"
        subtypes[key_pt] = subtypes.get(key_pt, 0) + 1
    if not getattr(elem, "Representation", None) or len(boxes) >= 800:
        continue
    try:
        shape = ifcopenshell.geom.create_shape(settings, elem)
        verts = shape.geometry.verts
        if not verts or len(verts) < 9:
            continue
        xs, ys, zs = verts[0::3], verts[1::3], verts[2::3]
        bb = (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))
        nm = str(getattr(elem, "Name", None) or getattr(elem, "Tag", None) or elem.GlobalId)[:48]
        grp = "struct" if cls in STRUCT else ("mep" if cls in MEP else cls)
        boxes.append((cls, nm, grp, bb))
        if cls not in z_bands:
            z_bands[cls] = [bb[2], bb[5]]
        else:
            z_bands[cls][0] = min(z_bands[cls][0], bb[2])
            z_bands[cls][1] = max(z_bands[cls][1], bb[5])
    except Exception:
        continue

tol = 0.002 - clearance_m
clashes = []
for i in range(len(boxes)):
    c1, n1, g1, b1 = boxes[i]
    for j in range(i + 1, len(boxes)):
        c2, n2, g2, b2 = boxes[j]
        if not ((g1 == "mep" and g2 == "struct") or (g2 == "mep" and g1 == "struct") or (g1 == "mep" and g2 == "mep")):
            continue
        # For same-class MEP pairs, check solid interpenetration (> 2 mm on all 3 axes)
        # even when clearance_m > 0, plus stacked vertical gap violations when clearance_m > 0.
        if c1 == c2:
            ox = min(b1[3], b2[3]) - max(b1[0], b2[0])
            oy = min(b1[4], b2[4]) - max(b1[1], b2[1])
            oz = min(b1[5], b2[5]) - max(b1[2], b2[2])
            if ox > 0.002 and oy > 0.002 and oz > 0.002:
                clashes.append({
                    "a": f"{c1}({n1})",
                    "b": f"{c2}({n2})",
                    "overlap_m": [round(ox, 4), round(oy, 4), round(oz, 4)],
                    "z_m": [round(max(b1[2], b2[2]), 3), round(min(b1[5], b2[5]), 3)],
                })
            elif clearance_m > 0 and ox > 0.05 and oy > 0.05 and -clearance_m < oz <= 0.002:
                clashes.append({
                    "a": f"{c1}({n1})",
                    "b": f"{c2}({n2})",
                    "overlap_m": [round(ox, 4), round(oy, 4), round(oz, 4)],
                    "z_m": [round(min(b1[5], b2[5]), 3), round(max(b1[2], b2[2]), 3)],
                })
            if len(clashes) >= 40:
                break
            continue
        if not ((g1 == "mep" and g2 == "struct") or (g2 == "mep" and g1 == "struct") or (g1 == "mep" and g2 == "mep")):
            continue
        ox = min(b1[3], b2[3]) - max(b1[0], b2[0])
        if ox <= tol:
            continue
        oy = min(b1[4], b2[4]) - max(b1[1], b2[1])
        if oy <= tol:
            continue
        oz = min(b1[5], b2[5]) - max(b1[2], b2[2])
        if oz <= tol:
            continue
        clashes.append({
            "a": f"{c1}({n1})",
            "b": f"{c2}({n2})",
            "overlap_m": [round(ox, 4), round(oy, 4), round(oz, 4)],
            "z_m": [round(max(b1[2], b2[2]), 3), round(min(b1[5], b2[5]), 3)],
        })
        if len(clashes) >= 40:
            break
    if len(clashes) >= 40:
        break

# Also compute universal BIM vertical clearance summary (lowest MEP soffit vs floor slab,
# and tightest vertical gaps between horizontally overlapping MEP elements)
vert_gaps = []
mep_boxes = [(c, nm, b) for c, nm, g, b in boxes if g == "mep"]
for i in range(len(mep_boxes)):
    c1, n1, b1 = mep_boxes[i]
    for j in range(i + 1, len(mep_boxes)):
        c2, n2, b2 = mep_boxes[j]
        ox = min(b1[3], b2[3]) - max(b1[0], b2[0])
        oy = min(b1[4], b2[4]) - max(b1[1], b2[1])
        if ox <= 0.05 or oy <= 0.05:
            continue
        # Positive gap_z means vertically separated; negative means vertical overlap
        gap_z = max(b1[2] - b2[5], b2[2] - b1[5])
        if -0.02 <= gap_z <= 0.60:
            vert_gaps.append({
                "a": f"{c1}({n1})",
                "b": f"{c2}({n2})",
                "same_class": c1 == c2,
                "gap_z_mm": round(gap_z * 1000.0, 1),
                "xy_overlap_m": [round(ox, 3), round(oy, 3)],
                "z_a": [round(b1[2], 3), round(b1[5], 3)],
                "z_b": [round(b2[2], 3), round(b2[5], 3)],
            })
vert_gaps.sort(key=lambda x: x["gap_z_mm"])

slab_tops = [b[5] for c, _, _, b in boxes if c == "IfcSlab" and b[5] < 1.5]
floor_z = max(slab_tops) if slab_tops else 0.0
mep_z_mins = [b[2] for _, _, b in mep_boxes if b[2] > floor_z + 0.5]
lowest_overhead_mep = round(min(mep_z_mins), 3) if mep_z_mins else None
clear_headroom_m = round(lowest_overhead_mep - floor_z, 3) if lowest_overhead_mep is not None else None

print(json.dumps({
    "schema": model.schema,
    "counts": counts,
    "subtypes": subtypes,
    "geom_checked": len(boxes),
    "z_bands_m": {k: [round(v[0], 3), round(v[1], 3)] for k, v in sorted(z_bands.items())},
    "floor_top_z_m": round(floor_z, 3),
    "lowest_overhead_mep_z_m": lowest_overhead_mep,
    "implied_clear_headroom_m": clear_headroom_m,
    "clash_count": len(clashes),
    "clashes": clashes,
    "tightest_mep_vert_gaps": vert_gaps[:15],
}, ensure_ascii=False))
"""


async def inspect_ifc(
    session: taskbridge.Session,
    path: str,
    clearance_mm: float = 0.0,
) -> str:
  """Runs universal 3D IFC entity, Z-elevation band, and solid/clearance clash inspection."""
  full_path = _resolve(session, path)
  b64 = base64.b64encode(IFC_INSPECT_SCRIPT.encode("utf-8")).decode("ascii")
  payload = json.dumps({"path": full_path, "clearance_mm": float(clearance_mm or 0.0)})
  wrapped = (
      "import base64, json, sys\n"
      "cfg = json.load(sys.stdin)\n"
      "sys.argv = ['ifc_inspect', cfg['path'], str(cfg['clearance_mm'])]\n"
      f"exec(base64.b64decode('{b64}').decode())\n"
  )
  wb64 = base64.b64encode(wrapped.encode("utf-8")).decode("ascii")
  cmd = (
      f"python3 -c 'import base64; exec(base64.b64decode(\"{wb64}\").decode())'"
      f" <<'__PLE_IFC_EOF__'\n{payload}\n__PLE_IFC_EOF__"
  )
  res = await session.exec(cmd, timeout_sec=90)
  if res.get("exit_code") != 0 or not res.get("output"):
    return f"error: inspect_ifc failed ({res.get('exit_code')}): {res.get('output', '')[:500]}"
  raw = res["output"].strip()
  try:
    data = json.loads(raw[raw.find("{") :])
  except ValueError:
    return f"error: unparseable inspect_ifc output: {raw[:500]}"
  if data.get("error"):
    return f"error: {data['error']}"
  lines = [
      f"IFC `{full_path}` | schema={data.get('schema')} | 3D shapes checked={data.get('geom_checked')} | clearance_margin={clearance_mm:.1f}mm",
      f"Cross-Category Clashes / Clearance Violations: **{data.get('clash_count', 0)}**",
  ]
  if data.get("implied_clear_headroom_m") is not None:
    lines.append(
        f"Overhead MEP Clear Headroom: lowest overhead MEP soffit Z=`{data.get('lowest_overhead_mep_z_m')} m`"
        f" above floor top Z=`{data.get('floor_top_z_m')} m` -> **`{data.get('implied_clear_headroom_m')} m` clear height**"
    )
  lines.append("\n### Entity Counts & Z-Elevation Bands (meters):")
  counts = data.get("counts") or {}
  subtypes = data.get("subtypes") or {}
  z_bands = data.get("z_bands_m") or {}
  for cls in sorted(counts):
    zb = z_bands.get(cls)
    zstr = f" | Z=[{zb[0]:.3f}, {zb[1]:.3f}] m" if zb else ""
    pts = [f"{k.split('[',1)[1][:-1]}:{v}" for k, v in sorted(subtypes.items()) if k.startswith(cls + "[")]
    ptstr = f" ({', '.join(pts)})" if pts else ""
    lines.append(f"  - `{cls}`: {counts[cls]}{ptstr}{zstr}")
  clashes = data.get("clashes") or []
  if clashes:
    lines.append("\n### Colliding / Clearance-Violating Pairs (sample up to 25):")
    for c in clashes[:25]:
      lines.append(
          f"  - `{c['a']}` x `{c['b']}` | overlap={c['overlap_m']} m | z={c['z_m']} m"
      )
  vgaps = data.get("tightest_mep_vert_gaps") or []
  if vgaps:
    lines.append("\n### Tightest Vertical Gaps Between Horizontally Overlapping MEP Tiers (<= 600 mm):")
    for vg in vgaps[:15]:
      tag = "same-class" if vg.get("same_class") else "cross-class"
      lines.append(
          f"  - [{tag}] `{vg['a']}` vs `{vg['b']}` | gap_z=`{vg['gap_z_mm']} mm` | z_a={vg['z_a']} z_b={vg['z_b']} | xy_ov={vg['xy_overlap_m']} m"
      )
  return "\n".join(lines)

