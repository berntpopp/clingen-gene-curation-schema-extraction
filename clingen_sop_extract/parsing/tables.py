"""Table extraction with pdfplumber.

pdfplumber's ruling-line detection handles the SOP's bordered tables well. Each
table is kept both as cell rows and as rendered GitHub-flavoured markdown so the
RAG layer can embed it directly.
"""

from __future__ import annotations

from pathlib import Path

import pdfplumber

from clingen_sop_extract.models import BBox, Table


def _clean(cell: object) -> str:
    if cell is None:
        return ""
    return " ".join(str(cell).split())


def _to_markdown(header: list[str], rows: list[list[str]]) -> str:
    if not header and not rows:
        return ""
    width = max([len(header), *(len(r) for r in rows)])
    if width == 0:
        return ""
    head = header or [f"col{i + 1}" for i in range(width)]
    head = head + [""] * (width - len(head))
    lines = ["| " + " | ".join(head) + " |", "| " + " | ".join(["---"] * width) + " |"]
    for r in rows:
        padded = r + [""] * (width - len(r))
        lines.append("| " + " | ".join(padded) + " |")
    return "\n".join(lines)


def extract_tables(pdf_path: Path) -> list[Table]:
    """Extract all detectable tables from the PDF, in reading order."""
    tables: list[Table] = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for pno, page in enumerate(pdf.pages, start=1):
            found = page.find_tables()
            for ti, tbl in enumerate(found, start=1):
                raw = tbl.extract() or []
                cleaned = [[_clean(c) for c in row] for row in raw if any(_clean(c) for c in row)]
                if not cleaned:
                    continue
                # Heuristic: first row is a header if it has no empty cells.
                header: list[str] = []
                body = cleaned
                if cleaned and all(cell for cell in cleaned[0]):
                    header, body = cleaned[0], cleaned[1:]
                bbox = None
                if tbl.bbox:
                    x0, y0, x1, y1 = tbl.bbox
                    bbox = BBox(page=pno, x0=x0, y0=y0, x1=x1, y1=y1)
                tables.append(
                    Table(
                        id=f"table_p{pno:02d}_{ti:02d}",
                        page=pno,
                        header=header,
                        rows=body,
                        markdown=_to_markdown(header, body),
                        bbox=bbox,
                    )
                )
    return tables
