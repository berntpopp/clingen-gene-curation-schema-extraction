"""Section detection driven by the SOP's own Table of Contents.

The SOP PDF has no embedded outline, but it prints a Table of Contents on the
first pages. In PyMuPDF's reading order the entries come out as a title line
followed by a page-number line, so we pair them. Page numbers are sanitised
against the document length (the extractor occasionally concatenates a stray
digit, e.g. ``28`` -> ``289``). This is preferred over fragile font-size
heuristics because it uses the document's own structure and ports across versions.
"""

from __future__ import annotations

import re

from clingen_sop_extract.models import Section

_RUNNING_HEADER = "clingen gene curation sop"
_FIGURE_RE = re.compile(r"^(Figure|Table)\s+\d+", re.IGNORECASE)
_NUM_RE = re.compile(r"^\d{1,4}$")


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug or "section"


def _sanitize_page(value: int, *, max_page: int) -> int:
    """Trim stray trailing digits so the page fits within the document."""
    text = str(value)
    while int(text) > max_page and len(text) > 1:
        text = text[:-1]
    return max(1, min(max_page, int(text)))


def _is_title_line(line: str) -> bool:
    if len(line) < 3 or _NUM_RE.match(line):
        return False
    if line.lower() in {_RUNNING_HEADER, "table of contents"}:
        return False
    return any(c.isalpha() for c in line)


def parse_toc(
    pages_text: list[str], *, page_count: int, max_toc_pages: int = 3
) -> list[tuple[str, int, int]]:
    """Extract ``(title, page, level)`` tuples from the TOC pages.

    Entries appear as a title line immediately followed by its page-number line.
    ``level`` is 1 for ALL-CAPS top-level sections and appendices, else 2.
    """
    entries: list[tuple[str, int, int]] = []
    seen: set[str] = set()

    # Find where the TOC begins so we don't pair title-page noise (e.g. "Version 12").
    lines: list[str] = []
    started = False
    for raw in pages_text[:max_toc_pages]:
        for ln in raw.splitlines():
            stripped = " ".join(ln.split())
            if not stripped:
                continue
            if stripped.lower() == "table of contents":
                started = True
                continue
            if started:
                lines.append(stripped)

    i = 0
    while i < len(lines) - 1:
        title, nxt = lines[i], lines[i + 1]
        if _is_title_line(title) and _NUM_RE.match(nxt):
            title = re.sub(r"\s+\.+\s*$", "", title).strip(" .")
            page = _sanitize_page(int(nxt), max_page=page_count)
            key = title.lower()
            if key not in seen:
                is_figure = bool(_FIGURE_RE.match(title))
                is_appendix = title.upper().startswith("APPENDIX")
                is_upper = title == title.upper() and any(c.isalpha() for c in title)
                level = 1 if (is_upper or is_appendix) and not is_figure else 2
                entries.append((title, page, level))
                seen.add(key)
            i += 2
            continue
        i += 1
    return entries


def build_sections(
    toc: list[tuple[str, int, int]], *, page_count: int, page_offset: int = 0
) -> list[Section]:
    """Turn TOC entries into ``Section`` objects with contiguous page ranges.

    Figure/Table TOC entries are dropped here: they are captured independently by
    the figure detector and would otherwise pollute section/block attribution.
    """
    toc = [e for e in toc if not _FIGURE_RE.match(e[0])]
    ordered = sorted(toc, key=lambda e: e[1])
    sections: list[Section] = []
    level1_stack: list[str] = []

    for i, (title, printed_page, level) in enumerate(ordered):
        phys = max(1, min(page_count, printed_page + page_offset))
        next_phys = page_count
        for _next_title, next_printed, _next_level in ordered[i + 1 :]:
            cand = max(1, min(page_count, next_printed + page_offset))
            if cand > phys:
                next_phys = cand - 1
                break

        if level == 1:
            level1_stack = [title]
            path = [title]
        else:
            path = [*level1_stack, title] if level1_stack else [title]

        sections.append(
            Section(
                id=_slugify(title),
                title=title,
                level=level,
                page_start=phys,
                page_end=max(phys, next_phys),
                path=path,
            )
        )
    return sections
