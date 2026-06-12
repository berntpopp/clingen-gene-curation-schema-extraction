"""Scraped ClinGen gene-validity curation records.

These come from ClinGen's public search API (listing + ``expand`` detail HTML).
They serve as a validation/eval set for the extracted rules (do our caps and
classification bands reproduce real released scores?) and as worked RAG examples.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ScoreBreakdown(BaseModel):
    """Point tallies parsed from a curation's scoring matrix, when available."""

    genetic_total: float | None = None
    experimental_total: float | None = None
    total: float | None = None
    case_level: float | None = None
    segregation: float | None = None
    case_control: float | None = None
    function: float | None = None
    functional_alteration: float | None = None
    models: float | None = None
    rescue: float | None = None
    extra: dict[str, float] = Field(default_factory=dict)


class EvidenceRow(BaseModel):
    """A single parsed row of evidence (kept loosely typed across SOP versions)."""

    category: str | None = None
    pmid: str | None = None
    label: str | None = None
    points: float | None = None
    fields: dict[str, Any] = Field(default_factory=dict)


class Curation(BaseModel):
    """A gene-disease validity assertion record from ClinGen."""

    # --- Listing fields (from api/validity) ---
    perm_id: str = Field(description="Stable assertion id, e.g. 'CGGV:assertion_...'.")
    report_id: str | None = None
    gene_symbol: str
    hgnc_id: str | None = None
    disease_name: str
    mondo: str | None = None
    moi: str | None = Field(default=None, description="Mode of inheritance code (AD/AR/XL/SD/...).")
    sop: str | None = Field(default=None, description="SOP version label, e.g. 'SOP12'.")
    classification: str | None = None
    expert_panel: str | None = None
    affiliate_id: str | None = None
    animal_model_only: bool = False
    released: str | None = None
    date: str | None = None
    url: str | None = None

    # --- Detail fields (from api/validity/expand) ---
    evidence_summary: str | None = None
    scores: ScoreBreakdown | None = None
    genetic_evidence: list[EvidenceRow] = Field(default_factory=list)
    experimental_evidence: list[EvidenceRow] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict, description="Original listing row, verbatim.")
