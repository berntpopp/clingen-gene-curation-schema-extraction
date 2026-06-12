"""Tests for LLM rule extraction (fake client), the gene-curator adapter, and diff."""

from __future__ import annotations

import json

import pytest

from clingen_sop_extract.config import Settings
from clingen_sop_extract.extraction.adapter import to_gene_curator_config
from clingen_sop_extract.extraction.diff import diff_rule_sets
from clingen_sop_extract.extraction.extractor import _sanity_notes, extract_rules
from clingen_sop_extract.extraction.llm import parse_json_response
from clingen_sop_extract.models import Document, SopRuleSet

VALID_PAYLOAD = {
    "source": {"sop_version": "v12"},
    "classifications": [
        {
            "id": "definitive",
            "name": "Definitive",
            "description": "d",
            "is_supportive": True,
            "point_range": {"min": 12, "max": 18},
        },
    ],
    "score_caps": {"genetic_max": 12, "experimental_max": 6, "total_max": 18},
    "scoring_increments": [0, 0.5, 1.0],
    "evidence_categories": [
        {
            "id": "genetic",
            "name": "Genetic",
            "max_points": 12,
            "children": [
                {
                    "id": "genetic.case_level.variant.null",
                    "name": "Null",
                    "default_points": 1.5,
                    "range": {"min": 0, "max": 3},
                }
            ],
        },
        {"id": "experimental", "name": "Experimental", "max_points": 6},
    ],
}


class FakeClient:
    model = "fake"

    def __init__(self, responses: list[str]) -> None:
        self._responses = responses
        self.calls = 0

    def complete(self, *, system: str, user_text: str, image_paths: list) -> str:
        out = self._responses[min(self.calls, len(self._responses) - 1)]
        self.calls += 1
        return out


def _write_document(settings: Settings, doc: Document) -> None:
    path = settings.document_path("v12")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(doc.model_dump_json(), encoding="utf-8")


def test_parse_json_response_strips_fences() -> None:
    assert parse_json_response('```json\n{"x": 1}\n```') == {"x": 1}
    assert parse_json_response('prose {"y": 2} trailing') == {"y": 2}


def test_extract_rules_validates_and_stamps(settings: Settings, sample_document: Document) -> None:
    _write_document(settings, sample_document)
    client = FakeClient([json.dumps(VALID_PAYLOAD)])
    rs = extract_rules("v12", settings=settings, client=client)
    assert rs.extraction.model == "fake"
    assert rs.extraction.validated is True
    assert rs.source.sha256 == "abc123"  # carried from parsed document
    assert {c.id for c in rs.classifications} == {"definitive"}


def test_extract_rules_retries_on_invalid_then_succeeds(
    settings: Settings, sample_document: Document
) -> None:
    _write_document(settings, sample_document)
    client = FakeClient(["{not valid json", json.dumps(VALID_PAYLOAD)])
    rs = extract_rules("v12", settings=settings, client=client)
    assert client.calls == 2  # first failed, second repaired
    assert rs.score_caps.total_max == 18


def test_sanity_notes_flags_cap_mismatch(sample_rule_set: SopRuleSet) -> None:
    sample_rule_set.score_caps.total_max = 99
    notes = _sanity_notes(sample_rule_set)
    assert any("total_max" in n for n in notes)


def test_adapter_maps_to_gene_curator(sample_rule_set: SopRuleSet) -> None:
    gc = to_gene_curator_config(sample_rule_set)
    assert gc["scoring_configuration"]["engine"] == "clingen_sop_v12"
    assert gc["scoring_configuration"]["parameters"]["max_genetic_score"] == 12
    assert "Definitive" in gc["scoring_configuration"]["verdicts"]
    assert len(gc["schema_hash"]) == 64


def test_diff_reports_point_changes(settings: Settings, sample_rule_set: SopRuleSet) -> None:
    rules_dir = settings.rules_path("v12").parent
    rules_dir.mkdir(parents=True, exist_ok=True)
    settings.rules_path("v12").write_text(sample_rule_set.model_dump_json(), encoding="utf-8")

    v13 = sample_rule_set.model_copy(deep=True)
    v13.source.sop_version = "v13"
    v13.score_caps.genetic_max = 14
    settings.rules_path("v13").parent.mkdir(parents=True, exist_ok=True)
    settings.rules_path("v13").write_text(v13.model_dump_json(), encoding="utf-8")

    report = diff_rule_sets("v12", "v13", settings=settings)
    assert "genetic_max: 12.0 -> 14.0" in report


def test_diff_missing_rules_raises(settings: Settings) -> None:
    with pytest.raises(FileNotFoundError):
        diff_rule_sets("v12", "v13", settings=settings)
