# clingen-sop-extract

Reproducible pipeline that turns the **ClinGen Gene-Disease Validity Standard
Operating Procedure** (a versioned PDF) into machine-readable artifacts:

- **`SopRuleSet` JSON** — the curation scoring logic as data: classifications and
  their thresholds, genetic + experimental evidence categories with default
  points / ranges / caps, modifiers, and recuration triggers. Every rule cites
  the SOP page, section, and figure it came from. An adapter emits a config
  compatible with the sibling [`gene-curator`](../gene-curator) app.
- **A RAG knowledge base** — a SQLite store of SOP chunks, definitions, tables,
  and figures (FTS5 + optional vectors) served over **MCP** for retrieval-augmented
  curation assistance.
- **Example curations** — gene-validity assertions from ClinGen's public API
  (listing + evidence summary) enriched with **Playwright-extracted structured
  scoring tables** (per-proband variants, segregation, experimental evidence, and
  the scoring totals) — a validation/eval set and worked RAG examples.

It is built to absorb **new SOP versions**: drop in the next PDF, re-run the
pipeline, get a new versioned rule set plus a diff against the prior one.

> Research-use tooling for decision support. It is **not** a clinical
> decision-maker and does not replace expert-panel judgement.

## Why a hybrid pipeline

The SOP's scoring matrices (Figures 2, 6, 8, and the Final Matrix) are embedded
**images**, not selectable text — a pure text parser misses the numbers. So the
pipeline is deliberately layered:

1. **Deterministic extraction** (PyMuPDF + pdfplumber) pulls clean text, real
   tables, and figure images with page/bbox provenance — fast, free, reproducible.
2. **LLM structured extraction** reads the prose *and the matrix images* (vision)
   to populate the strict `SopRuleSet` schema, which is then validated and
   cross-checked against the deterministically extracted values.

This keeps the bulk of the work deterministic and auditable, and uses the LLM
only where layout understanding is genuinely required.

## Pipeline stages

```
acquire → parse → chunk → extract-rules → build-kb → (serve via MCP)
                                   ↘ gene-curator adapter
scrape-examples (ClinGen API / Playwright) ─────────────→ validation set + RAG examples
```

| Stage          | Input                    | Output                                              |
|----------------|--------------------------|-----------------------------------------------------|
| `parse`        | `sop_<v>.pdf`            | `Document` JSON, markdown, `tables/*.json`, `figures/*.png` |
| `describe`     | figure images (vision)   | figure alt-text in `figure_descriptions.json` + `Document` |
| `chunk`        | `Document`               | `chunks.jsonl` (stable IDs + provenance)            |
| `extract`      | text + matrix images     | `rules/sop_<v>.rules.json` (`SopRuleSet`)           |
| `build-kb`     | chunks + tables + rules  | `sop_kb.sqlite` (FTS5, rule/entity annotations)     |
| `scrape`       | ClinGen API + Playwright | `curations/*.json` (structured scoring tables)      |

## Quickstart

```bash
make install                 # uv sync --all-extras --group dev
make schemas                 # export JSON Schemas to schemas/
make parse VERSION=v12       # PDF -> document/markdown/tables/figures
make describe VERSION=v12    # vision alt-text for figures (needs ANTHROPIC_API_KEY)
make chunk VERSION=v12       # -> chunks.jsonl
make extract VERSION=v12     # LLM rule extraction (needs ANTHROPIC_API_KEY)
make build-kb VERSION=v12    # -> SQLite knowledge base
make scrape PLAYWRIGHT=1     # example curations + structured scoring tables
make mcp-serve               # serve the KB over MCP (stdio)
```

`make pipeline VERSION=v12` runs parse → chunk → extract → build-kb end to end.

## Adding a new SOP version

```bash
clingen-sop acquire --version v13 --url <pdf-url>
clingen-sop pipeline --version v13
clingen-sop diff --from v12 --to v13      # what changed in the rules
```

See `docs/evolving-sops.md` for the versioning and diff strategy, and
`docs/architecture.md` for the full design rationale.

## Development

`uv`, `ruff`, `mypy --strict`, `pytest`, `pre-commit`. Run `make ci-local`
before any commit. Modules are capped at 600 lines (`make lint-loc`). See
`AGENTS.md`.
