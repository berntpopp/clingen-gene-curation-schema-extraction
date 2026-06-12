"""Shared pytest fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from clingen_sop_extract.config import Settings
from clingen_sop_extract.models import (
    Block,
    Classification,
    Document,
    EvidenceCategory,
    Figure,
    Page,
    Provenance,
    ScoreCaps,
    ScoreRange,
    Section,
    SopRuleSet,
    SourceMeta,
    SourceRef,
    Table,
)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """A Settings pointing at an isolated temp data dir."""
    return Settings(data_dir=tmp_path / "data", schemas_dir=tmp_path / "schemas")


@pytest.fixture
def sample_document() -> Document:
    return Document(
        source=SourceMeta(sop_version="v12", sha256="abc123", page_count=2, title="Test SOP"),
        parser_backend="pymupdf",
        pages=[
            Page(number=1, width=612, height=792, text="page one"),
            Page(number=2, width=612, height=792, text="page two"),
        ],
        sections=[
            Section(
                id="genetic-evidence",
                title="GENETIC EVIDENCE",
                level=1,
                page_start=1,
                page_end=2,
                path=["GENETIC EVIDENCE"],
                block_ids=["p01_b00", "p01_b01"],
            ),
        ],
        blocks=[
            Block(id="p01_b00", kind="heading", text="GENETIC EVIDENCE", page=1, level=1),
            Block(
                id="p01_b01", kind="paragraph", text="Null variants start at 1.5 points.", page=1
            ),
        ],
        tables=[
            Table(
                id="table_p02_01",
                page=2,
                caption="Caps",
                header=["a", "b"],
                rows=[["1", "2"]],
                markdown="| a | b |\n| --- | --- |\n| 1 | 2 |",
            )
        ],
        figures=[
            Figure(
                id="figure_2_p01",
                page=1,
                label="Figure 2",
                caption="Genetic Evidence Summary Matrix",
                is_matrix=True,
                image_path="page_01.png",
            )
        ],
    )


@pytest.fixture
def sample_rule_set() -> SopRuleSet:
    return SopRuleSet(
        source=SourceRef(sop_version="v12", sha256="abc123"),
        classifications=[
            Classification(
                id="definitive",
                name="Definitive",
                description="d",
                is_supportive=True,
                point_range=ScoreRange(min=12, max=18),
                additional_criteria=["replicated"],
                provenance=Provenance(page=49),
            ),
            Classification(
                id="limited",
                name="Limited",
                description="l",
                is_supportive=True,
                point_range=ScoreRange(min=0.1, max=6),
                provenance=Provenance(page=49),
            ),
        ],
        score_caps=ScoreCaps(genetic_max=12, experimental_max=6, total_max=18, per_proband_max=3),
        scoring_increments=[0, 0.5, 1.0],
        evidence_categories=[
            EvidenceCategory(
                id="genetic",
                name="Genetic Evidence",
                max_points=12,
                children=[
                    EvidenceCategory(
                        id="genetic.case_level.variant.null",
                        name="Null variant",
                        default_points=1.5,
                        range=ScoreRange(min=0, max=3),
                        applies_to_moi=["AD", "XL", "AR"],
                        provenance=Provenance(page=17),
                    ),
                ],
                provenance=Provenance(page=17),
            ),
            EvidenceCategory(
                id="experimental",
                name="Experimental Evidence",
                max_points=6,
                provenance=Provenance(page=42),
            ),
        ],
        glossary=[],
    )
