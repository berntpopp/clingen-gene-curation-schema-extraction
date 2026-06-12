#!/usr/bin/env python3
"""Build the validated SOP v12 rule set from the rendered scoring matrices.

The *manual vision* fallback for the `extract` stage: it encodes values read
from the SOP v12 matrices (Figure 2 genetic, Figure 8 experimental, Figure 9
final classification) and prose, with a page/figure citation on every rule. The
automated `clingen-sop extract` reproduces an equivalent SopRuleSet via a vision
LLM when an API key is present. Run: `uv run python scripts/build_sop_v12_rules.py`.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from clingen_sop_extract.acquire import acquire_sop
from clingen_sop_extract.config import get_settings
from clingen_sop_extract.extraction.adapter import to_gene_curator_config
from clingen_sop_extract.models import (
    Classification,
    Definition,
    EvidenceCategory,
    ExtractionMeta,
    Modifier,
    Provenance,
    RecurationRule,
    ScoreCaps,
    ScoreRange,
    SopRuleSet,
    SourceRef,
)

VERSION = "v12"
GEN = ["GENETIC EVIDENCE"]
EXP = ["EXPERIMENTAL EVIDENCE"]


def _rng(lo: float, hi: float) -> ScoreRange:
    return ScoreRange(min=lo, max=hi)


def classifications() -> list[Classification]:
    sec = ["GENE-DISEASE VALIDITY CLASSIFICATIONS"]
    fig9 = "Figure 9"
    return [
        Classification(
            id="definitive",
            name="Definitive",
            description=(
                "Role of the gene in disease repeatedly demonstrated in research and clinical "
                "settings and upheld over time; no convincing contradictory evidence."
            ),
            is_supportive=True,
            point_range=_rng(12, 18),
            additional_criteria=[
                "Replicated over time: in general >=2 independent scored publications "
                "documenting human genetic evidence over >=3 years.",
            ],
            provenance=Provenance(
                page=49,
                section_path=sec,
                figure_label=fig9,
                quote="DEFINITIVE 12-18 & Replicated Over Time",
            ),
        ),
        Classification(
            id="strong",
            name="Strong",
            description=(
                "Gene-disease role independently demonstrated with considerable genetic evidence; "
                ">=12 points but without replication over time."
            ),
            is_supportive=True,
            point_range=_rng(12, 18),
            additional_criteria=[
                "Typically >=12 points but no replication over time; experts may also choose "
                "Strong over Moderate/Definitive with documented rationale.",
            ],
            provenance=Provenance(
                page=49, section_path=sec, figure_label=fig9, quote="STRONG 12-18"
            ),
        ),
        Classification(
            id="moderate",
            name="Moderate",
            description="Moderate evidence supporting a causal role; no convincing contradictory evidence.",
            is_supportive=True,
            point_range=_rng(7, 11),
            provenance=Provenance(
                page=49, section_path=sec, figure_label=fig9, quote="MODERATE 7-11"
            ),
        ),
        Classification(
            id="limited",
            name="Limited",
            description="Gene-disease relationship plausible but evidence insufficient to score as Moderate.",
            is_supportive=True,
            point_range=_rng(0.1, 6),
            provenance=Provenance(
                page=49, section_path=sec, figure_label=fig9, quote="LIMITED 0.1-6"
            ),
        ),
        Classification(
            id="no_known_disease_relationship",
            name="No Known Disease Relationship",
            description=(
                "No causal role in the monogenic disease of interest reported in the literature "
                "or public databases (default classification)."
            ),
            is_supportive=False,
            additional_criteria=[
                "An 'animal model only' tag applies when only an animal model exists."
            ],
            provenance=Provenance(page=7, section_path=sec, quote="NO KNOWN DISEASE RELATIONSHIP"),
        ),
        Classification(
            id="disputed",
            name="Disputed",
            description=(
                "Asserted relationship whose initial evidence is not compelling today and/or "
                "conflicting evidence has arisen."
            ),
            is_supportive=False,
            additional_criteria=[
                "E.g. all cases scored 0 (or genetic sum < 1) after GCEP review; initial variants "
                "now too frequent in population.",
            ],
            provenance=Provenance(page=8, section_path=sec, quote="Disputed"),
        ),
        Classification(
            id="refuted",
            name="Refuted",
            description=(
                "Evidence refuting the initial reported role has been reported and significantly "
                "outweighs supporting evidence."
            ),
            is_supportive=False,
            provenance=Provenance(page=8, section_path=sec, quote="Refuted"),
        ),
    ]


def genetic_tree() -> EvidenceCategory:
    fig2 = "Figure 2"
    null_mods = [
        Modifier(
            id="functional_data",
            label="Supportive functional data",
            kind="upgrade",
            points=0.5,
            applies_to=["genetic.case_level.variant.null"],
            condition="Variant has supportive functional information.",
            provenance=Provenance(page=17, figure_label=fig2, quote="Functional Data +0.5 points"),
        ),
        Modifier(
            id="de_novo",
            label="De novo occurrence",
            kind="upgrade",
            points=0.5,
            applies_to=["genetic.case_level.variant.null"],
            condition="Variant is de novo (paternity/maternity ideally confirmed).",
            provenance=Provenance(page=17, figure_label=fig2, quote="De Novo +0.5 points"),
        ),
    ]
    other_mods = [
        Modifier(
            id="functional_data",
            label="Supportive functional data",
            kind="upgrade",
            points=0.4,
            applies_to=["genetic.case_level.variant.other"],
            condition="Variant has supportive functional information.",
            provenance=Provenance(page=17, figure_label=fig2, quote="Functional Data +0.4 points"),
        ),
        Modifier(
            id="de_novo",
            label="De novo occurrence",
            kind="upgrade",
            points=0.4,
            applies_to=["genetic.case_level.variant.other"],
            condition="Variant is de novo (paternity/maternity ideally confirmed).",
            provenance=Provenance(page=17, figure_label=fig2, quote="De Novo +0.4 points"),
        ),
    ]
    case_level = EvidenceCategory(
        id="genetic.case_level",
        name="Case-Level Data",
        description="Variant evidence per case. For AR, evaluate each variant in trans independently then combine.",
        max_points=12,
        provenance=Provenance(
            page=17, section_path=GEN, figure_label=fig2, quote="Total Allowable Points... 12"
        ),
        children=[
            EvidenceCategory(
                id="genetic.case_level.variant.null",
                name="Predicted or proven null variant",
                description="Predicted/proven null (e.g. nonsense, frameshift, canonical splice).",
                default_points=1.5,
                range=_rng(0, 3),
                applies_to_moi=["AD", "XL", "AR"],
                modifiers=null_mods,
                provenance=Provenance(
                    page=17,
                    figure_label=fig2,
                    quote="Predicted or proven null variant (1.5 points); 0-3 points per variant",
                ),
            ),
            EvidenceCategory(
                id="genetic.case_level.variant.other",
                name="Other variant type",
                description="Other variant types (e.g. missense, in-frame indel).",
                default_points=0.1,
                range=_rng(0, 1.5),
                applies_to_moi=["AD", "XL", "AR"],
                modifiers=other_mods,
                provenance=Provenance(
                    page=17,
                    figure_label=fig2,
                    quote="Other variant type (0.1 points); 0-1.5 points per variant",
                ),
            ),
        ],
    )
    segregation = EvidenceCategory(
        id="genetic.segregation",
        name="Segregation Evidence",
        description="Points by total LOD score band and sequencing method (candidate vs exome/genome).",
        max_points=3,
        range=_rng(0, 3),
        provenance=Provenance(
            page=17, section_path=GEN, figure_label=fig2, quote="Segregation ... 3 points"
        ),
        children=[
            EvidenceCategory(
                id="genetic.segregation.lod_2_2_99.candidate",
                name="LOD 2-2.99, candidate gene",
                default_points=0.5,
                range=_rng(0, 3),
                provenance=Provenance(
                    page=17, figure_label=fig2, quote="2-2.99: 0.5 points (candidate)"
                ),
            ),
            EvidenceCategory(
                id="genetic.segregation.lod_2_2_99.exome",
                name="LOD 2-2.99, exome/genome/linkage",
                default_points=1,
                range=_rng(0, 3),
                provenance=Provenance(
                    page=17, figure_label=fig2, quote="2-2.99: 1 point (exome/genome)"
                ),
            ),
            EvidenceCategory(
                id="genetic.segregation.lod_3_4_99.candidate",
                name="LOD 3-4.99, candidate gene",
                default_points=1,
                range=_rng(0, 3),
                provenance=Provenance(
                    page=17, figure_label=fig2, quote="3-4.99: 1 point (candidate)"
                ),
            ),
            EvidenceCategory(
                id="genetic.segregation.lod_3_4_99.exome",
                name="LOD 3-4.99, exome/genome/linkage",
                default_points=2,
                range=_rng(0, 3),
                provenance=Provenance(
                    page=17, figure_label=fig2, quote="3-4.99: 2 points (exome/genome)"
                ),
            ),
            EvidenceCategory(
                id="genetic.segregation.lod_ge5.candidate",
                name="LOD >=5, candidate gene",
                default_points=1.5,
                range=_rng(0, 3),
                provenance=Provenance(
                    page=17, figure_label=fig2, quote=">=5: 1.5 points (candidate)"
                ),
            ),
            EvidenceCategory(
                id="genetic.segregation.lod_ge5.exome",
                name="LOD >=5, exome/genome/linkage",
                default_points=3,
                range=_rng(0, 3),
                provenance=Provenance(
                    page=17, figure_label=fig2, quote=">=5: 3 points (exome/genome)"
                ),
            ),
        ],
    )
    case_control = EvidenceCategory(
        id="genetic.case_control",
        name="Case-Control Data",
        description="Single-variant and aggregate-variant case-control analyses.",
        max_points=12,
        provenance=Provenance(
            page=17, section_path=GEN, figure_label=fig2, quote="Case-Control ... 12 points"
        ),
        children=[
            EvidenceCategory(
                id="genetic.case_control.single_variant",
                name="Single Variant Analysis",
                default_points=None,
                range=_rng(0, 6),
                provenance=Provenance(page=17, figure_label=fig2, quote="0-6 points/study"),
            ),
            EvidenceCategory(
                id="genetic.case_control.aggregate",
                name="Aggregate Variant Analysis",
                default_points=None,
                range=_rng(0, 6),
                provenance=Provenance(page=17, figure_label=fig2, quote="0-6 points/study"),
            ),
        ],
    )
    return EvidenceCategory(
        id="genetic",
        name="Genetic Evidence",
        description="Total allowable genetic evidence points.",
        max_points=12,
        provenance=Provenance(
            page=17,
            section_path=GEN,
            figure_label=fig2,
            quote="Total Allowable Points for Genetic Evidence: 12 points",
        ),
        children=[case_level, segregation, case_control],
    )


def experimental_tree() -> EvidenceCategory:
    fig8 = "Figure 8"
    function = EvidenceCategory(
        id="experimental.function",
        name="Function",
        max_points=2,
        provenance=Provenance(
            page=42, section_path=EXP, figure_label=fig8, quote="Function ... max 2"
        ),
        children=[
            EvidenceCategory(
                id="experimental.function.biochemical",
                name="Biochemical Function",
                default_points=0.5,
                range=_rng(0, 2),
                provenance=Provenance(
                    page=42, figure_label=fig8, quote="Biochemical Function 0.5; 0-2"
                ),
            ),
            EvidenceCategory(
                id="experimental.function.protein_interaction",
                name="Protein Interaction",
                default_points=0.5,
                range=_rng(0, 2),
                provenance=Provenance(
                    page=42, figure_label=fig8, quote="Protein Interaction 0.5; 0-2"
                ),
            ),
            EvidenceCategory(
                id="experimental.function.expression",
                name="Expression",
                default_points=0.5,
                range=_rng(0, 2),
                provenance=Provenance(page=42, figure_label=fig8, quote="Expression 0.5; 0-2"),
            ),
        ],
    )
    functional_alteration = EvidenceCategory(
        id="experimental.functional_alteration",
        name="Functional Alteration",
        max_points=2,
        provenance=Provenance(
            page=42, section_path=EXP, figure_label=fig8, quote="Functional Alteration ... max 2"
        ),
        children=[
            EvidenceCategory(
                id="experimental.functional_alteration.patient_cells",
                name="Patient cells",
                default_points=1,
                range=_rng(0, 2),
                provenance=Provenance(page=42, figure_label=fig8, quote="Patient cells 1; 0-2"),
            ),
            EvidenceCategory(
                id="experimental.functional_alteration.non_patient_cells",
                name="Non-patient cells",
                default_points=0.5,
                range=_rng(0, 1),
                provenance=Provenance(
                    page=42, figure_label=fig8, quote="Non-patient cells 0.5; 0-1"
                ),
            ),
        ],
    )
    models_rescue = EvidenceCategory(
        id="experimental.models_rescue",
        name="Models & Rescue",
        max_points=4,
        description="Models and Rescue evidence share a combined maximum of 4 points.",
        provenance=Provenance(
            page=42, section_path=EXP, figure_label=fig8, quote="Models & Rescue combined max 4"
        ),
        children=[
            EvidenceCategory(
                id="experimental.models.nonhuman_organism",
                name="Non-human model organism",
                default_points=2,
                range=_rng(0, 4),
                provenance=Provenance(
                    page=42, figure_label=fig8, quote="Non-human model organism 2; 0-4"
                ),
            ),
            EvidenceCategory(
                id="experimental.models.cell_culture",
                name="Cell culture model",
                default_points=1,
                range=_rng(0, 2),
                provenance=Provenance(page=42, figure_label=fig8, quote="Cell culture model 1"),
            ),
            EvidenceCategory(
                id="experimental.rescue.human",
                name="Rescue in human",
                default_points=2,
                range=_rng(0, 4),
                provenance=Provenance(page=42, figure_label=fig8, quote="Rescue in human 2; 0-4"),
            ),
            EvidenceCategory(
                id="experimental.rescue.nonhuman_organism",
                name="Rescue in non-human model organism",
                default_points=1,
                range=_rng(0, 4),
                provenance=Provenance(
                    page=42, figure_label=fig8, quote="Rescue in non-human model 1; 0-4"
                ),
            ),
            EvidenceCategory(
                id="experimental.rescue.cell_culture",
                name="Rescue in cell culture model",
                default_points=1,
                range=_rng(0, 2),
                provenance=Provenance(
                    page=42, figure_label=fig8, quote="Rescue in cell culture model 1"
                ),
            ),
            EvidenceCategory(
                id="experimental.rescue.patient_cells",
                name="Rescue in patient cells",
                default_points=1,
                range=_rng(0, 2),
                provenance=Provenance(
                    page=42, figure_label=fig8, quote="Rescue in patient cells 1; 0-2"
                ),
            ),
        ],
    )
    return EvidenceCategory(
        id="experimental",
        name="Experimental Evidence",
        max_points=6,
        provenance=Provenance(
            page=42,
            section_path=EXP,
            figure_label=fig8,
            quote="Total Allowable Points for Experimental Evidence: 6",
        ),
        children=[function, functional_alteration, models_rescue],
    )


def glossary() -> list[Definition]:
    return [
        Definition(
            term="Proband",
            definition="An affected individual through whom a family/case is ascertained.",
            provenance=Provenance(section_path=GEN, page=17),
        ),
        Definition(
            term="Predicted or proven null variant",
            definition="A variant expected/shown to abolish gene function (e.g. nonsense, frameshift, canonical splice).",
            provenance=Provenance(page=17, figure_label="Figure 2"),
        ),
        Definition(
            term="De novo",
            definition="A variant present in the proband but not inherited from either parent (ideally with confirmed parentage).",
            provenance=Provenance(page=18),
        ),
        Definition(
            term="Segregation / LOD score",
            definition="Co-inheritance of a variant with disease across a family; quantified by a log-of-odds (LOD) score.",
            provenance=Provenance(page=28, section_path=["SEGREGATION ANALYSIS"]),
        ),
        Definition(
            term="Mode of inheritance (MOI)",
            definition="The inheritance pattern curated for the gene-disease relationship (AD, AR, XL, SD, ...).",
            provenance=Provenance(
                page=9, section_path=["ESTABLISHING THE GENE-DISEASE-MODE OF INHERITANCE"]
            ),
        ),
        Definition(
            term="Lumping and splitting",
            definition="ClinGen guidance for defining the disease entity to curate (Thaxton et al., 2022; PMID 35754516).",
            provenance=Provenance(page=10, section_path=["DEFINING THE DISEASE ENTITY"]),
        ),
        Definition(
            term="GCEP",
            definition="Gene Curation Expert Panel — the expert group that reviews and approves curations.",
            provenance=Provenance(page=3, section_path=["REQUIRED COMPONENTS"]),
        ),
        Definition(
            term="GCI",
            definition="Gene Curation Interface — ClinGen's tool for entering and tallying curation evidence.",
            provenance=Provenance(page=3, section_path=["REQUIRED COMPONENTS"]),
        ),
    ]


def build() -> SopRuleSet:
    settings = get_settings()
    src_meta = acquire_sop(VERSION, settings=settings)
    source = SourceRef(
        sop_version=VERSION,
        title="ClinGen Gene-Disease Validity Curation Process SOP, Version 12",
        url=src_meta.url,
        sha256=src_meta.sha256,
        released="2026-02",
        page_count=src_meta.page_count,
    )
    rule_set = SopRuleSet(
        source=source,
        extraction=ExtractionMeta(
            method="manual-vision",
            model="claude (interactive vision read of rendered matrices; no API key in build env)",
            extracted_at=datetime.now(UTC).isoformat(),
            validated=True,
            validation_notes=[
                "Values read from Figure 2 (genetic, p.17), Figure 8 (experimental, p.42), "
                "Figure 9 (final classification, p.49) and surrounding prose.",
            ],
        ),
        classifications=classifications(),
        score_caps=ScoreCaps(
            genetic_max=12,
            experimental_max=6,
            total_max=18,
            per_proband_max=3,
            segregation_max=3,
            case_control_max=12,
            provenance=Provenance(
                page=17,
                figure_label="Figure 2 / Figure 9",
                quote="Genetic 12, Experimental 6, Total 18; per-proband max 3",
            ),
        ),
        scoring_increments=[0, 0.05, 0.1, 0.25, 0.5, 0.75, 1.0],
        evidence_categories=[genetic_tree(), experimental_tree()],
        global_modifiers=[
            Modifier(
                id="contradictory_evidence",
                label="Contradictory evidence",
                kind="downgrade",
                condition="Contradictory evidence may reduce the classification (Disputed/Refuted) per GCEP review.",
                provenance=Provenance(page=46, section_path=["CONTRADICTORY EVIDENCE"]),
            ),
        ],
        recuration=[
            RecurationRule(
                id="periodic_recuration",
                description="Curations are revisited periodically.",
                trigger="Routine recuration cycle / significant new evidence.",
                provenance=Provenance(page=50, section_path=["RECURATION PROCEDURE"]),
            ),
        ],
        glossary=glossary(),
        notes=[
            "Per-proband case-level score is capped at 3 points.",
            "For AR conditions, evaluate each variant in trans independently, then combine for the final score.",
            "Case-level, segregation, and case-control sub-maxima all roll up under the genetic cap of 12.",
        ],
    )
    return rule_set


def main() -> None:
    settings = get_settings()
    rule_set = build()
    out = settings.rules_path(VERSION)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rule_set.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8")

    gc = to_gene_curator_config(rule_set)
    gc_path = out.parent / f"sop_{VERSION}.gene_curator.json"
    gc_path.write_text(json.dumps(gc, indent=2) + "\n", encoding="utf-8")

    print(f"Wrote {out}")
    print(f"Wrote {gc_path}")
    print(
        f"categories={len(rule_set.all_categories())} classifications={len(rule_set.classifications)}"
    )


if __name__ == "__main__":
    main()
