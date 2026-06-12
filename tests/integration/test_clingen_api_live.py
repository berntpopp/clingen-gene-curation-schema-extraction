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
