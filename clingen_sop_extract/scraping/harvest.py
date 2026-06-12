"""Harvest example ClinGen curations to disk (validation/eval set + RAG examples).

Uses the JSON API for the listing and the expand fragment for the evidence
summary. Structured scoring tables (optional) come from the Playwright path.
Each curation is written as one JSON file under ``data/curations/``.
"""

from __future__ import annotations

import json
import re
import time

from clingen_sop_extract.config import Settings, get_settings
from clingen_sop_extract.logging_config import get_logger
from clingen_sop_extract.models import Curation
from clingen_sop_extract.scraping.clingen_api import ClinGenClient
from clingen_sop_extract.scraping.expand_parser import evidence_summary

logger = get_logger(__name__)


def _safe_name(curation: Curation) -> str:
    base = curation.report_id or curation.perm_id
    return re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("_") or "curation"


def harvest_curations(
    *,
    sop: str | None = None,
    limit: int = 25,
    with_detail: bool = True,
    use_playwright: bool = False,
    settings: Settings | None = None,
    client: ClinGenClient | None = None,
) -> int:
    """Fetch up to ``limit`` curations and write them to the curations directory."""
    settings = settings or get_settings()
    client = client or ClinGenClient(settings=settings)
    out_dir = settings.curations_dir()
    out_dir.mkdir(parents=True, exist_ok=True)

    curations = client.list_curations(sop=sop, limit=limit)
    written = 0
    for cur in curations:
        if with_detail and cur.perm_id:
            try:
                cur.evidence_summary = evidence_summary(client.fetch_expand_html(cur.perm_id))
            except Exception as exc:
                logger.warning("expand_failed", perm_id=cur.perm_id, error=str(exc)[:200])
            time.sleep(settings.request_delay_s)

        if use_playwright and cur.url:
            try:
                from clingen_sop_extract.scraping.curation_tables import map_curation_tables
                from clingen_sop_extract.scraping.playwright_scraper import scrape_curation_html

                rendered = scrape_curation_html(cur.url, settings=settings)
                scores, genetic, experimental, structured = map_curation_tables(
                    rendered["headings"], rendered["tables"]
                )
                cur.scores = scores
                cur.genetic_evidence = genetic
                cur.experimental_evidence = experimental
                cur.raw["structured_tables"] = structured
            except Exception as exc:
                logger.warning("playwright_failed", perm_id=cur.perm_id, error=str(exc)[:200])

        path = out_dir / f"{_safe_name(cur)}.json"
        path.write_text(
            json.dumps(cur.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        written += 1

    client.close()
    logger.info("harvest_done", written=written, dir=str(out_dir))
    return written
