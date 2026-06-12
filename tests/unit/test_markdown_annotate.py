"""Tests for replacing 'picture omitted' placeholders with figure descriptions."""

from __future__ import annotations

from pathlib import Path

from clingen_sop_extract.extraction.describe import annotate_markdown
from clingen_sop_extract.models import Figure

PLACEHOLDER = "**==> picture [469 x 125] intentionally omitted <==**"


def _figs() -> list[Figure]:
    return [
        Figure(id="figure_1_p05", page=5, label="Figure 1", description="The workflow flowchart."),
        Figure(id="figure_3_p30", page=30, label="Figure 3", description="An X-linked pedigree."),
    ]


def test_caption_above_image(tmp_path: Path) -> None:
    md = tmp_path / "sop.md"
    md.write_text(f"## **Figure 1: Gene Curation Workflow**\n\n{PLACEHOLDER}\n", encoding="utf-8")
    n = annotate_markdown(md, _figs())
    assert n == 1
    text = md.read_text(encoding="utf-8")
    assert "intentionally omitted" not in text
    assert "Figure 1 — description (auto-generated):** The workflow flowchart." in text


def test_caption_below_image(tmp_path: Path) -> None:
    # Pedigree case: image placeholder precedes its caption.
    md = tmp_path / "sop.md"
    md.write_text(
        f"See the pedigree below:\n\n{PLACEHOLDER}\n\n**Figure 3: pedigree.** text\n",
        encoding="utf-8",
    )
    n = annotate_markdown(md, _figs())
    assert n == 1
    assert "An X-linked pedigree." in md.read_text(encoding="utf-8")


def test_unmatched_placeholder_left_intact(tmp_path: Path) -> None:
    md = tmp_path / "sop.md"
    md.write_text(f"ClinGen page banner\n\n{PLACEHOLDER}\n", encoding="utf-8")
    assert annotate_markdown(md, _figs()) == 0
    assert "intentionally omitted" in md.read_text(encoding="utf-8")
