"""Turn a file on disk into text and/or page images for the LLM."""
import base64
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber

IMAGE_EXT = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
MIN_TEXT_CHARS = 80      # a PDF page with less text than this is treated as a scan
MAX_VISION_PAGES = 3


@dataclass
class Source:
    path: Path
    text: str = ""                       # native text layer ("" for scans/images)
    images: list[str] = field(default_factory=list)  # data URLs, only when text is unusable

    @property
    def is_scan(self) -> bool:
        return not self.text.strip()


def _data_url(raw: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(raw).decode()}"


def load(path: str | Path) -> Source:
    p = Path(path)
    ext = p.suffix.lower()
    if ext in IMAGE_EXT:
        return Source(p, images=[_data_url(p.read_bytes(), IMAGE_EXT[ext])])
    if ext != ".pdf":
        raise ValueError(f"unsupported file type: {p.name}")

    with pdfplumber.open(p) as pdf:
        texts = [(pg.extract_text() or "") for pg in pdf.pages]
    full = "\n\n".join(texts).strip()
    if len(full) >= MIN_TEXT_CHARS:
        return Source(p, text=full)

    import pymupdf  # scanned PDF: render pages to images for the vision model

    doc = pymupdf.open(p)
    imgs = [_data_url(pg.get_pixmap(matrix=pymupdf.Matrix(1.6, 1.6)).tobytes("jpeg"), "image/jpeg")
            for pg in list(doc)[:MAX_VISION_PAGES]]
    return Source(p, images=imgs)
