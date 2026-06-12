"""Tests for TOC-driven section detection."""

from __future__ import annotations

from clingen_sop_extract.parsing.sections import build_sections, parse_toc

# Title and page number on separate lines, as PyMuPDF emits them; includes a
# concatenation artifact ("289" -> 28) and a figure entry.
TOC_PAGE = """\
ClinGen Gene Curation SOP
2
Table of Contents
BACKGROUND
3
GENETIC EVIDENCE
16
Figure 2: Genetic Evidence Summary Matrix
17
SEGREGATION ANALYSIS
289
APPENDIX A: USEFUL WEBSITES
54
"""


def test_parse_toc_pairs_titles_with_pages_and_sanitizes() -> None:
    entries = parse_toc([TOC_PAGE], page_count=71)
    by_title = {t: (p, lvl) for t, p, lvl in entries}
    assert by_title["BACKGROUND"] == (3, 1)
    assert by_title["GENETIC EVIDENCE"] == (16, 1)
    # "289" sanitized to 28 (fits within 71 pages)
    assert by_title["SEGREGATION ANALYSIS"][0] == 28
    # Figure entry detected as level 2
    assert by_title["Figure 2: Genetic Evidence Summary Matrix"][1] == 2
    # Appendix is level 1
    assert by_title["APPENDIX A: USEFUL WEBSITES"][1] == 1


def test_build_sections_drops_figures_and_orders_pages() -> None:
    entries = parse_toc([TOC_PAGE], page_count=71)
    sections = build_sections(entries, page_count=71)
    titles = [s.title for s in sections]
    assert "Figure 2: Genetic Evidence Summary Matrix" not in titles  # figures dropped
    assert titles[0] == "BACKGROUND"
    genetic = next(s for s in sections if s.title == "GENETIC EVIDENCE")
    # GENETIC EVIDENCE (16) runs until the page before SEGREGATION ANALYSIS (28).
    assert genetic.page_start == 16
    assert genetic.page_end == 27
