"""Client for ClinGen's public gene-validity search API.

ClinGen serves a JSON listing at ``/api/validity`` (each row carries a ``sop``
field) and server-rendered detail HTML at ``/api/validity/expand/<perm_id>``.
This is preferred over scraping the JS-rendered page: it is faster, stable, and
reproducible. A Playwright path exists as a fallback (``playwright_scraper``).
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Any

import httpx

from clingen_sop_extract.config import Settings, get_settings
from clingen_sop_extract.logging_config import get_logger
from clingen_sop_extract.models import Curation

logger = get_logger(__name__)


class ClinGenClient:
    """Thin client over the ClinGen gene-validity API."""

    def __init__(
        self, *, settings: Settings | None = None, client: httpx.Client | None = None
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client or httpx.Client(
            base_url=self.settings.clingen_base_url,
            timeout=self.settings.request_timeout_s,
            headers={"User-Agent": self.settings.user_agent, "Accept": "application/json"},
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    def iter_rows(
        self, *, page_size: int = 100, max_rows: int | None = None
    ) -> Iterator[dict[str, Any]]:
        """Yield listing rows from /api/validity, paging until exhausted or max_rows."""
        page, yielded = 1, 0
        while True:
            resp = self._client.get(
                "/api/validity",
                params={
                    "page": page,
                    "size": page_size,
                    "search": "",
                    "sort": "sop",
                    "order": "desc",
                },
            )
            resp.raise_for_status()
            payload = resp.json()
            rows = payload.get("rows", [])
            if not rows:
                break
            for row in rows:
                yield row
                yielded += 1
                if max_rows is not None and yielded >= max_rows:
                    return
            total = payload.get("total", 0)
            if page * page_size >= total:
                break
            page += 1
            time.sleep(self.settings.request_delay_s)

    def list_curations(self, *, sop: str | None = None, limit: int = 25) -> list[Curation]:
        """Collect up to ``limit`` curations, optionally filtered by SOP label."""
        out: list[Curation] = []
        # Scan more rows than `limit` when filtering, since matches are sparse.
        scan_cap = None if sop is None else max(limit * 200, 2000)
        for row in self.iter_rows(max_rows=scan_cap):
            if sop and (row.get("sop") or "").upper() != sop.upper():
                continue
            out.append(self._row_to_curation(row))
            if len(out) >= limit:
                break
        logger.info("clingen_listed", sop=sop, count=len(out))
        return out

    def fetch_expand_html(self, perm_id: str) -> str:
        """Fetch the server-rendered detail HTML fragment for a perm_id."""
        resp = self._client.get(f"/api/validity/expand/{perm_id}", headers={"Accept": "text/html"})
        resp.raise_for_status()
        return resp.text

    def _row_to_curation(self, row: dict[str, Any]) -> Curation:
        perm_id = row.get("perm_id", "")
        return Curation(
            perm_id=perm_id,
            report_id=row.get("report_id"),
            gene_symbol=row.get("symbol", ""),
            hgnc_id=row.get("hgnc_id"),
            disease_name=(row.get("disease_name") or "").strip(),
            mondo=row.get("mondo"),
            moi=row.get("moi"),
            sop=row.get("sop"),
            classification=row.get("classification"),
            expert_panel=row.get("ep"),
            affiliate_id=str(row.get("affiliate_id"))
            if row.get("affiliate_id") is not None
            else None,
            animal_model_only=bool(row.get("animal_model_only")),
            released=row.get("released"),
            date=row.get("date"),
            url=f"{self.settings.clingen_base_url}/kb/gene-validity/{perm_id}",
            raw=row,
        )
