"""Command-line interface for the extraction pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from clingen_sop_extract.config import get_settings
from clingen_sop_extract.logging_config import configure_logging

app = typer.Typer(
    add_completion=False,
    help="Extract the ClinGen Gene-Disease Validity SOP into rules JSON + a RAG knowledge base.",
    no_args_is_help=True,
)

VersionOpt = Annotated[str, typer.Option("--version", "-v", help="SOP version label, e.g. v12.")]
SOP_V12_URL = (
    "https://clinicalgenome.org/site/assets/files/10876/"
    "gene_disease_validity_standard_operating_procedures-_version_12.pdf"
)


@app.callback()
def _main(log_level: str = typer.Option("INFO", help="Logging level.")) -> None:
    configure_logging(log_level)


@app.command()
def acquire(
    version: VersionOpt = "v12",
    url: Annotated[str | None, typer.Option(help="PDF URL (required if not cached).")] = None,
) -> None:
    """Download the SOP PDF and write its provenance manifest."""
    from clingen_sop_extract.acquire import acquire_sop

    src = acquire_sop(version, url=url or (SOP_V12_URL if version == "v12" else None))
    typer.echo(f"Acquired SOP {version}: sha256={src.sha256}")


@app.command()
def parse(
    version: VersionOpt = "v12",
    url: Annotated[str | None, typer.Option(help="PDF URL if not cached.")] = None,
) -> None:
    """Parse the SOP PDF into document.json + markdown + tables + figures."""
    from clingen_sop_extract.pipeline import run_parse

    doc = run_parse(version, url=url or (SOP_V12_URL if version == "v12" else None))
    typer.echo(
        f"Parsed {len(doc.pages)} pages: {len(doc.sections)} sections, "
        f"{len(doc.tables)} tables, {len(doc.figures)} figures."
    )


@app.command()
def chunk(version: VersionOpt = "v12") -> None:
    """Chunk a parsed Document into chunks.jsonl for RAG."""
    from clingen_sop_extract.pipeline import run_chunk

    chunks = run_chunk(version)
    typer.echo(f"Wrote {len(chunks)} chunks.")


@app.command()
def extract(version: VersionOpt = "v12") -> None:
    """LLM rule extraction into rules/sop_<version>.rules.json (needs ANTHROPIC_API_KEY)."""
    from clingen_sop_extract.pipeline import run_extract

    out = run_extract(version)
    typer.echo(f"Wrote rules: {out}")


@app.command()
def describe(version: VersionOpt = "v12") -> None:
    """Vision-describe figures (alt-text for RAG) into document.json + sidecar (needs ANTHROPIC_API_KEY)."""
    from clingen_sop_extract.pipeline import run_describe

    n = run_describe(version)
    typer.echo(f"Described {n} figures.")


@app.command("build-kb")
def build_kb(version: VersionOpt = "v12") -> None:
    """Build the SQLite RAG knowledge base."""
    from clingen_sop_extract.pipeline import run_build_kb

    out = run_build_kb(version)
    typer.echo(f"Built knowledge base: {out}")


@app.command()
def pipeline(
    version: VersionOpt = "v12",
    url: Annotated[str | None, typer.Option(help="PDF URL if not cached.")] = None,
    skip_extract: Annotated[bool, typer.Option(help="Skip the LLM extraction stage.")] = False,
    describe: Annotated[
        bool, typer.Option(help="Also vision-describe figures (needs ANTHROPIC_API_KEY).")
    ] = False,
) -> None:
    """Run parse -> (describe) -> chunk -> (extract) -> build-kb end to end."""
    from clingen_sop_extract.pipeline import run_pipeline

    run_pipeline(
        version,
        url=url or (SOP_V12_URL if version == "v12" else None),
        extract=not skip_extract,
        describe=describe,
    )
    typer.echo(f"Pipeline complete for {version}.")


@app.command()
def scrape(
    sop: Annotated[str | None, typer.Option(help="Filter by SOP label, e.g. SOP12.")] = None,
    limit: Annotated[int, typer.Option(help="Max curations to fetch.")] = 25,
    detail: Annotated[
        bool, typer.Option(help="Also fetch expand detail (evidence summary).")
    ] = True,
    playwright: Annotated[
        bool,
        typer.Option(
            help="Render detail pages to extract structured scoring tables (needs browser)."
        ),
    ] = False,
) -> None:
    """Scrape example gene-validity curations from ClinGen.

    With --playwright, also extracts the per-curation structured scoring tables
    (variant/segregation/experimental evidence + totals) from the rendered page.
    """
    from clingen_sop_extract.scraping.harvest import harvest_curations

    n = harvest_curations(sop=sop, limit=limit, with_detail=detail, use_playwright=playwright)
    typer.echo(f"Saved {n} curations to {get_settings().curations_dir()}")


@app.command("export-schemas")
def export_schemas_cmd(
    out_dir: Annotated[Path | None, typer.Option(help="Output dir (default schemas/).")] = None,
) -> None:
    """Export JSON Schema artifacts for the public models."""
    from clingen_sop_extract.schema_export import export_schemas

    paths = export_schemas(out_dir or get_settings().schemas_dir)
    typer.echo("Exported: " + ", ".join(p.name for p in paths))


@app.command()
def diff(
    from_version: Annotated[str, typer.Option("--from", help="Baseline version.")],
    to_version: Annotated[str, typer.Option("--to", help="New version.")],
) -> None:
    """Diff two extracted rule sets (categories, points, classifications)."""
    from clingen_sop_extract.extraction.diff import diff_rule_sets

    report = diff_rule_sets(from_version, to_version)
    typer.echo(report)


if __name__ == "__main__":
    app()
