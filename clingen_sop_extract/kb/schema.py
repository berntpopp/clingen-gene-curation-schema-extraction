"""SQLite schema (DDL) for the RAG knowledge base.

Kept inline (not a packaged ``.sql`` file) so it ships with the wheel without
package-data configuration. FTS5 virtual tables provide full-text search over
SOP chunks and scraped curations; structured tables hold the extracted rules so
the MCP layer can answer precise scoring questions.
"""

from __future__ import annotations

SCHEMA_VERSION = 1

DDL = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS chunks (
    id           TEXT PRIMARY KEY,
    sop_version  TEXT NOT NULL,
    kind         TEXT NOT NULL,
    title        TEXT,
    text         TEXT NOT NULL,
    section_path TEXT,
    page_start   INTEGER,
    page_end     INTEGER,
    table_id     TEXT,
    figure_id    TEXT,
    image_path   TEXT,
    citation     TEXT
);
CREATE INDEX IF NOT EXISTS idx_chunks_version ON chunks(sop_version);
CREATE INDEX IF NOT EXISTS idx_chunks_kind ON chunks(kind);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    chunk_id UNINDEXED,
    title,
    section_path,
    text,
    tokenize = 'porter unicode61'
);

CREATE TABLE IF NOT EXISTS figures (
    id          TEXT PRIMARY KEY,
    sop_version TEXT NOT NULL,
    label       TEXT,
    caption     TEXT,
    page        INTEGER,
    is_matrix   INTEGER DEFAULT 0,
    image_path  TEXT
);

CREATE TABLE IF NOT EXISTS sop_tables (
    id          TEXT PRIMARY KEY,
    sop_version TEXT NOT NULL,
    caption     TEXT,
    page        INTEGER,
    markdown    TEXT
);

CREATE TABLE IF NOT EXISTS classifications (
    id                   TEXT,
    sop_version          TEXT NOT NULL,
    name                 TEXT,
    description          TEXT,
    is_supportive        INTEGER,
    range_min            REAL,
    range_max            REAL,
    additional_criteria  TEXT,
    citation             TEXT,
    PRIMARY KEY (sop_version, id)
);

CREATE TABLE IF NOT EXISTS evidence_categories (
    id             TEXT,
    sop_version    TEXT NOT NULL,
    name           TEXT,
    parent_id      TEXT,
    default_points REAL,
    range_min      REAL,
    range_max      REAL,
    max_points     REAL,
    applies_to_moi TEXT,
    citation       TEXT,
    json           TEXT,
    PRIMARY KEY (sop_version, id)
);
CREATE INDEX IF NOT EXISTS idx_categories_parent ON evidence_categories(sop_version, parent_id);

CREATE TABLE IF NOT EXISTS glossary (
    term        TEXT,
    sop_version TEXT NOT NULL,
    definition  TEXT,
    citation    TEXT,
    PRIMARY KEY (sop_version, term)
);

CREATE TABLE IF NOT EXISTS curations (
    perm_id          TEXT PRIMARY KEY,
    gene_symbol      TEXT,
    hgnc_id          TEXT,
    disease_name     TEXT,
    mondo            TEXT,
    moi              TEXT,
    sop              TEXT,
    classification   TEXT,
    expert_panel     TEXT,
    evidence_summary TEXT,
    url              TEXT,
    json             TEXT
);
CREATE INDEX IF NOT EXISTS idx_curations_sop ON curations(sop);
CREATE INDEX IF NOT EXISTS idx_curations_gene ON curations(gene_symbol);

CREATE VIRTUAL TABLE IF NOT EXISTS curations_fts USING fts5(
    perm_id UNINDEXED,
    gene_symbol,
    disease_name,
    evidence_summary,
    tokenize = 'porter unicode61'
);
"""
