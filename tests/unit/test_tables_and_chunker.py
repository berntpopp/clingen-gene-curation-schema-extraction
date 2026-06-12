"""Tests for table markdown rendering and chunking."""

from __future__ import annotations

from clingen_sop_extract.chunking.chunker import Chunker, _classify_prose
from clingen_sop_extract.models import Document
from clingen_sop_extract.parsing.tables import _to_markdown


def test_to_markdown_pads_ragged_rows() -> None:
    md = _to_markdown(["A", "B"], [["1", "2"], ["3"]])
    lines = md.splitlines()
    assert lines[0] == "| A | B |"
    assert lines[1] == "| --- | --- |"
    assert lines[-1] == "| 3 |  |"  # short row padded


def test_to_markdown_empty() -> None:
    assert _to_markdown([], []) == ""


def test_classify_prose_detects_definition() -> None:
    assert _classify_prose("Proband: an affected individual") == "definition"
    assert _classify_prose("This is ordinary prose text.") == "prose"


def test_chunker_produces_prose_table_and_figure_chunks(sample_document: Document) -> None:
    chunks = Chunker().chunk(sample_document)
    kinds = {c.kind for c in chunks}
    assert "table" in kinds
    assert "figure" in kinds
    # The figure chunk points at the matrix image and carries a citation.
    fig = next(c for c in chunks if c.kind == "figure")
    assert fig.image_path == "page_01.png"
    assert "Figure 2" in (fig.title or "")
    assert fig.citation.startswith("ClinGen Gene Curation SOP v12")
    # Every chunk has a stable version-prefixed id.
    assert all(c.id.startswith("v12:") for c in chunks)
