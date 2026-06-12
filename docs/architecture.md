# Architecture

## Goal

Turn the ClinGen Gene-Disease Validity SOP — a versioned PDF — into two
machine-readable products, reproducibly and with flexibility across SOP versions:

1. **Curation rules** (`SopRuleSet`): the scoring logic as strict, provenance-rich
   JSON — classifications and thresholds, the genetic + experimental evidence
   category tree with default points / ranges / caps, modifiers, and recuration
   triggers. An adapter emits a config compatible with the sibling `gene-curator`
   app.
2. **A RAG knowledge base**: SQLite (FTS5 + optional vectors) over SOP chunks,
   definitions, tables, and figures, served over MCP for retrieval-augmented
   curation assistance, plus scraped example curations as an eval set.

## Why a hybrid (deterministic + LLM) pipeline

The defining constraint, discovered by inspecting SOP v12: the **scoring
matrices are vector drawings, not selectable text**. Page 42 (the Experimental
Evidence matrix) has 354 vector drawing ops and zero embedded raster images;
`pdftotext` renders those pages blank. A pure text parser silently loses the
exact point values — the most important content.

So the pipeline splits the work by what each tool is good at:

- **Deterministic layer (PyMuPDF + pdfplumber)** — fast, free, reproducible.
  Extracts clean text, real tables, section structure (from the printed Table of
  Contents), and renders matrix **pages to PNG** so vector figures are captured.
  This is the bulk of the work and is fully auditable.
- **LLM layer (vision)** — used *only* where layout understanding is genuinely
  required: reading the rendered matrix images into the strict `SopRuleSet`
  schema. The output is validated against the Pydantic model and cross-checked
  against the deterministically extracted prose values.

This keeps cost and non-determinism confined to one stage, and every extracted
rule carries a page/figure citation back to the source.

## Stages

```
acquire → parse → chunk → extract-rules → build-kb → (serve via MCP)
                                   ↘ gene-curator adapter
scrape-examples (ClinGen API / Playwright) ──────────→ eval set + RAG examples
```

| Stage     | Module                              | Input → Output |
|-----------|-------------------------------------|----------------|
| acquire   | `acquire.py`                        | URL → `raw/sop_<v>.pdf` + `manifest.json` (sha256, retrieved_at) |
| parse     | `parsing/` (`pymupdf_parser`, `sections`, `tables`, `figures`) | PDF → `Document` JSON + markdown + `tables/*.json` + `figures/*.png` |
| describe  | `extraction/describe.py`            | figure images → vision alt-text in `figure_descriptions.json` + `Document` |
| chunk     | `chunking/chunker.py`               | `Document` → `chunks.jsonl` (stable ids, provenance) |
| extract   | `extraction/` (`llm`, `prompts`, `extractor`, `adapter`) | text + matrix images → `rules/sop_<v>.rules.json` + `*.gene_curator.json` |
| build-kb  | `kb/` (`schema`, `builder`, `store`) | chunks + rules + curations → `sop_kb_<v>.sqlite` |
| scrape    | `scraping/` (`clingen_api`, `expand_parser`, `harvest`, `playwright_scraper`) | ClinGen API → `curations/*.json` |
| serve     | `mcp/server.py`                     | knowledge base → MCP tools |

Each stage reads the previous stage's on-disk artifact and writes its own, so
stages run independently and re-run cheaply. Orchestration is in `pipeline.py`;
the Typer CLI is `cli.py` (`clingen-sop ...`).

## The `models/` contract

`clingen_sop_extract/models/` is the shared contract every stage depends on:

- `document.py` — the parse tree (`Document`, `Page`, `Section`, `Block`,
  `Table`, `Figure`, `BBox`).
- `rules.py` — the `SopRuleSet` deliverable (recursive `EvidenceCategory` tree,
  `Classification`, `ScoreCaps`, `Modifier`, `Definition`, `Provenance`).
- `chunk.py` — the RAG `Chunk` retrieval unit.
- `curation.py` — scraped ClinGen `Curation` records.

JSON Schemas are exported to `schemas/` (`clingen-sop export-schemas`) and
committed so the contract — and its evolution — is diffable.

## Key extraction decisions

- **Recursive category tree, not a flat list.** The SOP scoring model is
  inherently hierarchical (genetic → case-level → variant-type; experimental →
  function/models/rescue). A recursive `EvidenceCategory` with `default_points` +
  `range` on leaves and `max_points` (caps) on interior nodes mirrors the SOP and
  maps cleanly onto gene-curator's nested `evidence_categories`.
- **Manual JSON validation, not strict structured output.** The recursive schema
  can't be expressed as a strict structured-output JSON Schema, so the LLM emits
  JSON that we validate with Pydantic (with one self-correction retry on failure).
- **Provenance on every rule.** Each value cites the SOP page, section path, or
  figure, plus a short verbatim quote — making the rule set auditable and the RAG
  answers groundable.
- **Figures are described, not just rendered.** pymupdf4llm leaves "picture
  omitted" placeholders, so the `describe` stage runs the vision model over every
  figure image (workflow diagram, pedigrees, example panels, matrices) to produce
  retrievable alt-text. Descriptions persist in a committed
  `figure_descriptions.json` sidecar (re-applied on re-parse), so they survive
  even when the parse artifacts are regenerated without an API key.
- **`claude-opus-4-8` default model.** Vision-capable, 1M context, no special
  data-retention requirement; overridable via `CLINGEN_SOP_LLM_MODEL`.

## ClinGen example curations

Two complementary sources, by what each exposes:

1. **JSON API** (`/api/validity`) — the listing (each row carries `sop`,
   classification, gene/disease/MOI) plus a server-rendered `expand` fragment
   (the prose evidence summary). No browser needed; fully reproducible.
2. **Playwright** (`scraping/playwright_scraper.py` + the pure mapping in
   `curation_tables.py`) — the per-curation **structured scoring tables** are
   rendered client-side (they are *not* in the `expand` fragment), so a headless
   browser renders the detail page and extracts: the scoring totals from the
   section headings (genetic proband-counted points, total LOD, experimental
   total), the genetic summary matrix, per-proband variant evidence
   (proband/variant/PMID/score), segregation (LOD), case-control, and
   experimental evidence. These map onto `Curation.scores`,
   `genetic_evidence[]`, `experimental_evidence[]`, and labelled
   `raw.structured_tables`. Verified against the example assertion in the brief.

The browser uses bundled Chromium when available and falls back to the system
Chrome channel (`CLINGEN_SOP_PLAYWRIGHT_CHANNEL`). As of the build, SOP12 has no
released curations yet (latest released is SOP11), so the demo harvests recent
curations regardless of SOP; the committed examples under `data/curations/` carry
the full structured scoring extracted via Playwright.

## Compatibility with gene-curator

`extraction/adapter.py` maps `SopRuleSet` → gene-curator's
`scoring_configuration` (`engine`, `parameters`, nested `evidence_categories`,
`verdicts`) + a `field_definitions` skeleton + `schema_hash`. gene-curator is
built on SOP v11; this lets a new SOP version be ingested without hand-authoring
its scoring engine. Where the v12 matrices differ from v11 (e.g. Models & Rescue
share a combined cap of 4 in v12), the rule set reflects v12 and the diff makes
the change explicit.
