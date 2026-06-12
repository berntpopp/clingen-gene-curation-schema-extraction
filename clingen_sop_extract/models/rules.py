"""The ``SopRuleSet``: ClinGen SOP curation logic as strict, versioned data.

This is the primary deliverable of the pipeline. It is designed to be:

- **Faithful** to the SOP — a recursive evidence-category tree with default
  points, allowed ranges, and caps, plus classifications and modifiers.
- **Provenance-rich** — every rule cites the SOP page/section/figure and the
  RAG chunks that support it, so values are auditable.
- **Version-aware** — ``sop_version`` plus source hashes; two rule sets diff
  cleanly so SOP evolution is visible.
- **Adapter-friendly** — maps onto the sibling ``gene-curator`` app's
  ``scoring_configuration`` + ``field_definitions`` (see ``extraction.adapter``).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.0"


class Provenance(BaseModel):
    """Where in the SOP a rule came from."""

    page: int | None = None
    section_path: list[str] = Field(default_factory=list)
    figure_label: str | None = Field(default=None, description="e.g. 'Figure 2'.")
    chunk_ids: list[str] = Field(default_factory=list)
    quote: str | None = Field(default=None, description="Short supporting snippet from the SOP.")


class ScoreRange(BaseModel):
    """An inclusive [min, max] point range."""

    min: float
    max: float


class Modifier(BaseModel):
    """An upgrade/downgrade applied to a case or category score."""

    id: str = Field(description="Stable slug, e.g. 'de_novo_confirmed'.")
    label: str
    kind: Literal["upgrade", "downgrade", "constraint"]
    points: float | None = Field(
        default=None, description="Signed point delta when fixed (e.g. +0.5)."
    )
    points_range: ScoreRange | None = Field(default=None, description="When the delta is a range.")
    applies_to: list[str] = Field(
        default_factory=list, description="EvidenceCategory ids this modifier can apply to."
    )
    condition: str | None = Field(default=None, description="When this modifier applies.")
    notes: str | None = None
    provenance: Provenance = Field(default_factory=Provenance)


class EvidenceCategory(BaseModel):
    """A node in the evidence-scoring tree.

    Leaves carry ``default_points``/``range``; interior nodes carry ``max_points``
    (the category cap) and ``children``. The tree mirrors the SOP's Genetic and
    Experimental Evidence matrices.
    """

    id: str = Field(description="Dotted stable id, e.g. 'genetic.case_level.ad_xl.null'.")
    name: str
    description: str | None = None
    default_points: float | None = Field(
        default=None, description="Suggested starting score (leaf)."
    )
    range: ScoreRange | None = Field(default=None, description="Allowed per-item min/max (leaf).")
    max_points: float | None = Field(default=None, description="Category cap (interior node).")
    unit: str = "points"
    applies_to_moi: list[str] = Field(
        default_factory=list, description="Modes of inheritance, e.g. ['AD', 'XL'] or ['AR']."
    )
    scoring_guidance: str | None = None
    modifiers: list[Modifier] = Field(default_factory=list)
    children: list[EvidenceCategory] = Field(default_factory=list)
    provenance: Provenance = Field(default_factory=Provenance)

    def walk(self) -> list[EvidenceCategory]:
        """Depth-first flatten of this subtree (including self)."""
        out = [self]
        for child in self.children:
            out.extend(child.walk())
        return out


class Classification(BaseModel):
    """A gene-disease validity classification (verdict) and how to reach it."""

    id: str = Field(description="Stable slug, e.g. 'definitive'.")
    name: str
    description: str
    is_supportive: bool = Field(
        description="True for supportive levels; False for Disputed/Refuted/NKDR."
    )
    point_range: ScoreRange | None = Field(
        default=None, description="Total-point band, if defined."
    )
    additional_criteria: list[str] = Field(
        default_factory=list,
        description="Non-point requirements, e.g. replication over time for Definitive.",
    )
    provenance: Provenance = Field(default_factory=Provenance)


class ScoreCaps(BaseModel):
    """Top-level point ceilings used to tally a curation."""

    genetic_max: float | None = None
    experimental_max: float | None = None
    total_max: float | None = None
    per_proband_max: float | None = None
    segregation_max: float | None = None
    case_control_max: float | None = None
    provenance: Provenance = Field(default_factory=Provenance)


class Definition(BaseModel):
    """A glossary term defined in the SOP."""

    term: str
    definition: str
    provenance: Provenance = Field(default_factory=Provenance)


class RecurationRule(BaseModel):
    """A trigger or rule governing when/how a curation is revisited."""

    id: str
    description: str
    trigger: str | None = None
    provenance: Provenance = Field(default_factory=Provenance)


class SourceRef(BaseModel):
    """The SOP source document this rule set was extracted from."""

    sop_version: str
    title: str | None = None
    url: str | None = None
    sha256: str | None = None
    released: str | None = None
    page_count: int | None = None


class ExtractionMeta(BaseModel):
    """How this rule set was produced (for reproducibility + audit)."""

    method: str = Field(default="hybrid", description="hybrid | llm | manual.")
    model: str | None = None
    extracted_at: str | None = None
    validated: bool = False
    validation_notes: list[str] = Field(default_factory=list)
    extractor_version: str = SCHEMA_VERSION


class SopRuleSet(BaseModel):
    """The full machine-readable curation rule set for one SOP version."""

    schema_version: str = SCHEMA_VERSION
    source: SourceRef
    extraction: ExtractionMeta = Field(default_factory=ExtractionMeta)

    classifications: list[Classification] = Field(default_factory=list)
    score_caps: ScoreCaps = Field(default_factory=ScoreCaps)
    scoring_increments: list[float] = Field(
        default_factory=list, description="Allowed GCI score increments, e.g. [0, 0.05, 0.1, ...]."
    )
    evidence_categories: list[EvidenceCategory] = Field(
        default_factory=list, description="Top-level: genetic + experimental subtrees."
    )
    global_modifiers: list[Modifier] = Field(default_factory=list)
    recuration: list[RecurationRule] = Field(default_factory=list)
    glossary: list[Definition] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    def all_categories(self) -> list[EvidenceCategory]:
        """Depth-first flatten of every evidence category."""
        out: list[EvidenceCategory] = []
        for top in self.evidence_categories:
            out.extend(top.walk())
        return out

    def category_by_id(self, cid: str) -> EvidenceCategory | None:
        for cat in self.all_categories():
            if cat.id == cid:
                return cat
        return None
