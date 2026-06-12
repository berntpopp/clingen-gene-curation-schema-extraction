"""Optional Playwright path for the JS-rendered ClinGen detail page.

The structured scoring tables on the gene-validity detail page are rendered
client-side, so they are not in the ``expand`` HTML fragment. This module drives
a headless browser to render the page and extract those tables. It is optional
(requires the ``playwright`` extra + ``playwright install chromium``) and
best-effort — the reproducible default path uses the JSON API instead.
"""

from __future__ import annotations

from typing import Any

from clingen_sop_extract.config import Settings, get_settings
from clingen_sop_extract.logging_config import get_logger

logger = get_logger(__name__)


def scrape_detail_tables(
    url: str, *, settings: Settings | None = None, timeout_ms: int = 30000
) -> list[dict[str, Any]]:
    """Render the detail page and return its tables as {headers, rows} dicts.

    Raises ImportError if Playwright is not installed; the caller treats failures
    as non-fatal.
    """
    from playwright.sync_api import sync_playwright  # lazy import

    settings = settings or get_settings()
    tables: list[dict[str, Any]] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(user_agent=settings.user_agent)
            page.goto(url, wait_until="networkidle", timeout=timeout_ms)
            # Give client-side table rendering a moment to settle.
            page.wait_for_timeout(1500)
            for table in page.query_selector_all("table"):
                headers = [th.inner_text().strip() for th in table.query_selector_all("thead th")]
                rows: list[list[str]] = []
                for tr in table.query_selector_all("tbody tr"):
                    cells = [td.inner_text().strip() for td in tr.query_selector_all("td")]
                    if any(cells):
                        rows.append(cells)
                if headers or rows:
                    tables.append({"headers": headers, "rows": rows})
        finally:
            browser.close()
    logger.info("playwright_scraped", url=url, tables=len(tables))
    return tables
