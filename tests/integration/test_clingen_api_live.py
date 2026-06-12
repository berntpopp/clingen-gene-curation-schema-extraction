"""Live integration tests against ClinGen's public API (network required).

Run with: `make test-integration` (or `pytest -m integration`).
"""

from __future__ import annotations

import pytest

from clingen_sop_extract.scraping.clingen_api import ClinGenClient

pytestmark = pytest.mark.integration


def test_live_listing_returns_rows() -> None:
    client = ClinGenClient()
    rows = list(client.iter_rows(max_rows=5))
    client.close()
    assert len(rows) == 5
    assert all("perm_id" in r and "sop" in r for r in rows)


def test_live_expand_has_evidence_summary() -> None:
    from clingen_sop_extract.scraping.expand_parser import evidence_summary

    client = ClinGenClient()
    rows = list(client.iter_rows(max_rows=1))
    html = client.fetch_expand_html(rows[0]["perm_id"])
    client.close()
    assert evidence_summary(html) is not None


def test_live_playwright_extracts_structured_tables() -> None:
    """Render a curation page and confirm structured scoring tables are extracted.

    Requires the `playwright` extra and a browser (bundled Chromium or system Chrome).
    """
    pytest.importorskip("playwright")
    from clingen_sop_extract.scraping.curation_tables import map_curation_tables
    from clingen_sop_extract.scraping.playwright_scraper import scrape_curation_html

    url = (
        "https://search.clinicalgenome.org/kb/gene-validity/"
        "CGGV:assertion_f3506b96-62af-41c1-a194-19b1e88d1cdd-2024-11-06T170000.000Z"
    )
    rendered = scrape_curation_html(url)
    scores, genetic, experimental, structured = map_curation_tables(
        rendered["headings"], rendered["tables"]
    )
    assert genetic, "expected per-proband genetic evidence rows"
    assert experimental, "expected experimental evidence rows"
    assert scores.experimental_total is not None
    assert any(t["label"] == "case_level_variant" for t in structured)
