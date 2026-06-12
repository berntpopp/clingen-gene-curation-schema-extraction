"""Pydantic data models — the shared contract for every pipeline stage."""

from __future__ import annotations

from clingen_sop_extract.models.chunk import Chunk
from clingen_sop_extract.models.curation import (
    Curation,
    EvidenceRow,
    ScoreBreakdown,
)
from clingen_sop_extract.models.document import (
    BBox,
    Block,
    Document,
    Figure,
    Page,
    Section,
    SourceMeta,
    Table,
)
from clingen_sop_extract.models.rules import (
    SCHEMA_VERSION,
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

__all__ = [
    "SCHEMA_VERSION",
    "BBox",
    "Block",
    "Chunk",
    "Classification",
    "Curation",
    "Definition",
    "Document",
    "EvidenceCategory",
    "EvidenceRow",
    "ExtractionMeta",
    "Figure",
    "Modifier",
    "Page",
    "Provenance",
    "RecurationRule",
    "ScoreBreakdown",
    "ScoreCaps",
    "ScoreRange",
    "Section",
    "SopRuleSet",
    "SourceMeta",
    "SourceRef",
    "Table",
]
