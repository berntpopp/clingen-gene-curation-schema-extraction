"""Parse the ClinGen ``/api/validity/expand`` HTML fragment.

The fragment is a set of two-column Bootstrap rows: a label (``col-md-2``) and a
value (``col-md-10``). The Evidence Summary lives here; the structured scoring
tables are rendered client-side on the full page and are captured separately by
the optional Playwright path.
"""

from __future__ import annotations

from bs4 import BeautifulSoup


def parse_expand(html: str) -> dict[str, str]:
    """Return a {label: text} mapping from the expand fragment (e.g. Evidence Summary)."""
    soup = BeautifulSoup(html, "lxml")
    out: dict[str, str] = {}
    for row in soup.select("div.row"):
        cols = row.find_all("div", recursive=False)
        if len(cols) < 2:
            continue
        label = cols[0].get_text(" ", strip=True).rstrip(":").strip()
        value = cols[1].get_text(" ", strip=True)
        if label and value:
            out[label] = value
    return out


def evidence_summary(html: str) -> str | None:
    """Convenience: extract just the Evidence Summary text."""
    parsed = parse_expand(html)
    for key, val in parsed.items():
        if key.lower().startswith("evidence summary"):
            return val
    return None
