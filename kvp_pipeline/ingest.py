"""Load an uploaded PDF: page images for the vision model + the scanner's OCR text layer (hint only)."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import pymupdf

MAX_LONG_SIDE_PX = 2000      # enough for small print on ID cards; keeps each image well under API limits
JPEG_QUALITY = 90


@dataclass
class Page:
    number: int              # 1-based
    jpeg: bytes
    width_px: int
    height_px: int
    text_layer: str


@dataclass
class Upload:
    path: Path
    sha256: str
    size_bytes: int
    producer: str | None
    pages: list[Page]


def load_pdf(path: str | Path) -> Upload:
    path = Path(path)
    return load_pdf_bytes(path.read_bytes(), path)


def load_pdf_bytes(data: bytes, name: str | Path = "upload.pdf") -> Upload:
    path = Path(name)
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:
        raise ValueError(f"not a readable PDF: {e}") from e
    if doc.page_count == 0:
        raise ValueError("the PDF has no pages")
    pages = []
    for i, page in enumerate(doc):
        zoom = MAX_LONG_SIDE_PX / max(page.rect.width, page.rect.height)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csRGB, alpha=False)
        pages.append(Page(number=i + 1, jpeg=pix.tobytes("jpeg", jpg_quality=JPEG_QUALITY),
                          width_px=pix.width, height_px=pix.height, text_layer=page.get_text("text").strip()))
    producer = (doc.metadata or {}).get("producer")
    doc.close()
    return Upload(path=path, sha256=hashlib.sha256(data).hexdigest(), size_bytes=len(data),
                  producer=producer, pages=pages)
