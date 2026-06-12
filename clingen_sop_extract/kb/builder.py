"""Build the SQLite RAG knowledge base from pipeline artifacts.

Loads chunks, figures, tables, the extracted rule set, and any scraped curations
into a single SQLite file with FTS5 indexes. Idempotent: the DB is rebuilt from
scratch each run so it always reflects the current artifacts.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from clingen_sop_extract.config import Settings, get_settings
from clingen_sop_extract.kb.schema import DDL, SCHEMA_VERSION
from clingen_sop_extract.logging_config import get_logger
from clingen_sop_extract.models import Chunk, Document, EvidenceCategory, Provenance, SopRuleSet

logger = get_logger(__name__)


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(DDL)
    return conn


def _load_chunks(version: str, settings: Settings) -> list[Chunk]:
    path = settings.chunks_path(version)
    if not path.exists():
        return []
    return [
        Chunk.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _insert_chunks(conn: sqlite3.Connection, chunks: list[Chunk]) -> None:
    for ch in chunks:
        conn.execute(
            "INSERT OR REPLACE INTO chunks (id, sop_version, kind, title, text, section_path, "
            "page_start, page_end, table_id, figure_id, image_path, citation) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                ch.id,
                ch.sop_version,
                ch.kind,
                ch.title,
                ch.text,
                " > ".join(ch.section_path),
                ch.page_start,
                ch.page_end,
                ch.table_id,
                ch.figure_id,
                ch.image_path,
                ch.citation,
            ),
        )
        conn.execute(
            "INSERT INTO chunks_fts (chunk_id, title, section_path, text) VALUES (?,?,?,?)",
            (ch.id, ch.title or "", " > ".join(ch.section_path), ch.text),
        )


def _insert_document(conn: sqlite3.Connection, doc: Document) -> None:
    v = doc.source.sop_version
    for fig in doc.figures:
        conn.execute(
            "INSERT OR REPLACE INTO figures (id, sop_version, label, caption, page, is_matrix, image_path) "
            "VALUES (?,?,?,?,?,?,?)",
            (fig.id, v, fig.label, fig.caption, fig.page, int(fig.is_matrix), fig.image_path),
        )
    for tbl in doc.tables:
        conn.execute(
            "INSERT OR REPLACE INTO sop_tables (id, sop_version, caption, page, markdown) VALUES (?,?,?,?,?)",
            (tbl.id, v, tbl.caption, tbl.page, tbl.markdown),
        )


def _insert_rules(conn: sqlite3.Connection, rs: SopRuleSet) -> None:
    v = rs.source.sop_version
    for c in rs.classifications:
        conn.execute(
            "INSERT OR REPLACE INTO classifications (id, sop_version, name, description, is_supportive, "
            "range_min, range_max, additional_criteria, citation) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                c.id,
                v,
                c.name,
                c.description,
                int(c.is_supportive),
                c.point_range.min if c.point_range else None,
                c.point_range.max if c.point_range else None,
                json.dumps(c.additional_criteria),
                _prov_citation(v, c.provenance),
            ),
        )

    def insert_category(cat: EvidenceCategory, parent_id: str | None) -> None:
        conn.execute(
            "INSERT OR REPLACE INTO evidence_categories (id, sop_version, name, parent_id, default_points, "
            "range_min, range_max, max_points, applies_to_moi, citation, json) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                cat.id,
                v,
                cat.name,
                parent_id,
                cat.default_points,
                cat.range.min if cat.range else None,
                cat.range.max if cat.range else None,
                cat.max_points,
                json.dumps(cat.applies_to_moi),
                _prov_citation(v, cat.provenance),
                json.dumps(cat.model_dump(mode="json", exclude={"children"})),
            ),
        )
        for child in cat.children:
            insert_category(child, cat.id)

    for top in rs.evidence_categories:
        insert_category(top, None)

    for d in rs.glossary:
        conn.execute(
            "INSERT OR REPLACE INTO glossary (term, sop_version, definition, citation) VALUES (?,?,?,?)",
            (d.term, v, d.definition, _prov_citation(v, d.provenance)),
        )


def _prov_citation(version: str, prov: Provenance) -> str:
    bits = [f"SOP {version}"]
    if prov.section_path:
        bits.append(" > ".join(prov.section_path))
    if prov.figure_label:
        bits.append(prov.figure_label)
    if prov.page:
        bits.append(f"p.{prov.page}")
    return ", ".join(bits)


def _insert_curations(conn: sqlite3.Connection, settings: Settings) -> int:
    cur_dir = settings.curations_dir()
    if not cur_dir.exists():
        return 0
    count = 0
    for fp in sorted(cur_dir.glob("*.json")):
        data = json.loads(fp.read_text(encoding="utf-8"))
        conn.execute(
            "INSERT OR REPLACE INTO curations (perm_id, gene_symbol, hgnc_id, disease_name, mondo, moi, "
            "sop, classification, expert_panel, evidence_summary, url, json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                data.get("perm_id"),
                data.get("gene_symbol"),
                data.get("hgnc_id"),
                data.get("disease_name"),
                data.get("mondo"),
                data.get("moi"),
                data.get("sop"),
                data.get("classification"),
                data.get("expert_panel"),
                data.get("evidence_summary"),
                data.get("url"),
                json.dumps(data),
            ),
        )
        conn.execute(
            "INSERT INTO curations_fts (perm_id, gene_symbol, disease_name, evidence_summary) VALUES (?,?,?,?)",
            (
                data.get("perm_id"),
                data.get("gene_symbol") or "",
                data.get("disease_name") or "",
                data.get("evidence_summary") or "",
            ),
        )
        count += 1
    return count


def build_kb(version: str, *, settings: Settings | None = None) -> Path:
    """Build (or rebuild) the SQLite knowledge base for ``version``; return its path."""
    settings = settings or get_settings()
    db_path = settings.kb_path(version)
    if db_path.exists():
        db_path.unlink()

    conn = _connect(db_path)
    try:
        chunks = _load_chunks(version, settings)
        _insert_chunks(conn, chunks)

        doc_path = settings.document_path(version)
        if doc_path.exists():
            _insert_document(
                conn, Document.model_validate_json(doc_path.read_text(encoding="utf-8"))
            )

        rules_path = settings.rules_path(version)
        rs: SopRuleSet | None = None
        n_cat = 0
        if rules_path.exists():
            rs = SopRuleSet.model_validate_json(rules_path.read_text(encoding="utf-8"))
            _insert_rules(conn, rs)
            n_cat = len(rs.all_categories())

        n_links, n_entities = _annotate_chunks(conn, chunks, rs)
        n_cur = _insert_curations(conn, settings)

        for k, val in {
            "schema_version": str(SCHEMA_VERSION),
            "sop_version": version,
            "built_at": datetime.now(UTC).isoformat(),
            "chunks": str(len(chunks)),
            "categories": str(n_cat),
            "curations": str(n_cur),
            "rule_links": str(n_links),
            "entities": str(n_entities),
        }.items():
            conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?,?)", (k, val))
        conn.commit()
    finally:
        conn.close()

    logger.info(
        "kb_built",
        version=version,
        path=str(db_path),
        chunks=len(chunks),
        curations=n_cur,
        rule_links=n_links,
        entities=n_entities,
    )
    return db_path


def _annotate_chunks(
    conn: sqlite3.Connection, chunks: list[Chunk], rs: SopRuleSet | None
) -> tuple[int, int]:
    """Link chunks to rules and tag biomedical entities; return (n_links, n_entities)."""
    from clingen_sop_extract.kb.annotate import annotate_chunk

    n_links = n_entities = 0
    for ch in chunks:
        entities, links = annotate_chunk(ch, rs)
        for etype, val in entities:
            conn.execute(
                "INSERT INTO chunk_entities (chunk_id, entity_type, entity_value) VALUES (?,?,?)",
                (ch.id, etype, val),
            )
            n_entities += 1
        for ttype, tid, method in links:
            conn.execute(
                "INSERT INTO chunk_rule_links (chunk_id, target_type, target_id, method) "
                "VALUES (?,?,?,?)",
                (ch.id, ttype, tid, method),
            )
            n_links += 1
    return n_links, n_entities
