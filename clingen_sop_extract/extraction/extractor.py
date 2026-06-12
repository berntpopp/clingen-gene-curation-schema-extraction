"""Orchestrate LLM rule extraction into a validated :class:`SopRuleSet`.

Loads the parsed document + rendered matrix images + SOP markdown, prompts the
LLM, validates the JSON against the Pydantic model (with one self-correction
retry), then stamps provenance/extraction metadata and runs cheap sanity checks.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError

from clingen_sop_extract.config import Settings, get_settings
from clingen_sop_extract.extraction.llm import LLMClient, parse_json_response
from clingen_sop_extract.extraction.prompts import SYSTEM_PROMPT, build_user_prompt
from clingen_sop_extract.logging_config import get_logger
from clingen_sop_extract.models import Document, ExtractionMeta, SopRuleSet, SourceRef

logger = get_logger(__name__)


def _load_document(version: str, settings: Settings) -> Document:
    path = settings.document_path(version)
    if not path.exists():
        raise FileNotFoundError(f"No parsed document at {path}; run `parse` first.")
    return Document.model_validate_json(path.read_text(encoding="utf-8"))


def _default_client(settings: Settings) -> LLMClient:
    from clingen_sop_extract.extraction.llm import AnthropicVisionClient

    return AnthropicVisionClient(
        model=settings.llm_model,
        max_tokens=settings.llm_max_tokens,
        effort=settings.llm_effort,
        api_key=settings.anthropic_api_key,
    )


def _validate(payload: dict[str, Any], source: SourceRef) -> SopRuleSet:
    payload = {**payload}
    payload["source"] = {**payload.get("source", {}), **source.model_dump(exclude_none=True)}
    return SopRuleSet.model_validate(payload)


def _sanity_notes(rs: SopRuleSet) -> list[str]:
    notes: list[str] = []
    caps = rs.score_caps
    if caps.genetic_max is None or caps.experimental_max is None:
        notes.append("score_caps missing genetic_max or experimental_max.")
    if (
        caps.genetic_max is not None
        and caps.experimental_max is not None
        and caps.total_max is not None
        and abs((caps.genetic_max + caps.experimental_max) - caps.total_max) > 0.01
    ):
        notes.append(
            f"total_max ({caps.total_max}) != genetic_max + experimental_max "
            f"({caps.genetic_max} + {caps.experimental_max})."
        )
    top_ids = {c.id.split(".")[0] for c in rs.evidence_categories}
    if not {"genetic", "experimental"} <= top_ids:
        notes.append(f"Expected top-level 'genetic' and 'experimental' categories; got {top_ids}.")
    if not rs.classifications:
        notes.append("No classifications extracted.")
    if rs.scoring_increments and 0.0 not in rs.scoring_increments:
        notes.append("scoring_increments does not include 0.")
    return notes


def extract_rules(
    version: str,
    *,
    settings: Settings | None = None,
    client: LLMClient | None = None,
) -> SopRuleSet:
    """Extract the SOP rule set for ``version`` using the (optionally injected) LLM client."""
    settings = settings or get_settings()
    client = client or _default_client(settings)
    doc = _load_document(version, settings)

    md_path = settings.markdown_path(version)
    markdown = md_path.read_text(encoding="utf-8") if md_path.exists() else ""
    if not markdown:
        # Fall back to concatenated page text if markdown wasn't produced.
        markdown = "\n\n".join(p.text for p in doc.pages)

    matrix_figs = [f for f in doc.figures if f.is_matrix and f.image_path]
    image_paths = [
        settings.figures_dir(version) / f.image_path for f in matrix_figs if f.image_path
    ]

    source = SourceRef(
        sop_version=version,
        title=doc.source.title,
        url=doc.source.url,
        sha256=doc.source.sha256,
        released=doc.source.released,
        page_count=doc.source.page_count,
    )

    user_prompt = build_user_prompt(version, markdown, matrix_figs)
    raw = client.complete(system=SYSTEM_PROMPT, user_text=user_prompt, image_paths=image_paths)

    try:
        rule_set = _validate(parse_json_response(raw), source)
    except (ValidationError, json.JSONDecodeError) as exc:
        logger.warning("extraction_validation_failed_retrying", error=str(exc)[:400])
        repair = (
            f"{user_prompt}\n\nYour previous output failed validation with:\n{exc}\n\n"
            "Return corrected JSON only."
        )
        raw = client.complete(system=SYSTEM_PROMPT, user_text=repair, image_paths=image_paths)
        rule_set = _validate(parse_json_response(raw), source)

    notes = _sanity_notes(rule_set)
    rule_set.extraction = ExtractionMeta(
        method="hybrid",
        model=getattr(client, "model", settings.llm_model),
        extracted_at=datetime.now(UTC).isoformat(),
        validated=not notes,
        validation_notes=notes,
    )
    logger.info(
        "rules_extracted",
        version=version,
        categories=len(rule_set.all_categories()),
        classifications=len(rule_set.classifications),
        sanity_issues=len(notes),
    )
    return rule_set
