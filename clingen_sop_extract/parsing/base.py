"""Parser protocol and backend factory.

A parser turns a SOP PDF into a ``Document``. The default backend is PyMuPDF;
``docling`` may be added later behind the same protocol without touching
downstream stages.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from clingen_sop_extract.models import Document, SourceMeta


class Parser(Protocol):
    """Turns a SOP PDF into a structured :class:`Document`."""

    def parse(self, pdf_path: Path, source: SourceMeta, *, figures_dir: Path) -> Document:
        """Parse ``pdf_path`` and write figure images into ``figures_dir``."""
        ...


def get_parser(backend: str, *, figure_dpi: int = 200) -> Parser:
    """Return a parser for the named backend (``pymupdf`` default)."""
    if backend == "pymupdf":
        from clingen_sop_extract.parsing.pymupdf_parser import PyMuPDFParser

        parser: Parser = PyMuPDFParser(figure_dpi=figure_dpi)
        return parser
    if backend == "docling":
        # Higher-fidelity optional backend; not yet implemented. The PyMuPDF
        # backend already captures text, tables, and rendered matrices.
        raise NotImplementedError(
            "The 'docling' parser backend is not implemented yet; use 'pymupdf'."
        )
    raise ValueError(f"Unknown parser backend: {backend!r} (expected 'pymupdf' or 'docling').")
