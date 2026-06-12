"""Export JSON Schema artifacts for the public models.

The exported schemas are committed under ``schemas/`` so that consumers (and the
``gene-curator`` app) can validate documents and so SOP-schema evolution is
diffable in version control.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from clingen_sop_extract.models import Chunk, Curation, Document, SopRuleSet

_EXPORTS: dict[str, type[BaseModel]] = {
    "sop_rule_set": SopRuleSet,
    "document": Document,
    "chunk": Chunk,
    "curation": Curation,
}


def export_schemas(out_dir: Path) -> list[Path]:
    """Write one ``<name>.schema.json`` per public model into ``out_dir``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, model in _EXPORTS.items():
        schema = model.model_json_schema()
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        schema["title"] = name
        path = out_dir / f"{name}.schema.json"
        path.write_text(json.dumps(schema, indent=2, sort_keys=False) + "\n", encoding="utf-8")
        written.append(path)
    return written
