"""Tests for the ClinGen scraper (mocked HTTP) and the expand parser."""

from __future__ import annotations

import json

import httpx

from clingen_sop_extract.config import Settings
from clingen_sop_extract.scraping.clingen_api import ClinGenClient
from clingen_sop_extract.scraping.expand_parser import evidence_summary, parse_expand

EXPAND_HTML = """
<div class="row">
  <div class="col-md-2">Evidence Summary:</div>
  <div class="col-md-10 border-left"><p><em>THOC2</em> was first reported in 2015.</p></div>
</div>
<div class="row">
  <div class="col-md-2">Mode of Inheritance:</div>
  <div class="col-md-10">X-linked</div>
</div>
"""

LISTING = {
    "total": 2,
    "rows": [
        {
            "symbol": "AARS2",
            "hgnc_id": "HGNC:21022",
            "disease_name": "mitochondrial disease  ",
            "mondo": "MONDO:0044970",
            "moi": "AR",
            "sop": "SOP8",
            "classification": "Definitive",
            "ep": "Mito GCEP",
            "affiliate_id": "40027",
            "animal_model_only": 0,
            "perm_id": "CGGV:assertion_aars2",
            "report_id": "rep-aars2",
            "released": "04/18/2022",
        },
        {
            "symbol": "THOC2",
            "disease_name": "X-linked NDD",
            "moi": "XL",
            "sop": "SOP11",
            "classification": "Definitive",
            "perm_id": "CGGV:assertion_thoc2",
            "animal_model_only": 0,
        },
    ],
}


def _mock_client(settings: Settings) -> ClinGenClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/validity":
            return httpx.Response(200, json=LISTING)
        if request.url.path.startswith("/api/validity/expand/"):
            return httpx.Response(200, text=EXPAND_HTML)
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    http = httpx.Client(transport=transport, base_url=settings.clingen_base_url)
    return ClinGenClient(settings=settings, client=http)


def test_parse_expand_extracts_labels() -> None:
    parsed = parse_expand(EXPAND_HTML)
    assert "Evidence Summary" in parsed
    assert parsed["Mode of Inheritance"] == "X-linked"
    assert "THOC2 was first reported" in (evidence_summary(EXPAND_HTML) or "")


def test_list_curations_maps_rows(settings: Settings) -> None:
    client = _mock_client(settings)
    curations = client.list_curations(limit=5)
    assert len(curations) == 2
    aars2 = curations[0]
    assert aars2.gene_symbol == "AARS2"
    assert aars2.disease_name == "mitochondrial disease"  # trimmed
    assert aars2.url.endswith("CGGV:assertion_aars2")
    assert aars2.animal_model_only is False
    client.close()


def test_list_curations_filters_by_sop(settings: Settings) -> None:
    client = _mock_client(settings)
    sop11 = client.list_curations(sop="SOP11", limit=5)
    assert [c.gene_symbol for c in sop11] == ["THOC2"]
    client.close()


def test_fetch_expand_html(settings: Settings) -> None:
    client = _mock_client(settings)
    html = client.fetch_expand_html("CGGV:assertion_thoc2")
    assert "Evidence Summary" in html
    client.close()


def test_harvest_writes_files(settings: Settings) -> None:
    from clingen_sop_extract.scraping.harvest import harvest_curations

    client = _mock_client(settings)
    n = harvest_curations(sop=None, limit=2, with_detail=True, settings=settings, client=client)
    assert n == 2
    files = list(settings.curations_dir().glob("*.json"))
    assert len(files) == 2
    data = json.loads(files[0].read_text(encoding="utf-8"))
    assert data["evidence_summary"]  # populated from expand
