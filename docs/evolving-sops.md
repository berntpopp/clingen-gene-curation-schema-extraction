# Handling evolving SOPs

ClinGen revises the Gene-Disease Validity SOP periodically (v12 was released
February 2026, with a change-tracking document in the supporting materials). The
pipeline is built so a new version is a drop-in, not a rewrite.

## Adding a new version

```bash
# 1. Acquire the new PDF (records URL + sha256 in a manifest)
clingen-sop acquire --version v13 --url https://clinicalgenome.org/.../version_13.pdf

# 2. Run the full pipeline (parse → chunk → extract → build-kb)
clingen-sop pipeline --version v13          # needs ANTHROPIC_API_KEY for `extract`

# 3. See exactly what changed in the rules
clingen-sop diff --from v12 --to v13
```

Everything is **version-scoped on disk** under `data/sop/<version>/`, and every
artifact records the source `sha256`, so versions never collide and each rule set
is traceable to an exact PDF.

## What makes it robust to layout changes

- **Section detection reads the printed Table of Contents**, pairing title lines
  with page-number lines and sanitising stray digits. It does not depend on fixed
  page numbers or fragile font heuristics, so it survives re-pagination.
- **Figures are found by caption pattern and vector-density**, then rendered to
  PNG — so a moved or restyled matrix is still captured for the vision step.
- **The LLM extraction targets a stable schema**, not fixed cell positions. If the
  matrix gains a row or changes a value, the extractor picks it up and the diff
  surfaces it.
- **The parser backend is pluggable** (`CLINGEN_SOP_PARSER_BACKEND`); a
  higher-fidelity backend (e.g. Docling) can be added behind the same `Parser`
  protocol without touching downstream stages.

## The diff is the review surface

`clingen-sop diff --from <a> --to <b>` compares two extracted rule sets across:

- **score caps** (genetic/experimental/total/per-proband/segregation/case-control),
- **classifications** (added/removed/changed point bands),
- **evidence categories** (added/removed, and changes to default points, ranges,
  or caps), keyed by stable dotted id.

This turns "what changed between SOP versions" into a reviewable, mechanical
report rather than a manual re-read. Pair it with the change-tracking document
ClinGen ships to confirm the extraction captured every intended change.

## Reproducibility

- `acquire` is idempotent and hashes the PDF; the manifest pins the source.
- `parse`, `chunk`, and `build-kb` are fully deterministic.
- `extract` is the only model-backed stage; its output records the model id and
  timestamp in `extraction` metadata, and is validated + sanity-checked. The
  committed `data/sop/v12/rules/sop_v12.rules.json` was produced by the same
  vision read the automated stage performs (see `scripts/build_sop_v12_rules.py`).
