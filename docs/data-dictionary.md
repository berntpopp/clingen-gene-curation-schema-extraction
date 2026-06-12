# Data dictionary

Canonical JSON Schemas live in `schemas/` (regenerate with
`clingen-sop export-schemas`). This is the human-readable summary.

## `SopRuleSet` (`rules/sop_<v>.rules.json`)

The primary deliverable: the SOP scoring logic as data.

| Field | Type | Meaning |
|-------|------|---------|
| `schema_version` | str | Version of *this* schema (currently `1.0`). |
| `source` | `SourceRef` | The SOP PDF: `sop_version`, `title`, `url`, `sha256`, `released`, `page_count`. |
| `extraction` | `ExtractionMeta` | How produced: `method` (hybrid/llm/manual-vision), `model`, `extracted_at`, `validated`, `validation_notes`. |
| `classifications` | `Classification[]` | Verdicts (see below). |
| `score_caps` | `ScoreCaps` | `genetic_max`, `experimental_max`, `total_max`, `per_proband_max`, `segregation_max`, `case_control_max`. |
| `scoring_increments` | `float[]` | Allowed GCI score steps, e.g. `[0, 0.05, 0.1, 0.25, 0.5, 0.75, 1.0]`. |
| `evidence_categories` | `EvidenceCategory[]` | Recursive tree; top nodes `genetic` and `experimental`. |
| `global_modifiers` | `Modifier[]` | Cross-category modifiers (e.g. contradictory-evidence downgrade). |
| `recuration` | `RecurationRule[]` | When/why a curation is revisited. |
| `glossary` | `Definition[]` | Defined terms (`term`, `definition`, `provenance`). |
| `notes` | `str[]` | Free-text caveats. |

**`Classification`**: `id`, `name`, `description`, `is_supportive`, `point_range`
(`{min,max}` or null), `additional_criteria[]` (non-point requirements, e.g.
Definitive's replication-over-time), `provenance`.

**`EvidenceCategory`** (recursive): `id` (dotted stable slug, e.g.
`genetic.case_level.variant.null`), `name`, `description`, `default_points`
(leaf), `range` (`{min,max}`, leaf), `max_points` (interior-node cap),
`applies_to_moi[]`, `modifiers[]`, `children[]`, `provenance`.

**`Modifier`**: `id`, `label`, `kind` (upgrade/downgrade/constraint), `points`
or `points_range`, `applies_to[]` (category ids), `condition`, `provenance`.

**`Provenance`** (on every rule): `page`, `section_path[]`, `figure_label`,
`chunk_ids[]`, `quote` (verbatim SOP snippet).

### SOP v12 values (extracted)

- Classifications: Definitive 12–18 + replicated over time; Strong 12–18; Moderate
  7–11; Limited 0.1–6; No Known Disease Relationship; Disputed; Refuted.
- Caps: genetic 12, experimental 6, total 18, per-proband 3, segregation 3,
  case-control 12.
- Genetic leaves: null variant default 1.5 (range 0–3, +0.5 functional, +0.5 de
  novo); other variant default 0.1 (range 0–1.5, +0.4 functional, +0.4 de novo);
  segregation by LOD band × sequencing method; case-control single 0–6 + aggregate 0–6.
- Experimental: Function (max 2; biochemical/protein-interaction/expression each
  0.5), Functional Alteration (max 2; patient 1, non-patient 0.5), Models & Rescue
  (combined max 4).

## gene-curator config (`rules/sop_<v>.gene_curator.json`)

Adapter output for the sibling app: `name`, `version`, `source`, `schema_hash`,
`ui_configuration`, `field_definitions`, and `scoring_configuration`
(`engine: clingen_sop_<v>`, `parameters`, nested `evidence_categories`,
`verdicts`, `global_modifiers`).

## Knowledge base (`sop_kb_<v>.sqlite`)

| Table | Purpose |
|-------|---------|
| `meta` | Build info (sop_version, built_at, counts). |
| `chunks` + `chunks_fts` | SOP chunks (prose/definition/table/figure) + FTS5 index. |
| `figures` | Figure records (label, caption, page, `is_matrix`, image path). |
| `sop_tables` | Extracted tables (caption, page, markdown). |
| `classifications` | Flattened verdicts with point bands + citation. |
| `evidence_categories` | Flattened category tree (parent_id, points, range, cap, citation, json). |
| `glossary` | Defined terms + citation. |
| `curations` + `curations_fts` | Scraped ClinGen curations + FTS5 index. |
| `chunk_rule_links` | **Annotation**: full-text chunk → rule cross-links (`target_type` = classification/category/glossary, `target_id`, `method`). |
| `chunk_entities` | **Annotation**: biomedical IDs per chunk (`entity_type` = PMID/HPO/MONDO/OMIM/HGNC, `entity_value`). |

Annotations are surfaced via the store/MCP: `search_sop` results carry
`rule_links` + `entities`, and `get_sop_text_for_rule(rule_id)` is the reverse
lookup (e.g. `genetic.segregation` or `definitive` → the cited prose that
explains it).

## `Curation` (`data/curations/*.json`)

Listing fields: `perm_id`, `report_id`, `gene_symbol`, `hgnc_id`,
`disease_name`, `mondo`, `moi`, `sop`, `classification`, `expert_panel`,
`affiliate_id`, `animal_model_only`, `released`, `date`, `url`. Detail fields:
`evidence_summary` (from the expand fragment); and from the Playwright path:
`scores` (`ScoreBreakdown` — case_level/segregation/experimental_total/total),
`genetic_evidence[]` and `experimental_evidence[]` (`EvidenceRow`: category,
label, pmid, points, fields), plus `raw.structured_tables` (labelled
headers+rows for the genetic summary matrix, variants, segregation, experimental).
