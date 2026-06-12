"""Turn a parsed :class:`Document` into citable RAG :class:`Chunk` units.

Strategy:
- Prose/list blocks within a section are packed into chunks of a target size,
  carrying the section path and page span. A heading starts a new chunk.
- Each table becomes its own chunk (markdown text), each figure a chunk
  (label + caption + image pointer). Matrix figures are noted as scoring matrices.

Every chunk keeps a human-readable ``citation`` so retrieved answers can be grounded.
"""

from __future__ import annotations

import re

from clingen_sop_extract.models import Block, Chunk, Document, Section

_TARGET_CHARS = 1400
_DEFINITION_RE = re.compile(r"^[A-Z][\w /()-]{1,60}\s*[:\u2013\u2014-]\s+\S")


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _citation(version: str, section_path: list[str], page_start: int, page_end: int | None) -> str:
    where = " > ".join(section_path) if section_path else "SOP"
    pages = (
        f"p.{page_start}"
        if not page_end or page_end == page_start
        else f"pp.{page_start}-{page_end}"
    )
    return f"ClinGen Gene Curation SOP {version}, {where} ({pages})"


def _classify_prose(text: str) -> str:
    return "definition" if _DEFINITION_RE.match(text.strip()) else "prose"


class Chunker:
    """Builds chunks from a Document."""

    def __init__(self, *, target_chars: int = _TARGET_CHARS) -> None:
        self.target_chars = target_chars

    def chunk(self, doc: Document) -> list[Chunk]:
        version = doc.source.sop_version
        block_by_id = {b.id: b for b in doc.blocks}
        chunks: list[Chunk] = []

        for sec in doc.sections:
            blocks = [block_by_id[bid] for bid in sec.block_ids if bid in block_by_id]
            chunks.extend(self._chunk_section(version, sec, blocks))

        chunks.extend(self._table_chunks(doc, version))
        chunks.extend(self._figure_chunks(doc, version))
        return chunks

    def _chunk_section(self, version: str, sec: Section, blocks: list[Block]) -> list[Chunk]:
        out: list[Chunk] = []
        buf: list[Block] = []
        seq = 0

        def flush() -> None:
            nonlocal seq, buf
            if not buf:
                return
            text = "\n".join(b.text for b in buf).strip()
            if text:
                pages = [b.page for b in buf]
                ps, pe = min(pages), max(pages)
                cid = f"{version}:{sec.id}:{seq:04d}"
                out.append(
                    Chunk(
                        id=cid,
                        sop_version=version,
                        kind=_classify_prose(text),
                        title=sec.title,
                        text=text,
                        section_path=sec.path,
                        page_start=ps,
                        page_end=pe if pe != ps else None,
                        token_estimate=_estimate_tokens(text),
                        citation=_citation(version, sec.path, ps, pe),
                    )
                )
                seq += 1
            buf = []

        running = 0
        for blk in blocks:
            if blk.kind == "heading" and buf:
                flush()
                running = 0
            buf.append(blk)
            running += len(blk.text)
            if running >= self.target_chars:
                flush()
                running = 0
        flush()
        return out

    def _table_chunks(self, doc: Document, version: str) -> list[Chunk]:
        out: list[Chunk] = []
        for tbl in doc.tables:
            sec = doc.section_for_page(tbl.page)
            path = sec.path if sec else []
            text = (f"{tbl.caption}\n\n" if tbl.caption else "") + (tbl.markdown or "")
            if not text.strip():
                continue
            out.append(
                Chunk(
                    id=f"{version}:table:{tbl.id}",
                    sop_version=version,
                    kind="table",
                    title=tbl.caption or (sec.title if sec else None),
                    text=text.strip(),
                    section_path=path,
                    page_start=tbl.page,
                    table_id=tbl.id,
                    token_estimate=_estimate_tokens(text),
                    citation=_citation(version, path, tbl.page, None),
                )
            )
        return out

    def _figure_chunks(self, doc: Document, version: str) -> list[Chunk]:
        out: list[Chunk] = []
        for fig in doc.figures:
            sec = doc.section_for_page(fig.page)
            path = sec.path if sec else []
            label = fig.label or fig.id
            descriptor = "scoring matrix" if fig.is_matrix else "figure"
            caption = fig.caption or ""
            head = f"{label}: {caption}".strip(": ") or f"{label} ({descriptor})"
            # Prefer the vision description for retrieval; fall back to caption only.
            body = fig.description or f"[{descriptor}, see image]"
            text = f"{head}\n{body}" if fig.description else f"{head} {body}"
            out.append(
                Chunk(
                    id=f"{version}:figure:{fig.id}",
                    sop_version=version,
                    kind="figure",
                    title=label,
                    text=text,
                    section_path=path,
                    page_start=fig.page,
                    figure_id=fig.id,
                    image_path=fig.image_path,
                    token_estimate=_estimate_tokens(text),
                    citation=_citation(version, path, fig.page, None),
                )
            )
        return out
