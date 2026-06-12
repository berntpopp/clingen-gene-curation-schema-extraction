"""Adapt a :class:`SopRuleSet` to the sibling ``gene-curator`` app's config shape.

gene-curator stores curation methodology as a row with ``scoring_configuration``,
``field_definitions``, and ``ui_configuration`` JSON. This maps our extracted,
provenance-rich rule set onto that ``scoring_configuration`` (the load-bearing
part) plus a ``field_definitions`` skeleton, so a new SOP version can be ingested
by gene-curator without hand-authoring its scoring engine.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from clingen_sop_extract.models import EvidenceCategory, SopRuleSet


def _leaf_name(category_id: str) -> str:
    return category_id.split(".")[-1]


def _category_to_gc(cat: EvidenceCategory) -> dict[str, Any]:
    node: dict[str, Any] = {"id": cat.id, "name": _leaf_name(cat.id), "label": cat.name}
    if cat.max_points is not None:
        node["max_score"] = cat.max_points
    if cat.default_points is not None:
        node["default_points"] = cat.default_points
    if cat.range is not None:
        node["range"] = [cat.range.min, cat.range.max]
    if cat.applies_to_moi:
        node["applies_to_moi"] = cat.applies_to_moi
    if cat.modifiers:
        node["modifiers"] = [
            {
                "id": m.id,
                "label": m.label,
                "kind": m.kind,
                "points": m.points,
                "range": [m.points_range.min, m.points_range.max] if m.points_range else None,
                "condition": m.condition,
            }
            for m in cat.modifiers
        ]
    if cat.children:
        node["subcategories"] = [_category_to_gc(c) for c in cat.children]
    return node


def _verdicts(rule_set: SopRuleSet) -> dict[str, Any]:
    verdicts: dict[str, Any] = {}
    for c in rule_set.classifications:
        conditions: list[dict[str, Any]] = []
        if c.point_range is not None:
            conditions.append({"score_range": [c.point_range.min, c.point_range.max]})
        for crit in c.additional_criteria:
            conditions.append({"criterion": crit})
        verdicts[c.name] = {
            "id": c.id,
            "is_supportive": c.is_supportive,
            "description": c.description,
            "conditions": conditions,
        }
    return verdicts


def to_gene_curator_config(rule_set: SopRuleSet) -> dict[str, Any]:
    """Build a gene-curator ``curation_schemas``-shaped dict from the rule set."""
    version = rule_set.source.sop_version
    caps = rule_set.score_caps

    scoring_configuration = {
        "engine": f"clingen_sop_{version}",
        "version": rule_set.schema_version,
        "parameters": {
            "max_genetic_score": caps.genetic_max,
            "max_experimental_score": caps.experimental_max,
            "max_total_score": caps.total_max,
            "max_per_proband": caps.per_proband_max,
            "max_segregation": caps.segregation_max,
            "max_case_control": caps.case_control_max,
            "scoring_increments": rule_set.scoring_increments,
        },
        "evidence_categories": [_category_to_gc(c) for c in rule_set.evidence_categories],
        "verdicts": _verdicts(rule_set),
        "global_modifiers": [
            {"id": m.id, "label": m.label, "kind": m.kind, "condition": m.condition}
            for m in rule_set.global_modifiers
        ],
    }

    field_definitions = {
        "categories": [
            {"id": c.id, "name": _leaf_name(c.id), "label": c.name, "type": "evidence_group"}
            for c in rule_set.all_categories()
            if c.default_points is not None or c.range is not None
        ],
        "glossary": [{"term": d.term, "definition": d.definition} for d in rule_set.glossary],
    }

    config: dict[str, Any] = {
        "name": f"ClinGen Gene-Disease Validity SOP {version}",
        "version": version,
        "based_on": "clingen_gene_disease_validity_sop",
        "source": rule_set.source.model_dump(exclude_none=True),
        "scoring_configuration": scoring_configuration,
        "field_definitions": field_definitions,
        "ui_configuration": {
            "tabs": [
                "Summary",
                "Genetic Evidence",
                "Experimental Evidence",
                "Contradictory Evidence",
            ]
        },
    }
    blob = json.dumps(config, sort_keys=True, ensure_ascii=False).encode("utf-8")
    config["schema_hash"] = hashlib.sha256(blob).hexdigest()
    return config
