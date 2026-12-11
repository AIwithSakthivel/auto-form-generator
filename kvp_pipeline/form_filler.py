"""
form_filler: reportlab overlay merged into the original template PDF (instruction file S3 - never annotations).

Input is the render plan from mapping.render_plan(): every anchor's printed string / mark with its geometry
(PDF points, top-left origin) and the font size that fits. Output: print-ready PDF bytes.
"""
from __future__ import annotations

import hashlib
import io
from pathlib import Path

import pymupdf
from reportlab.lib.colors import black, white
from reportlab.pdfgen import canvas

from .form_render import FONT, text_width

REPO = Path(__file__).resolve().parent.parent
BAR_H = 1.5            # filled underline bar height (pt), as in the existing app


class TemplateMismatch(RuntimeError):
    pass


def _draw_centered(c, text, x0, x1, base_y, size):
    w = text_width(text, size)
    c.setFont(FONT, size)
    c.drawString(x0 + max(0.0, (x1 - x0 - w) / 2), base_y, text)


def _draw_aligned(c, text, geom, H, size):
    """Single line on a field's baseline: right-aligned when the anchor says so (text written up to a printed stub
    such as "20"), otherwise centred (ontology render_policy.text_align)."""
    x0, _, x1, _ = geom["rect"]
    base = H - geom["baseline"]
    c.setFont(FONT, size)
    if geom.get("align") == "right":
        c.drawRightString(x1 - 1, base, text)
    else:
        _draw_centered(c, text, x0, x1, base, size)


def _draw_comb(c, H, chars: str, geom: dict, size: float):
    cells = geom["cells"]
    start = len(cells) - len(chars) if geom.get("align") == "right" else 0
    base = H - geom["baseline"]
    for i, ch in enumerate(chars):
        x0, y0, x1, y1 = cells[start + i]
        if geom.get("clear_guide"):
            c.setFillColor(white)
            c.rect(x0 + 0.4, H - y1 + 0.4, (x1 - x0) - 0.8, (y1 - y0) - 0.8, stroke=0, fill=1)
            c.setFillColor(black)
        if ch.strip():
            _draw_centered(c, ch, x0, x1, base, size)


def _bar_under(c, H, r):
    x0, _, x1, y1 = r
    c.rect(x0, H - y1 - BAR_H - 0.3, x1 - x0, BAR_H, stroke=0, fill=1)


def _tick(c, H, r):
    x0, y0, x1, y1 = r
    w, h = x1 - x0, y1 - y0
    c.setLineWidth(1.1)
    p = c.beginPath()
    p.moveTo(x0 + 0.2 * w, H - (y0 + 0.55 * h))
    p.lineTo(x0 + 0.42 * w, H - (y0 + 0.8 * h))
    p.lineTo(x0 + 0.85 * w, H - (y0 + 0.2 * h))
    c.drawPath(p, stroke=1, fill=0)


def _draw_item(c, H, item: dict, warnings: list):
    kind, geom, render = item["kind"], item["geom"], item.get("render") or {}
    if kind in ("checkbox", "mark", "mask"):
        if item.get("format_y") != "marked":
            return
        if kind == "mask":
            x0, y0, x1, y1 = geom["rect"]
            c.setFillColor(white)
            c.rect(x0, H - y1, x1 - x0, y1 - y0, stroke=0, fill=1)
            c.setFillColor(black)
            return
        mark = item.get("mark") or {}
        if mark.get("style") in ("underline_bar", "underline"):
            _bar_under(c, H, mark["at"])
        elif mark.get("style") == "ellipse":
            x0, y0, x1, y1 = geom["rect"]
            c.ellipse(x0, H - y1, x1, H - y0, stroke=1, fill=0)
        else:
            _tick(c, H, geom["rect"])
        return

    val = item.get("format_y")
    if not val:
        return
    if render.get("fits") is False:
        warnings.append(f"{item['anchor']}: does not fit - printed at minimum size")
    size = render.get("font_size", 9)

    if kind == "comb_flow":
        for line, g in zip(val, geom):
            if line:
                _draw_comb(c, H, line, g, size)
    elif kind == "text_flow":
        for line, g in zip(val, geom):
            if line:
                _draw_aligned(c, line, g, H, size)
    elif kind == "text" and geom.get("align") == "right":
        _draw_aligned(c, val, geom, H, size)
    elif kind == "comb" and render.get("mode") == "one_char_per_cell":
        _draw_comb(c, H, val, geom, size)
    elif kind in ("comb", "text"):          # continuous text (also comb overflow) - centred on the field's baseline
        x0, y0, x1, y1 = geom["rect"]
        if kind == "comb":
            # comb overflow: blank a band behind the text so the box dividers don't cross the characters
            w = text_width(val, size)
            cx = (x0 + x1) / 2
            c.setFillColor(white)
            c.rect(max(x0, cx - w / 2 - 2), H - y1 + 0.5, min(w + 4, x1 - x0), (y1 - y0) - 1.0, stroke=0, fill=1)
            c.setFillColor(black)
        _draw_centered(c, val, x0, x1, H - geom["baseline"], size)
    elif kind == "multiline":
        x0, y0, x1, _ = geom["rect"]
        lh = size * 1.2
        y = H - y0 - size
        for line in render.get("lines") or [val]:
            _draw_centered(c, line, x0, x1, y, size)
            y -= lh
    elif kind == "image":
        path = Path(val)
        if path.exists():
            x0, y0, x1, y1 = geom["rect"]
            c.drawImage(str(path), x0, H - y1, x1 - x0, y1 - y0, preserveAspectRatio=True, anchor="sw", mask="auto")


def fill_pdf(definition: dict, render_plan: list[dict]) -> tuple[bytes, list[str]]:
    tpl_path = REPO / definition["template"]["path"]
    tpl_bytes = tpl_path.read_bytes()
    if hashlib.sha256(tpl_bytes).hexdigest() != definition["template"]["sha256"]:
        raise TemplateMismatch(f"{tpl_path.name} does not match the definition's template sha256 - rebuild the definition")
    doc = pymupdf.open(stream=tpl_bytes, filetype="pdf")
    sizes = [(p.rect.width, p.rect.height) for p in doc]

    buf, warnings = io.BytesIO(), []
    c = canvas.Canvas(buf, pagesize=sizes[0])
    c.setFillColor(black)
    c.setStrokeColor(black)
    by_page: dict[int, list] = {}
    for item in render_plan:
        by_page.setdefault(item["page"], []).append(item)
    for i, (W, H) in enumerate(sizes):
        c.setPageSize((W, H))
        c.setFillColor(black)
        for item in by_page.get(i, []):
            _draw_item(c, H, item, warnings)
        c.showPage()
    c.save()

    overlay = pymupdf.open(stream=buf.getvalue(), filetype="pdf")
    for i, page in enumerate(doc):
        page.show_pdf_page(page.rect, overlay, i)        # merged as page content (Form XObject), not annotations
    out = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    overlay.close()
    return out, warnings
