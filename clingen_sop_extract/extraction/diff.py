"""Diff two extracted rule sets so SOP evolution is visible.

Compares classifications, score caps, and the flattened evidence-category tree
(by stable id) between two versions, and renders a readable change report.
"""

from __future__ import annotations

from clingen_sop_extract.config import Settings, get_settings
from clingen_sop_extract.models import SopRuleSet


def _load(version: str, settings: Settings) -> SopRuleSet:
    path = settings.rules_path(version)
    if not path.exists():
        raise FileNotFoundError(f"No rules at {path}; run `extract --version {version}` first.")
    return SopRuleSet.model_validate_json(path.read_text(encoding="utf-8"))


def _category_index(
    rs: SopRuleSet,
) -> dict[str, tuple[float | None, tuple[float, float] | None, float | None]]:
    out = {}
    for c in rs.all_categories():
        rng = (c.range.min, c.range.max) if c.range else None
        out[c.id] = (c.default_points, rng, c.max_points)
    return out


def diff_rule_sets(from_version: str, to_version: str, *, settings: Settings | None = None) -> str:
    """Return a human-readable diff between two extracted rule sets."""
    settings = settings or get_settings()
    a, b = _load(from_version, settings), _load(to_version, settings)
    lines: list[str] = [f"# SOP rule diff: {from_version} -> {to_version}", ""]

    # Score caps
    lines.append("## Score caps")
    for field in (
        "genetic_max",
        "experimental_max",
        "total_max",
        "per_proband_max",
        "segregation_max",
        "case_control_max",
    ):
        va, vb = getattr(a.score_caps, field), getattr(b.score_caps, field)
        if va != vb:
            lines.append(f"- {field}: {va} -> {vb}")
    if lines[-1] == "## Score caps":
        lines.append("- (no changes)")

    # Classifications
    lines.append("\n## Classifications")
    ca = {c.id: c for c in a.classifications}
    cb = {c.id: c for c in b.classifications}
    for cid in sorted(set(ca) | set(cb)):
        if cid not in ca:
            lines.append(f"- + added: {cid}")
        elif cid not in cb:
            lines.append(f"- - removed: {cid}")
        else:
            pra, prb = ca[cid].point_range, cb[cid].point_range
            ra = (pra.min, pra.max) if pra else None
            rb = (prb.min, prb.max) if prb else None
            if ra != rb:
                lines.append(f"- ~ {cid}: point_range {ra} -> {rb}")
    if lines[-1] == "## Classifications":
        lines.append("- (no changes)")

    # Evidence categories
    lines.append("\n## Evidence categories")
    ia, ib = _category_index(a), _category_index(b)
    for cid in sorted(set(ia) | set(ib)):
        if cid not in ia:
            lines.append(f"- + added: {cid} = {ib[cid]}")
        elif cid not in ib:
            lines.append(f"- - removed: {cid}")
        elif ia[cid] != ib[cid]:
            lines.append(f"- ~ {cid}: (default,range,cap) {ia[cid]} -> {ib[cid]}")
    if lines[-1] == "## Evidence categories":
        lines.append("- (no changes)")

    return "\n".join(lines) + "\n"
