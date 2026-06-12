"""Figure detection and rendering.

The SOP's scoring matrices are *vector* drawings, not embedded rasters, so the
robust capture is to render the page to a PNG. Figures are located by their
printed caption lines (``Figure N. ...`` / ``Table N: ...`` at the start of a
line, not inline cross-references), and by pages dense with vector drawings.
Matrix figures are flagged so the rule-extraction stage can feed them to a
vision model. The cover and Table-of-Contents pages are skipped.
"""

from __future__ import annotations

import re
from pathlib import Path

import fitz

from clingen_sop_extract.models import BBox, Figure

# Caption line: starts a line, "Figure 2." / "Table 1:" followed by a real title.
_CAPTION_RE = re.compile(
    r"^\s*(?P<kind>Figure|Table)\s+(?P<num>\d+)\s*[.:]\s+(?P<title>[A-Z][^\n]{2,120})",
    re.MULTILINE,
)
_VECTOR_DENSITY_THRESHOLD = 60  # pages with more vector drawings are figure pages
_SKIP_PAGES = 2  # cover + table of contents
_RUNNING_HEADER = "ClinGen Gene Curation SOP"


def _is_matrix(label: str, caption: str) -> bool:
    text = f"{label} {caption}".lower()
    return "matrix" in text or label.lower() in {"figure 2", "figure 6", "figure 8"}


def detect_and_render(doc: fitz.Document, *, figures_dir: Path, dpi: int = 200) -> list[Figure]:
    """Detect figures and render their pages to PNGs under ``figures_dir``."""
    figures_dir.mkdir(parents=True, exist_ok=True)
    figures: list[Figure] = []
    rendered: dict[int, str] = {}
    captioned_pages: set[int] = set()

    def render_page(pno: int) -> str:
        if pno not in rendered:
            pix = doc[pno - 1].get_pixmap(dpi=dpi)
            rel = f"page_{pno:02d}.png"
            (figures_dir / rel).write_bytes(pix.tobytes("png"))
            rendered[pno] = rel
        return rendered[pno]

    # Pass 1: caption-anchored figures (one per (label, page)).
    seen: set[tuple[str, int]] = set()
    for pno in range(_SKIP_PAGES + 1, doc.page_count + 1):
        text = doc[pno - 1].get_text("text")
        for m in _CAPTION_RE.finditer(text):
            label = f"{m.group('kind').title()} {m.group('num')}"
            if (label, pno) in seen:
                continue
            seen.add((label, pno))
            caption = " ".join(m.group("title").split())
            captioned_pages.add(pno)
            figures.append(
                Figure(
                    id=f"{label.lower().replace(' ', '_')}_p{pno:02d}",
                    page=pno,
                    label=label,
                    caption=caption,
                    image_path=render_page(pno),
                    is_matrix=_is_matrix(label, caption),
                )
            )

    # Pass 2: caption-less dense-vector pages (matrices that embed their caption).
    captured = set(captioned_pages)
    for pno in range(_SKIP_PAGES + 1, doc.page_count + 1):
        if pno in captured:
            continue
        try:
            drawings = doc[pno - 1].get_drawings()
        except Exception:
            drawings = []
        if len(drawings) >= _VECTOR_DENSITY_THRESHOLD:
            rect = doc[pno - 1].rect
            captured.add(pno)
            figures.append(
                Figure(
                    id=f"figure_p{pno:02d}_dense",
                    page=pno,
                    image_path=render_page(pno),
                    is_matrix=True,
                    bbox=BBox(page=pno, x0=rect.x0, y0=rect.y0, x1=rect.x1, y1=rect.y1),
                )
            )

    # Pass 3: remaining pages carrying content raster images (worked examples,
    # appendix pedigrees, GCI screenshots) so every figure gets rendered + described.
    for pno in range(_SKIP_PAGES + 1, doc.page_count + 1):
        if pno in captured:
            continue
        try:
            has_image = bool(doc[pno - 1].get_images())
        except Exception:
            has_image = False
        if has_image:
            page_caption = _page_caption(doc[pno - 1].get_text("text"))
            figures.append(
                Figure(
                    id=f"figure_p{pno:02d}_img",
                    page=pno,
                    caption=page_caption,
                    image_path=render_page(pno),
                    is_matrix=False,
                )
            )
    return figures


def _page_caption(text: str) -> str | None:
    """Best-effort caption for a content-image page: the nearest heading-like line."""
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not line or line == _RUNNING_HEADER or line.isdigit():
            continue
        low = line.lower()
        is_example = any(k in low for k in ("example", "pedigree", "appendix"))
        is_short_heading = len(line) <= 70 and (line.rstrip().endswith(":") or line.istitle())
        if is_example or is_short_heading:
            return line.rstrip(":").strip()
    return None
