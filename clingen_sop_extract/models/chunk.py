"""RAG chunk model: the retrieval unit served by the knowledge base / MCP.

Chunks are derived from a ``Document``. Each carries enough provenance to cite
the exact SOP location it came from, so any retrieved answer can be grounded.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

ChunkKind = str  # "prose" | "definition" | "table" | "figure" | "heading" | "list"


class Chunk(BaseModel):
    """A self-contained, citable unit of SOP content for retrieval."""

    id: str = Field(description="Stable id, e.g. 'v12:genetic-evidence:0007'.")
    sop_version: str
    kind: ChunkKind = "prose"
    title: str | None = Field(default=None, description="Nearest heading / section title.")
    text: str = Field(description="The retrievable text (table->markdown, figure->caption+notes).")
    section_path: list[str] = Field(default_factory=list)
    page_start: int
    page_end: int | None = None
    table_id: str | None = None
    figure_id: str | None = None
    image_path: str | None = None
    token_estimate: int = 0
    citation: str = Field(default="", description="Human-readable citation string.")

    def to_fts_row(self) -> dict[str, str]:
        """Flatten to the columns the FTS index expects."""
        return {
            "chunk_id": self.id,
            "title": self.title or "",
            "section_path": " > ".join(self.section_path),
            "text": self.text,
        }
