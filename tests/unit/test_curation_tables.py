"""Offline tests for mapping rendered ClinGen curation tables to structured fields."""

from __future__ import annotations

from clingen_sop_extract.scraping.curation_tables import (
    label_table,
    map_curation_tables,
    parse_first_number,
    parse_pmid,
    parse_totals,
)

# Mimics what the Playwright scraper returns for a real curation page.
HEADINGS = [
    "SCORED GENETIC EVIDENCE Total Proband Counted Points:  9.40",
    "GENETIC EVIDENCE Total LOD Score  :  8.10",
    "GENETIC EVIDENCE Total Points:  N/A",
    "EXPERIMENTAL EVIDENCE Total Points:  4.50",
]
TABLES = [
    {"headers": ["", "Gene-Disease Validity Details"], "rows": [["", "Details"]]},
    {
        "headers": [
            "ProbandLabel",
            "VariantType",
            "Variant",
            "Reference(PMID)",
            "ScoreStatus",
            "ProbandPoints(defaultpoints)",
            "ProbandCountedPoints",
            "Explanation",
        ],
        "rows": [
            [
                "T134-II-3",
                "Other variant type",
                "NM_001081550.2(THOC2):c.3034T>C",
                "Kumar R, et al., 2015, PMID: 26166480",
                "Score",
                "0.1 (0.1)",
                "0.1",
                "",
            ],
        ],
    },
    {
        "headers": [
            "Family (Proband) Label",
            "Reference (PMID)",
            "# Aff",
            "# Unaff",
            "LOD Score",
            "LOD Score Counted",
        ],
        "rows": [
            ["L22", "Kumar R, et al., 2015, PMID: 26166480", "6", "2", "Published:2.1", "Yes"]
        ],
    },
    {"headers": ["", "Power", "", "Statistics"], "rows": [["No matching records found"]]},
    {
        "headers": [
            "Label",
            "Experimental Category",
            "Reference",
            "Explanation",
            "Score Status",
            "Points (default points)",
            "Reason for Changed Score",
        ],
        "rows": [
            [
                "THO Complex Function",
                "Biochemical Function A",
                "Masuda S, et al., 2005, PMID: 15998806",
                "...",
                "Score",
                "0.5 (0.5)",
                "",
            ]
        ],
    },
    {"headers": ["", "Column", "Order"], "rows": [["Sort by", "X", "Asc"]]},  # control -> skipped
]


def test_parse_helpers() -> None:
    assert parse_pmid("Kumar R, et al., 2015, PMID: 26166480") == "26166480"
    assert parse_first_number("0.1 (0.1)") == 0.1
    assert parse_first_number("Published:2.1") == 2.1
    assert parse_first_number("N/A") is None


def test_parse_totals_from_headings() -> None:
    s = parse_totals(HEADINGS)
    assert s.case_level == 9.4  # proband counted points
    assert s.segregation == 8.1  # total LOD
    assert s.experimental_total == 4.5
    assert s.genetic_total is None  # printed as N/A


def test_label_table() -> None:
    assert label_table(["ProbandLabel", "VariantType"], []) == "case_level_variant"
    assert label_table(["LOD Score"], []) == "segregation"
    assert label_table(["Experimental Category"], []) == "experimental"
    assert label_table(["", "Column", "Order"], []) == "control"


def test_map_curation_tables_end_to_end() -> None:
    scores, genetic, experimental, structured = map_curation_tables(HEADINGS, TABLES)
    assert scores.experimental_total == 4.5
    # genetic = 1 variant row + 1 segregation row
    assert {r.category.split(":")[0] for r in genetic} == {"case_level", "segregation"}
    variant = next(r for r in genetic if r.category.startswith("case_level"))
    assert variant.label == "T134-II-3"
    assert variant.pmid == "26166480"
    assert variant.points == 0.1
    assert experimental[0].pmid == "15998806"
    assert experimental[0].points == 0.5
    # control table dropped; empty-state case-control dropped
    labels = {t["label"] for t in structured}
    assert "control" not in labels
    assert not any(
        "no matching records found" in " ".join(r).lower() for t in structured for r in t["rows"]
    )
