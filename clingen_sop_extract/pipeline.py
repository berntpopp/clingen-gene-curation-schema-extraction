"""Stage orchestration: acquire -> parse -> chunk -> extract -> build-kb.

Each stage reads the previous stage's on-disk artifact and writes its own, so
stages can be run independently and re-run cheaply. Heavy/optional dependencies
(LLM client, KB, scraper) are imported lazily inside their stage functions.
"""

from __future__ import annotations

import json
from pathlib import Path

from clingen_sop_extract.acquire import acquire_sop
from clingen_sop_extract.chunking.chunker import Chunker
from clingen_sop_extract.config import Settings, get_settings
from clingen_sop_extract.logging_config import get_logger
from clingen_sop_extract.models import Chunk, Document
from clingen_sop_extract.parsing.base import get_parser

logger = get_logger(__name__)


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run_parse(
    version: str, *, settings: Settings | None = None, url: str | None = None
) -> Document:
    """Parse the SOP PDF into a Document and persist document.json + markdown + tables."""
    settings = settings or get_settings()
    source = acquire_sop(version, url=url, settings=settings)

    parser = get_parser(settings.parser_backend, figure_dpi=settings.figure_dpi)
    doc = parser.parse(
        settings.raw_pdf_path(version), source, figures_dir=settings.figures_dir(version)
    )

    # Re-apply any committed vision figure descriptions so they survive re-parsing.
    from clingen_sop_extract.extraction.describe import annotate_markdown, apply_sidecar

    applied = apply_sidecar(doc, version, settings=settings)
    if applied:
        logger.info("figure_descriptions_applied", version=version, count=applied)

    _write_json(settings.document_path(version), doc.model_dump(mode="json"))

    # Per-table JSON for downstream/manual inspection.
    tables_dir = settings.tables_dir(version)
    for tbl in doc.tables:
        _write_json(tables_dir / f"{tbl.id}.json", tbl.model_dump(mode="json"))

    # Markdown via pymupdf4llm (best-effort; non-fatal if backend lacks it).
    write_md = getattr(parser, "write_markdown", None)
    if callable(write_md):
        write_md(settings.raw_pdf_path(version), settings.markdown_path(version))
        # Replace "picture omitted" placeholders with figure descriptions (from the sidecar).
        n_md = annotate_markdown(settings.markdown_path(version), doc.figures)
        if n_md:
            logger.info("markdown_figures_annotated", version=version, count=n_md)

    logger.info("parse_done", version=version, document=str(settings.document_path(version)))
    return doc


def load_document(version: str, *, settings: Settings | None = None) -> Document:
    settings = settings or get_settings()
    path = settings.document_path(version)
    if not path.exists():
        raise FileNotFoundError(f"No parsed document at {path}; run `parse` first.")
    return Document.model_validate_json(path.read_text(encoding="utf-8"))


def run_chunk(version: str, *, settings: Settings | None = None) -> list[Chunk]:
    """Chunk a parsed Document into chunks.jsonl."""
    settings = settings or get_settings()
    doc = load_document(version, settings=settings)
    chunks = Chunker().chunk(doc)

    out = settings.chunks_path(version)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for ch in chunks:
            fh.write(json.dumps(ch.model_dump(mode="json"), ensure_ascii=False) + "\n")
    logger.info("chunk_done", version=version, chunks=len(chunks), path=str(out))
    return chunks


def load_chunks(version: str, *, settings: Settings | None = None) -> list[Chunk]:
    settings = settings or get_settings()
    path = settings.chunks_path(version)
    if not path.exists():
        raise FileNotFoundError(f"No chunks at {path}; run `chunk` first.")
    return [
        Chunk.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def run_extract(version: str, *, settings: Settings | None = None) -> Path:
    """LLM rule extraction into a SopRuleSet JSON + gene-curator config (lazy import)."""
    from clingen_sop_extract.extraction.adapter import to_gene_curator_config
    from clingen_sop_extract.extraction.extractor import extract_rules

    settings = settings or get_settings()
    rule_set = extract_rules(version, settings=settings)
    out = settings.rules_path(version)
    _write_json(out, rule_set.model_dump(mode="json"))

    gc_path = out.parent / f"sop_{version}.gene_curator.json"
    _write_json(gc_path, to_gene_curator_config(rule_set))
    logger.info("extract_done", version=version, path=str(out), gene_curator=str(gc_path))
    return out


def run_describe(version: str, *, settings: Settings | None = None) -> int:
    """Vision-describe figures into document.json + sidecar (lazy import; needs LLM)."""
    from clingen_sop_extract.extraction.describe import describe_figures

    settings = settings or get_settings()
    descriptions = describe_figures(version, settings=settings)
    logger.info("describe_done", version=version, figures=len(descriptions))
    return len(descriptions)


def run_build_kb(version: str, *, settings: Settings | None = None) -> Path:
    """Build the SQLite RAG knowledge base (lazy import)."""
    from clingen_sop_extract.kb.builder import build_kb

    settings = settings or get_settings()
    path = build_kb(version, settings=settings)
    logger.info("build_kb_done", version=version, path=str(path))
    return path


def run_pipeline(
    version: str,
    *,
    settings: Settings | None = None,
    url: str | None = None,
    extract: bool = True,
    describe: bool = False,
) -> None:
    """Run parse -> (describe) -> chunk -> (extract) -> build-kb."""
    settings = settings or get_settings()
    run_parse(version, settings=settings, url=url)
    if describe:
        run_describe(version, settings=settings)
    run_chunk(version, settings=settings)
    if extract:
        run_extract(version, settings=settings)
    run_build_kb(version, settings=settings)
