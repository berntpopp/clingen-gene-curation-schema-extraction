"""Acquire a SOP PDF and record its provenance manifest.

Downloading is idempotent: an existing PDF with a matching sha256 is reused.
The manifest captures the URL, hash, sizes, and timestamps so that every
downstream artifact can be traced back to an exact source document.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx

from clingen_sop_extract.config import Settings, get_settings
from clingen_sop_extract.logging_config import get_logger
from clingen_sop_extract.models import SourceMeta

logger = get_logger(__name__)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def acquire_sop(
    version: str,
    *,
    url: str | None = None,
    settings: Settings | None = None,
    force: bool = False,
) -> SourceMeta:
    """Ensure ``data/sop/<version>/raw/sop_<version>.pdf`` exists; write a manifest."""
    settings = settings or get_settings()
    pdf_path = settings.raw_pdf_path(version)
    manifest_path = settings.manifest_path(version)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    downloaded = False
    if pdf_path.exists() and not force:
        logger.info("sop_pdf_cached", version=version, path=str(pdf_path))
    elif url:
        downloaded = True
        logger.info("sop_pdf_download", version=version, url=url)
        with httpx.Client(timeout=settings.request_timeout_s, follow_redirects=True) as client:
            resp = client.get(url, headers={"User-Agent": settings.user_agent})
            resp.raise_for_status()
            pdf_path.write_bytes(resp.content)
    else:
        raise FileNotFoundError(
            f"No PDF at {pdf_path} and no --url provided to download SOP {version}."
        )

    digest = sha256_file(pdf_path)
    # Preserve the original retrieval timestamp on cached re-runs (avoids spurious
    # manifest diffs); only refresh it when we actually downloaded.
    retrieved_at = datetime.now(UTC).isoformat()
    if not downloaded and manifest_path.exists():
        prior = json.loads(manifest_path.read_text(encoding="utf-8"))
        if prior.get("sha256") == digest and prior.get("retrieved_at"):
            retrieved_at = prior["retrieved_at"]
            url = url or prior.get("url")

    source = SourceMeta(
        sop_version=version,
        url=url,
        sha256=digest,
        retrieved_at=retrieved_at,
        title=f"ClinGen Gene-Disease Validity SOP {version}",
    )

    manifest = {
        **source.model_dump(),
        "pdf_path": str(pdf_path.relative_to(settings.data_dir.parent)),
        "bytes": pdf_path.stat().st_size,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    logger.info("sop_manifest_written", version=version, sha256=digest[:12])
    return source
