"""Tests for building and querying the SQLite knowledge base."""

from __future__ import annotations

import json

from clingen_sop_extract.chunking.chunker import Chunker
from clingen_sop_extract.config import Settings
from clingen_sop_extract.kb.builder import build_kb
from clingen_sop_extract.kb.store import KnowledgeBase
from clingen_sop_extract.models import Document, SopRuleSet


def _seed_artifacts(settings: Settings, doc: Document, rs: SopRuleSet) -> None:
    settings.document_path("v12").parent.mkdir(parents=True, exist_ok=True)
    settings.document_path("v12").write_text(doc.model_dump_json(), encoding="utf-8")

    chunks = Chunker().chunk(doc)
    cp = settings.chunks_path("v12")
    cp.parent.mkdir(parents=True, exist_ok=True)
    with cp.open("w", encoding="utf-8") as fh:
        for ch in chunks:
            fh.write(ch.model_dump_json() + "\n")

    settings.rules_path("v12").parent.mkdir(parents=True, exist_ok=True)
    settings.rules_path("v12").write_text(rs.model_dump_json(), encoding="utf-8")

    cur_dir = settings.curations_dir()
    cur_dir.mkdir(parents=True, exist_ok=True)
    (cur_dir / "demo.json").write_text(
        json.dumps(
            {
                "perm_id": "CGGV:assertion_demo",
                "gene_symbol": "ABCA3",
                "disease_name": "interstitial lung disease",
                "moi": "AR",
                "sop": "SOP10",
                "classification": "Definitive",
                "evidence_summary": "ABCA3 dysfunction summary.",
                "url": "http://example/abca3",
            }
        ),
        encoding="utf-8",
    )


def test_build_kb_and_query(
    settings: Settings, sample_document: Document, sample_rule_set: SopRuleSet
) -> None:
    _seed_artifacts(settings, sample_document, sample_rule_set)
    db = build_kb("v12", settings=settings)
    assert db.exists()

    with KnowledgeBase(db) as kb:
        meta = kb.meta()
        assert meta["sop_version"] == "v12"
        assert int(meta["curations"]) == 1

        # FTS over SOP chunks; results carry annotation fields
        hits = kb.search("null variant points")
        assert hits and hits[0]["citation"].startswith("ClinGen Gene Curation SOP v12")
        assert "rule_links" in hits[0] and "entities" in hits[0]

        # Annotation surface exists and is wired
        assert "rule_links" in meta and "entities" in meta
        ann = kb.annotations(hits[0]["id"])
        assert set(ann) == {"rule_links", "entities"}
        assert isinstance(kb.text_for_rule("definitive"), list)

        # Structured classifications
        names = {c["name"] for c in kb.classifications()}
        assert {"Definitive", "Limited"} <= names

        # Scoring rule lookup by keyword
        rules = kb.scoring_rule("null")
        assert any(r["default_points"] == 1.5 for r in rules)

        # Curation FTS
        cur = kb.search_curations("ABCA3")
        assert cur and cur[0]["gene_symbol"] == "ABCA3"
        full = kb.get_curation("CGGV:assertion_demo")
        assert full is not None and full["moi"] == "AR"
