"""Pure mapping from rendered ClinGen curation tables to structured fields.

Kept separate from the browser driver so it is unit-testable offline. Input is
the raw extraction produced by the Playwright scraper: a list of section heading
strings plus a list of ``{headers, rows}`` tables. Output is a clean set of
labelled tables and per-evidence rows mapped onto the ``Curation`` model.
"""

from __future__ import annotations

import re
from typing import Any

from clingen_sop_extract.models import EvidenceRow, ScoreBreakdown

_PMID_RE = re.compile(r"PMID:\s*(\d+)", re.IGNORECASE)
_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")
_TOTAL_RE = re.compile(
    r"(?P<label>[A-Za-z ./()-]+?Total[A-Za-z ./()-]*?)\s*:?\s*(?P<val>[\d.]+|N/A)"
)


def clean(text: str | None) -> str:
    return " ".join((text or "").split())


def parse_pmid(text: str) -> str | None:
    m = _PMID_RE.search(text or "")
    return m.group(1) if m else None


def parse_first_number(text: str) -> float | None:
    m = _NUM_RE.search(text or "")
    return float(m.group()) if m else None


def parse_totals(headings: list[str]) -> ScoreBreakdown:
    """Pull scoring totals out of the page's heading strings."""
    scores = ScoreBreakdown()
    for raw in headings:
        h = clean(raw)
        low = h.lower()
        val = parse_first_number(h.split(":")[-1]) if ":" in h else None
        if "proband counted points" in low:
            scores.case_level = val
        elif "total lod score" in low and "counted" not in low:
            scores.segregation = val
        elif "experimental evidence" in low and "total points" in low:
            scores.experimental_total = val
        elif "genetic evidence" in low and "total points" in low:
            scores.genetic_total = val  # may be None when printed as N/A
    if scores.genetic_total is not None and scores.experimental_total is not None:
        scores.total = round(scores.genetic_total + scores.experimental_total, 4)
    return scores


def _hdr_key(headers: list[str]) -> str:
    return " ".join(clean(h).lower() for h in headers)


def label_table(headers: list[str], rows: list[list[str]]) -> str:
    """Classify a table by its header signature (falling back to cell text)."""
    key = _hdr_key(headers)
    if "probandlabel" in key or ("varianttype" in key and "variant" in key):
        return "case_level_variant"
    if "lod score" in key:
        return "segregation"
    if "experimental category" in key:
        return "experimental"
    if "power" in key and "statistics" in key:
        return "case_control"
    if "reason for update" in key:
        return "history"
    if {"column", "order"} <= {clean(h).lower() for h in headers}:
        return "control"
    if "evidence type" in key or "case information type" in key:
        return "genetic_summary"
    # The summary matrix carries its labels in cells, not <th>: peek at the body.
    cell_text = " ".join(clean(c).lower() for r in rows[:3] for c in r)
    if "evidence type" in cell_text or "case information type" in cell_text:
        return "genetic_summary"
    return "other"


def _is_empty_state(rows: list[list[str]]) -> bool:
    return len(rows) == 1 and "no matching records found" in " ".join(rows[0]).lower()


def _row_dict(headers: list[str], row: list[str]) -> dict[str, Any]:
    keys = [clean(h) for h in headers]
    return {
        keys[i] if i < len(keys) and keys[i] else f"col{i}": clean(v) for i, v in enumerate(row)
    }


def _get(d: dict[str, Any], *names: str) -> str | None:
    low: dict[str, str] = {k.lower(): str(v) for k, v in d.items()}
    for n in names:
        for k, v in low.items():
            if n in k:
                return v
    return None


def _case_level_row(d: dict[str, Any]) -> EvidenceRow:
    return EvidenceRow(
        category=f"case_level:{_get(d, 'varianttype', 'variant type') or 'variant'}",
        label=_get(d, "probandlabel", "proband"),
        pmid=parse_pmid(_get(d, "reference") or ""),
        points=parse_first_number(_get(d, "probandcountedpoints", "counted") or ""),
        fields=d,
    )


def _segregation_row(d: dict[str, Any]) -> EvidenceRow:
    return EvidenceRow(
        category="segregation",
        label=_get(d, "family", "label"),
        pmid=parse_pmid(_get(d, "reference") or ""),
        points=parse_first_number(_get(d, "lod score") or ""),
        fields=d,
    )


def _experimental_row(d: dict[str, Any]) -> EvidenceRow:
    return EvidenceRow(
        category=f"experimental:{_get(d, 'experimental category') or ''}".rstrip(":"),
        label=_get(d, "label"),
        pmid=parse_pmid(_get(d, "reference") or ""),
        points=parse_first_number(_get(d, "points") or ""),
        fields=d,
    )


def map_curation_tables(
    headings: list[str], tables: list[dict[str, Any]]
) -> tuple[ScoreBreakdown, list[EvidenceRow], list[EvidenceRow], list[dict[str, Any]]]:
    """Return (scores, genetic_rows, experimental_rows, labelled_structured_tables)."""
    scores = parse_totals(headings)
    genetic: list[EvidenceRow] = []
    experimental: list[EvidenceRow] = []
    structured: list[dict[str, Any]] = []

    for tbl in tables:
        headers = [clean(h) for h in tbl.get("headers", [])]
        rows = [[clean(c) for c in r] for r in tbl.get("rows", []) if any(clean(c) for c in r)]
        label = label_table(headers, rows)
        if label == "control" or not rows or _is_empty_state(rows):
            continue
        structured.append({"label": label, "headers": headers, "rows": rows})

        dict_rows = [_row_dict(headers, r) for r in rows]
        if label == "case_level_variant":
            genetic.extend(_case_level_row(d) for d in dict_rows)
        elif label == "segregation":
            genetic.extend(_segregation_row(d) for d in dict_rows)
        elif label == "experimental":
            experimental.extend(_experimental_row(d) for d in dict_rows)

    return scores, genetic, experimental, structured
