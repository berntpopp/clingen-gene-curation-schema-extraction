"""Annotate SOP chunks: cross-link full text to rules and tag biomedical entities.

This is what makes the RAG "annotated" beyond plain provenance — a retrieved
prose chunk carries (a) the evidence categories / classifications / glossary
terms it discusses, and (b) the biomedical identifiers it mentions. Pure and
offline-testable; the KB builder persists the output into link/entity tables.
"""

from __future__ import annotations

import re

from clingen_sop_extract.models import Chunk, SopRuleSet

# Biomedical identifier patterns (the IDs that actually appear in the SOP/curations).
# Each entry: entity_type -> (regex capturing the numeric id, canonical id prefix).
_ENTITY_PATTERNS: dict[str, tuple[re.Pattern[str], str]] = {
    "PMID": (re.compile(r"\bPMID:?\s*(\d{4,9})\b", re.IGNORECASE), ""),
    "HPO": (re.compile(r"\bHP:(\d{7})\b"), "HP:"),
    "MONDO": (re.compile(r"\bMONDO:(\d{7})\b"), "MONDO:"),
    "OMIM": (re.compile(r"\bOMIM:?\s*(\d{6})\b", re.IGNORECASE), "OMIM:"),
    "HGNC": (re.compile(r"\bHGNC:(\d+)\b"), "HGNC:"),
}

# Keyword map: id-substring -> distinctive phrases that signal that evidence
# category in prose. Matched by id substring so it generalises across versions.
_CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "segregation": ["segregation", "lod score", "lod"],
    "case_control": ["case-control", "case control"],
    "variant.null": [
        "null variant",
        "predicted or proven null",
        "loss of function",
        "nonsense",
        "frameshift",
        "canonical splice",
    ],
    "variant.other": ["missense", "other variant type", "in-frame"],
    "function.biochemical": ["biochemical function"],
    "function.protein_interaction": ["protein interaction"],
    "function.expression": ["expression"],
    "functional_alteration": ["functional alteration", "patient cells"],
    "models": ["model organism", "animal model", "cell culture model", "knockout", "knockdown"],
    "rescue": ["rescue"],
    "case_level": ["case-level", "proband", "de novo"],
}


def extract_entities(text: str) -> list[tuple[str, str]]:
    """Return unique ``(entity_type, value)`` biomedical IDs found in ``text``."""
    found: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for etype, (pat, prefix) in _ENTITY_PATTERNS.items():
        for m in pat.finditer(text):
            key = (etype, f"{prefix}{m.group(1)}")
            if key not in seen:
                seen.add(key)
                found.append(key)
    return found


def _word_present(needle: str, haystack_lower: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", haystack_lower) is not None


def link_rules(text: str, rule_set: SopRuleSet) -> list[tuple[str, str, str]]:
    """Return ``(target_type, target_id, method)`` links from ``text`` to rules.

    target_type is ``classification`` | ``category`` | ``glossary``.
    """
    links: list[tuple[str, str, str]] = []
    low = text.lower()

    # Classifications: match the proper-noun name case-sensitively to avoid
    # false positives on common words ("strong evidence" != the Strong verdict).
    for c in rule_set.classifications:
        if re.search(rf"(?<!\w){re.escape(c.name)}(?!\w)", text):
            links.append(("classification", c.id, "name"))

    # Evidence categories: keyword map keyed by id substring.
    for cat in rule_set.all_categories():
        for id_sub, keywords in _CATEGORY_KEYWORDS.items():
            if id_sub in cat.id and any(_word_present(k, low) for k in keywords):
                links.append(("category", cat.id, "keyword"))
                break

    # Glossary terms.
    for term in rule_set.glossary:
        if _word_present(term.term.lower(), low):
            links.append(("glossary", term.term, "term"))

    return links


def annotate_chunk(
    chunk: Chunk, rule_set: SopRuleSet | None
) -> tuple[list[tuple[str, str]], list[tuple[str, str, str]]]:
    """Return ``(entities, rule_links)`` for one chunk."""
    entities = extract_entities(chunk.text)
    rule_links = link_rules(chunk.text, rule_set) if rule_set else []
    return entities, rule_links
