"""Runtime configuration and on-disk layout for the extraction pipeline.

Paths are resolved relative to the repository's ``data/`` tree so that every
stage reads and writes a predictable, version-scoped location. Settings can be
overridden via environment variables prefixed ``CLINGEN_SOP_`` or a ``.env`` file.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo root = two levels up from this file (clingen_sop_extract/config.py).
REPO_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Pipeline settings. Override with env vars (prefix ``CLINGEN_SOP_``)."""

    model_config = SettingsConfigDict(
        env_prefix="CLINGEN_SOP_",
        env_file=".env",
        extra="ignore",
    )

    # --- Filesystem layout ---
    data_dir: Path = Field(default=REPO_ROOT / "data")
    schemas_dir: Path = Field(default=REPO_ROOT / "schemas")

    # --- Parsing ---
    parser_backend: str = Field(default="pymupdf", description="pymupdf | docling")
    figure_dpi: int = Field(default=200, description="Render DPI for page/figure images.")

    # --- LLM rule extraction ---
    llm_provider: str = Field(default="anthropic", description="anthropic (vision-capable).")
    llm_model: str = Field(
        default="claude-opus-4-8",
        description="Vision-capable extraction model. Override with CLINGEN_SOP_LLM_MODEL.",
    )
    llm_max_tokens: int = Field(default=32000)
    llm_effort: str = Field(
        default="high", description="output_config effort: low|medium|high|max."
    )
    anthropic_api_key: str | None = Field(
        default=None, description="Falls back to ANTHROPIC_API_KEY."
    )

    # --- ClinGen scraping ---
    clingen_base_url: str = Field(default="https://search.clinicalgenome.org")
    request_timeout_s: float = Field(default=30.0)
    request_delay_s: float = Field(default=0.5, description="Politeness delay between requests.")
    user_agent: str = Field(
        default="clingen-sop-extract/0.1 (research; +https://github.com/)",
    )
    playwright_channel: str | None = Field(
        default=None,
        description="Browser channel for Playwright (e.g. 'chrome'); None = bundled Chromium.",
    )

    # --- Knowledge base ---
    enable_embeddings: bool = Field(default=False)
    embedding_model: str = Field(default="sentence-transformers/all-MiniLM-L6-v2")

    # ---- Derived, version-scoped paths ----
    def sop_dir(self, version: str) -> Path:
        return self.data_dir / "sop" / version

    def raw_pdf_path(self, version: str) -> Path:
        return self.sop_dir(version) / "raw" / f"sop_{version}.pdf"

    def interim_dir(self, version: str) -> Path:
        return self.sop_dir(version) / "interim"

    def document_path(self, version: str) -> Path:
        return self.interim_dir(version) / "document.json"

    def markdown_path(self, version: str) -> Path:
        return self.sop_dir(version) / "markdown" / f"sop_{version}.md"

    def figures_dir(self, version: str) -> Path:
        return self.sop_dir(version) / "figures"

    def figure_descriptions_path(self, version: str) -> Path:
        # Committed sidecar (outside the gitignored figures/ dir) so vision
        # descriptions persist even when the parse artifacts are regenerated.
        return self.sop_dir(version) / "figure_descriptions.json"

    def tables_dir(self, version: str) -> Path:
        return self.sop_dir(version) / "tables"

    def chunks_path(self, version: str) -> Path:
        return self.sop_dir(version) / "chunks.jsonl"

    def rules_path(self, version: str) -> Path:
        return self.sop_dir(version) / "rules" / f"sop_{version}.rules.json"

    def manifest_path(self, version: str) -> Path:
        return self.sop_dir(version) / "manifest.json"

    def kb_path(self, version: str) -> Path:
        return self.sop_dir(version) / f"sop_kb_{version}.sqlite"

    def curations_dir(self) -> Path:
        return self.data_dir / "curations"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
