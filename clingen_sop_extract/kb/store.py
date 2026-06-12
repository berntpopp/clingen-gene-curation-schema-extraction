"""Read-only query interface over the SQLite knowledge base.

Used by the MCP server and by tests. Returns plain dicts with a ``citation`` on
every row so retrieved content can be grounded back to the SOP.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")


def _fts_query(text: str) -> str:
    """Turn free text into a safe FTS5 MATCH expression (AND of quoted tokens)."""
    tokens = _TOKEN_RE.findall(text)
    return " AND ".join(f'"{t}"' for t in tokens) if tokens else '""'


class KnowledgeBase:
    """A read-only handle on a built knowledge base."""

    def __init__(self, db_path: Path) -> None:
        if not db_path.exists():
            raise FileNotFoundError(f"No knowledge base at {db_path}; run `build-kb` first.")
        self.db_path = db_path
        self._conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        self._conn.row_factory = sqlite3.Row

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> KnowledgeBase:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def meta(self) -> dict[str, str]:
        rows = self._conn.execute("SELECT key, value FROM meta").fetchall()
        return {r["key"]: r["value"] for r in rows}

    def search(
        self, query: str, *, kind: str | None = None, limit: int = 8
    ) -> list[dict[str, Any]]:
        """Full-text search SOP chunks; ranked by BM25. Optionally filter by chunk kind."""
        sql = (
            "SELECT c.id, c.kind, c.title, c.text, c.section_path, c.page_start, c.page_end, "
            "c.figure_id, c.table_id, c.image_path, c.citation, bm25(chunks_fts) AS score "
            "FROM chunks_fts f JOIN chunks c ON c.id = f.chunk_id "
            "WHERE chunks_fts MATCH ?"
        )
        params: list[Any] = [_fts_query(query)]
        if kind:
            sql += " AND c.kind = ?"
            params.append(kind)
        sql += " ORDER BY score LIMIT ?"
        params.append(limit)
        results = [dict(r) for r in self._conn.execute(sql, params).fetchall()]
        for r in results:
            ann = self.annotations(r["id"])
            r["rule_links"] = ann["rule_links"]
            r["entities"] = ann["entities"]
        return results

    def annotations(self, chunk_id: str) -> dict[str, Any]:
        """Return the rule links and biomedical entities annotated on a chunk."""
        links = [
            dict(r)
            for r in self._conn.execute(
                "SELECT target_type, target_id, method FROM chunk_rule_links WHERE chunk_id = ?",
                (chunk_id,),
            ).fetchall()
        ]
        entities = [
            dict(r)
            for r in self._conn.execute(
                "SELECT entity_type, entity_value FROM chunk_entities WHERE chunk_id = ?",
                (chunk_id,),
            ).fetchall()
        ]
        return {"rule_links": links, "entities": entities}

    def text_for_rule(self, target_id: str, *, limit: int = 10) -> list[dict[str, Any]]:
        """Reverse lookup: SOP chunks annotated as discussing a given rule/classification id."""
        rows = self._conn.execute(
            "SELECT c.id, c.kind, c.title, c.citation, substr(c.text,1,400) AS excerpt, l.method "
            "FROM chunk_rule_links l JOIN chunks c ON c.id = l.chunk_id "
            "WHERE l.target_id = ? ORDER BY c.page_start LIMIT ?",
            (target_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def classifications(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT id, name, description, is_supportive, range_min, range_max, additional_criteria, citation "
            "FROM classifications ORDER BY is_supportive DESC, range_max DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def scoring_rule(self, query: str, *, limit: int = 10) -> list[dict[str, Any]]:
        """Find evidence categories by id substring or name keywords."""
        like = f"%{query}%"
        rows = self._conn.execute(
            "SELECT id, name, parent_id, default_points, range_min, range_max, max_points, "
            "applies_to_moi, citation FROM evidence_categories "
            "WHERE id LIKE ? OR name LIKE ? ORDER BY id LIMIT ?",
            (like, like, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def all_categories(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT id, name, parent_id, default_points, range_min, range_max, max_points, citation "
            "FROM evidence_categories ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]

    def definitions(self, query: str | None = None, *, limit: int = 20) -> list[dict[str, Any]]:
        if query:
            rows = self._conn.execute(
                "SELECT term, definition, citation FROM glossary WHERE term LIKE ? OR definition LIKE ? LIMIT ?",
                (f"%{query}%", f"%{query}%", limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT term, definition, citation FROM glossary LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def search_curations(
        self, query: str, *, sop: str | None = None, limit: int = 10
    ) -> list[dict[str, Any]]:
        sql = (
            "SELECT c.perm_id, c.gene_symbol, c.disease_name, c.moi, c.sop, c.classification, "
            "c.expert_panel, c.url, bm25(curations_fts) AS score "
            "FROM curations_fts f JOIN curations c ON c.perm_id = f.perm_id WHERE curations_fts MATCH ?"
        )
        params: list[Any] = [_fts_query(query)]
        if sop:
            sql += " AND c.sop = ?"
            params.append(sop)
        sql += " ORDER BY score LIMIT ?"
        params.append(limit)
        return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def get_curation(self, perm_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT json FROM curations WHERE perm_id = ?", (perm_id,)
        ).fetchone()
        import json as _json

        return _json.loads(row["json"]) if row else None
