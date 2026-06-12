"""Tests for vision figure description (fake client) + sidecar persistence + chunking."""

from __future__ import annotations

import json

from clingen_sop_extract.chunking.chunker import Chunker
from clingen_sop_extract.config import Settings
from clingen_sop_extract.extraction.describe import apply_sidecar, describe_figures, load_sidecar
from clingen_sop_extract.models import Document


class FakeVisionClient:
    model = "fake"

    def complete(self, *, system: str, user_text: str, image_paths: list) -> str:
        return (
            "A flowchart describing the curation workflow from precuration to final classification."
        )


def _seed(settings: Settings, doc: Document) -> None:
    settings.document_path("v12").parent.mkdir(parents=True, exist_ok=True)
    settings.document_path("v12").write_text(doc.model_dump_json(), encoding="utf-8")
    figdir = settings.figures_dir("v12")
    figdir.mkdir(parents=True, exist_ok=True)
    for fig in doc.figures:
        if fig.image_path:
            (figdir / fig.image_path).write_bytes(b"\x89PNG\r\n")  # placeholder bytes


def test_describe_figures_writes_descriptions_and_sidecar(
    settings: Settings, sample_document: Document
) -> None:
    _seed(settings, sample_document)
    descs = describe_figures("v12", settings=settings, client=FakeVisionClient())
    assert descs  # at least the one matrix figure
    fid = sample_document.figures[0].id
    assert "workflow" in descs[fid]

    # Persisted to the committed sidecar
    sidecar = load_sidecar("v12", settings=settings)
    assert sidecar == descs
    assert settings.figure_descriptions_path("v12").exists()

    # Persisted into document.json
    doc2 = Document.model_validate_json(settings.document_path("v12").read_text())
    assert doc2.figures[0].description is not None


def test_apply_sidecar_merges_into_fresh_document(
    settings: Settings, sample_document: Document
) -> None:
    settings.figure_descriptions_path("v12").parent.mkdir(parents=True, exist_ok=True)
    fid = sample_document.figures[0].id
    settings.figure_descriptions_path("v12").write_text(
        json.dumps({fid: "Reapplied description."}), encoding="utf-8"
    )
    # Fresh document (no descriptions) -> apply sidecar
    assert sample_document.figures[0].description is None
    n = apply_sidecar(sample_document, "v12", settings=settings)
    assert n == 1
    assert sample_document.figures[0].description == "Reapplied description."


def test_figure_chunk_includes_description(sample_document: Document) -> None:
    sample_document.figures[0].description = "Detailed vision description of the matrix."
    chunks = Chunker().chunk(sample_document)
    fig_chunk = next(c for c in chunks if c.kind == "figure")
    assert "Detailed vision description of the matrix." in fig_chunk.text
