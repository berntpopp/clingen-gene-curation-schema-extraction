"""Tests for JSON Schema export and model round-tripping."""

from __future__ import annotations

import json
from pathlib import Path

from clingen_sop_extract.models import SopRuleSet
from clingen_sop_extract.schema_export import export_schemas


def test_export_schemas_writes_files(tmp_path: Path) -> None:
    paths = export_schemas(tmp_path)
    names = {p.name for p in paths}
    assert "sop_rule_set.schema.json" in names
    schema = json.loads((tmp_path / "sop_rule_set.schema.json").read_text(encoding="utf-8"))
    assert schema["$schema"].startswith("https://json-schema.org/")
    assert schema["title"] == "sop_rule_set"


def test_rule_set_round_trip(sample_rule_set: SopRuleSet) -> None:
    blob = sample_rule_set.model_dump_json()
    restored = SopRuleSet.model_validate_json(blob)
    assert restored.score_caps.genetic_max == 12
    assert [c.id for c in restored.all_categories()] == [
        "genetic",
        "genetic.case_level.variant.null",
        "experimental",
    ]
    assert restored.category_by_id("genetic.case_level.variant.null").default_points == 1.5
