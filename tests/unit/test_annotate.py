"""Tests for chunk annotation: biomedical entities + rule cross-links."""

from __future__ import annotations

from clingen_sop_extract.kb.annotate import extract_entities, link_rules
from clingen_sop_extract.models import SopRuleSet


def test_extract_entities_finds_biomedical_ids() -> None:
    text = (
        "Reported in PMID: 26166480 and PMID 29851191; phenotype HP:0001250, "
        "disease MONDO:0044970, OMIM:123456, gene HGNC:21022."
    )
    found = dict(extract_entities(text))
    assert found["PMID"] in {"26166480", "29851191"}
    types = {t for t, _ in extract_entities(text)}
    assert {"PMID", "HPO", "MONDO", "OMIM", "HGNC"} <= types
    vals = {v for _, v in extract_entities(text)}
    assert "HP:0001250" in vals and "MONDO:0044970" in vals


def test_extract_entities_dedupes() -> None:
    pairs = extract_entities("PMID: 12345678 ... again PMID:12345678")
    assert pairs.count(("PMID", "12345678")) == 1


def test_link_rules_to_classification_and_category(sample_rule_set: SopRuleSet) -> None:
    text = "A Definitive classification needs a de novo null variant with segregation."
    links = link_rules(text, sample_rule_set)
    targets = {(t, i) for t, i, _ in links}
    assert ("classification", "definitive") in targets
    assert ("category", "genetic.case_level.variant.null") in targets


def test_link_rules_no_false_positive_on_lowercase_verdict(sample_rule_set: SopRuleSet) -> None:
    # "limited" lowercase (common word) must not link to the Limited verdict.
    links = link_rules("there is limited evidence here", sample_rule_set)
    assert ("classification", "limited") not in {(t, i) for t, i, _ in links}
