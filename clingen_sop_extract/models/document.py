"""Parse-tree models: the structured representation of a parsed SOP PDF.

A ``Document`` is the deterministic, layout-faithful output of the parse stage.
It is intentionally provider-neutral so that any parser backend (PyMuPDF,
Docling, ...) produces the same shape. Downstream stages (chunking, rule
extraction, KB build) consume ``Document`` and never re-read the PDF.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class BBox(BaseModel):
    """A bounding box in PDF points (origin top-left), scoped to one page."""

    page: int = Field(description="1-based page number.")
    x0: float
    y0: float
    x1: float
    y1: float


BlockKind = str  # "heading" | "paragraph" | "list_item" | "caption" | "table" | "figure"


class Block(BaseModel):
    """A contiguous text block on a page (paragraph, heading, list item, caption)."""

    id: str = Field(description="Stable id, e.g. 'p17_b03'.")
    kind: BlockKind
    text: str
    page: int
    level: int | None = Field(default=None, description="Heading level (1..n) when kind=heading.")
    bbox: BBox | None = None


class Table(BaseModel):
    """A table extracted from the PDF, kept both as cells and rendered markdown."""

    id: str = Field(description="Stable id, e.g. 'table_p47_01'.")
    page: int
    caption: str | None = None
    header: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    markdown: str = ""
    bbox: BBox | None = None


class Figure(BaseModel):
    """A figure (raster image or rendered vector region) with its caption.

    The SOP's scoring matrices are vector drawings, so figures are captured by
    rendering the page region to a PNG rather than extracting embedded rasters.
    """

    id: str = Field(description="Stable id, e.g. 'figure_2' or 'figure_p17_01'.")
    page: int
    caption: str | None = None
    label: str | None = Field(default=None, description="e.g. 'Figure 2'.")
    image_path: str | None = Field(
        default=None, description="Path relative to the SOP version dir."
    )
    is_matrix: bool = Field(
        default=False, description="True for scoring matrices (vision targets)."
    )
    description: str | None = Field(
        default=None, description="Vision-generated description of the figure (alt-text for RAG)."
    )
    bbox: BBox | None = None


class Section(BaseModel):
    """A logical section derived from headings / the table of contents."""

    id: str = Field(description="Stable slug, e.g. 'genetic-evidence'.")
    title: str
    level: int = 1
    page_start: int
    page_end: int | None = None
    path: list[str] = Field(default_factory=list, description="Ancestor titles + self.")
    block_ids: list[str] = Field(default_factory=list)


class Page(BaseModel):
    """One PDF page's geometry and concatenated text."""

    number: int
    width: float
    height: float
    text: str = ""


class SourceMeta(BaseModel):
    """Provenance for the source PDF itself."""

    sop_version: str
    url: str | None = None
    sha256: str | None = None
    released: str | None = Field(default=None, description="SOP release date (ISO or as printed).")
    retrieved_at: str | None = Field(default=None, description="ISO timestamp of download.")
    title: str | None = None
    page_count: int | None = None


class Document(BaseModel):
    """The full parsed SOP: pages, sections, blocks, tables, figures + markdown."""

    source: SourceMeta
    parser_backend: str
    pages: list[Page] = Field(default_factory=list)
    sections: list[Section] = Field(default_factory=list)
    blocks: list[Block] = Field(default_factory=list)
    tables: list[Table] = Field(default_factory=list)
    figures: list[Figure] = Field(default_factory=list)
    markdown_path: str | None = None

    def section_for_page(self, page: int) -> Section | None:
        """Return the deepest section whose page range covers ``page``."""
        best: Section | None = None
        for sec in self.sections:
            end = sec.page_end or sec.page_start
            if sec.page_start <= page <= end and (best is None or sec.level >= best.level):
                best = sec
        return best
