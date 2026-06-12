"""Playwright path: render a ClinGen curation page and extract its HTML tables.

The gene-validity detail page is a client-side SPA whose structured scoring
tables (per-proband variant evidence, segregation, case-control, experimental,
and the genetic summary matrix) are rendered in the browser — they are not in the
``expand`` API fragment. This module drives a headless browser to render the page
and return the section headings (which carry the scoring totals) plus every
table as ``{headers, rows}``. The pure mapping in ``curation_tables`` turns that
into structured ``Curation`` fields.

Requires the ``playwright`` extra. The bundled Chromium is used when available;
otherwise it falls back to the system Chrome channel (``CLINGEN_SOP_PLAYWRIGHT_CHANNEL``).
"""

from __future__ import annotations

from typing import Any

from clingen_sop_extract.config import Settings, get_settings
from clingen_sop_extract.logging_config import get_logger

logger = get_logger(__name__)

_HEADING_SELECTOR = "h1,h2,h3,h4,h5,h6,.card-header,legend"
# Read every cell from a table; SPA tables put headers in <th> (anywhere) and
# data in <td>, not always wrapped in thead/tbody.
_EXTRACT_JS = """
() => Array.from(document.querySelectorAll('table')).map(t => ({
  headers: Array.from(t.querySelectorAll('th')).map(th => th.innerText.trim()),
  rows: Array.from(t.querySelectorAll('tr'))
    .map(tr => Array.from(tr.querySelectorAll('td')).map(td => td.innerText.trim()))
    .filter(r => r.length > 0),
}))
"""


def scrape_curation_html(
    url: str,
    *,
    settings: Settings | None = None,
    timeout_ms: int = 45000,
    channel: str | None = None,
) -> dict[str, Any]:
    """Render ``url`` and return ``{headings: [...], tables: [{headers, rows}]}``.

    Raises ImportError if Playwright is missing; the caller treats failures as
    non-fatal.
    """
    from playwright.sync_api import sync_playwright

    settings = settings or get_settings()
    channel = channel or settings.playwright_channel or None

    with sync_playwright() as p:
        browser = _launch(p, channel)
        try:
            page = browser.new_page(user_agent=settings.user_agent)
            page.goto(url, wait_until="networkidle", timeout=timeout_ms)
            page.wait_for_timeout(2000)  # let client-side tables settle
            headings: list[str] = page.eval_on_selector_all(
                _HEADING_SELECTOR, "els => els.map(e => e.innerText.trim()).filter(t => t)"
            )
            tables: list[dict[str, Any]] = page.evaluate(_EXTRACT_JS)
        finally:
            browser.close()

    logger.info("playwright_scraped", url=url, headings=len(headings), tables=len(tables))
    return {"headings": headings, "tables": tables}


def _launch(p: Any, channel: str | None) -> Any:
    """Launch headless: try the requested/bundled browser, fall back to system Chrome."""
    if channel:
        return p.chromium.launch(headless=True, channel=channel)
    try:
        return p.chromium.launch(headless=True)
    except Exception as exc:  # bundled Chromium may be unavailable on some OSes
        logger.info("playwright_bundled_unavailable_falling_back_to_chrome", error=str(exc)[:120])
        return p.chromium.launch(headless=True, channel="chrome")


def scrape_detail_tables(url: str, *, settings: Settings | None = None) -> list[dict[str, Any]]:
    """Back-compatible helper: return just the structured tables for a curation URL."""
    tables: list[dict[str, Any]] = scrape_curation_html(url, settings=settings)["tables"]
    return tables
