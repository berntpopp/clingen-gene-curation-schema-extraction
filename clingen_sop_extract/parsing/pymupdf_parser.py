"""PyMuPDF parser: PDF -> :class:`Document` (blocks, sections, tables, figures).

Text blocks come from PyMuPDF's layout dictionary (with font sizes for heading
detection); markdown comes from ``pymupdf4llm``; tables from pdfplumber; figures
from rendered page regions. Sections are driven by the printed Table of Contents.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import fitz
import pymupdf4llm

from clingen_sop_extract.logging_config import get_logger
from clingen_sop_extract.models import BBox, Block, Document, Page, Section, SourceMeta
from clingen_sop_extract.parsing.figures import detect_and_render
from clingen_sop_extract.parsing.sections import build_sections, parse_toc
from clingen_sop_extract.parsing.tables import extract_tables

logger = get_logger(__name__)

_HEADING_SIZE_DELTA = 1.5  # pts above body font to call a block a heading
_RUNNING_HEADER = "ClinGen Gene Curation SOP"


def _round_size(size: float) -> float:
    return round(size * 2) / 2


class PyMuPDFParser:
    """Default parser backend."""

    def __init__(self, *, figure_dpi: int = 200) -> None:
        self.figure_dpi = figure_dpi

    def parse(self, pdf_path: Path, source: SourceMeta, *, figures_dir: Path) -> Document:
        doc = fitz.open(str(pdf_path))
        try:
            pages = self._pages(doc)
            body_size = self._body_font_size(doc)
            blocks = self._blocks(doc, body_size)
            figures = detect_and_render(doc, figures_dir=figures_dir, dpi=self.figure_dpi)
        finally:
            doc.close()

        pages_text = [p.text for p in pages]
        toc = parse_toc(pages_text, page_count=len(pages))
        sections = build_sections(toc, page_count=len(pages))
        self._assign_blocks_to_sections(blocks, sections)

        tables = extract_tables(pdf_path)

        source = source.model_copy(update={"page_count": len(pages)})
        logger.info(
            "parsed_sop",
            pages=len(pages),
            sections=len(sections),
            blocks=len(blocks),
            tables=len(tables),
            figures=len(figures),
        )
        return Document(
            source=source,
            parser_backend="pymupdf",
            pages=pages,
            sections=sections,
            blocks=blocks,
            tables=tables,
            figures=figures,
        )

    # ---- markdown -----------------------------------------------------------
    def write_markdown(self, pdf_path: Path, out_path: Path) -> None:
        """Render the whole PDF to markdown via pymupdf4llm."""
        md = pymupdf4llm.to_markdown(str(pdf_path), table_strategy="lines")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")

    # ---- internals ----------------------------------------------------------
    def _pages(self, doc: fitz.Document) -> list[Page]:
        pages: list[Page] = []
        for pno in range(doc.page_count):
            page = doc[pno]
            rect = page.rect
            pages.append(
                Page(
                    number=pno + 1,
                    width=rect.width,
                    height=rect.height,
                    text=page.get_text("text"),
                )
            )
        return pages

    def _body_font_size(self, doc: fitz.Document) -> float:
        sizes: Counter[float] = Counter()
        for pno in range(doc.page_count):
            data = doc[pno].get_text("dict")
            for block in data.get("blocks", []):
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        text = span.get("text", "").strip()
                        if text:
                            sizes[_round_size(span.get("size", 0.0))] += len(text)
        return sizes.most_common(1)[0][0] if sizes else 11.0

    def _blocks(self, doc: fitz.Document, body_size: float) -> list[Block]:
        blocks: list[Block] = []
        for pno in range(doc.page_count):
            data = doc[pno].get_text("dict")
            for bi, block in enumerate(data.get("blocks", [])):
                if "lines" not in block:
                    continue
                text, max_size, is_bold = self._block_text(block)
                text = text.strip()
                if not text or text == _RUNNING_HEADER or text.isdigit():
                    continue
                kind, level = self._classify(text, max_size, body_size, is_bold=is_bold)
                x0, y0, x1, y1 = block.get("bbox", (0, 0, 0, 0))
                blocks.append(
                    Block(
                        id=f"p{pno + 1:02d}_b{bi:02d}",
                        kind=kind,
                        text=text,
                        page=pno + 1,
                        level=level,
                        bbox=BBox(page=pno + 1, x0=x0, y0=y0, x1=x1, y1=y1),
                    )
                )
        return blocks

    @staticmethod
    def _block_text(block: dict[str, Any]) -> tuple[str, float, bool]:
        parts: list[str] = []
        max_size = 0.0
        bold = False
        for line in block.get("lines", []):
            line_parts: list[str] = []
            for span in line.get("spans", []):
                line_parts.append(span.get("text", ""))
                max_size = max(max_size, span.get("size", 0.0))
                if span.get("flags", 0) & 16:  # bold flag
                    bold = True
            parts.append("".join(line_parts))
        return "\n".join(parts), max_size, bold

    @staticmethod
    def _classify(
        text: str, max_size: float, body_size: float, *, is_bold: bool
    ) -> tuple[str, int | None]:
        first = text.splitlines()[0].strip()
        is_short = len(first) <= 70
        is_upper = first.upper() == first and any(c.isalpha() for c in first)
        if max_size >= body_size + _HEADING_SIZE_DELTA and is_short:
            return "heading", 1 if is_upper else 2
        if is_upper and is_short and (is_bold or len(first) <= 50):
            return "heading", 1
        if first.startswith(("●", "•", "○", "▪", "-", "*")) or first[:2].strip().endswith("."):
            return "list_item", None
        if first.lower().startswith(("figure", "table")) and is_short:
            return "caption", None
        return "paragraph", None

    @staticmethod
    def _assign_blocks_to_sections(blocks: list[Block], sections: list[Section]) -> None:
        for blk in blocks:
            best: Section | None = None
            for sec in sections:
                end = sec.page_end or sec.page_start
                if sec.page_start <= blk.page <= end and (best is None or sec.level >= best.level):
                    best = sec
            if best is not None:
                best.block_ids.append(blk.id)
