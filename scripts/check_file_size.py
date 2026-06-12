#!/usr/bin/env python3
"""Enforce a per-file line budget across the package.

Default cap is 600 lines per module. Files listed in ``.loc-allowlist`` (one
``path:ceiling`` per line) are grandfathered at their recorded ceiling: they may
shrink but never grow past it. See AGENTS.md "File Size Discipline".
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BUDGET = 600
SCANNED_ROOTS = ("clingen_sop_extract", "scripts")
ALLOWLIST = REPO_ROOT / ".loc-allowlist"


def load_allowlist() -> dict[str, int]:
    ceilings: dict[str, int] = {}
    if not ALLOWLIST.exists():
        return ceilings
    for raw in ALLOWLIST.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        path, _, ceiling = line.partition(":")
        ceilings[path.strip()] = int(ceiling.strip())
    return ceilings


def count_lines(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def main() -> int:
    ceilings = load_allowlist()
    violations: list[str] = []

    for root in SCANNED_ROOTS:
        base = REPO_ROOT / root
        if not base.exists():
            continue
        for py in sorted(base.rglob("*.py")):
            rel = py.relative_to(REPO_ROOT).as_posix()
            budget = ceilings.get(rel, DEFAULT_BUDGET)
            loc = count_lines(py)
            if loc > budget:
                kind = "allowlist ceiling" if rel in ceilings else "default budget"
                violations.append(f"  {rel}: {loc} lines > {budget} ({kind})")

    if violations:
        print("File size budget exceeded:")
        print("\n".join(violations))
        print("\nSplit the module or raise its ceiling in .loc-allowlist (with rationale).")
        return 1

    print("File size budget OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
