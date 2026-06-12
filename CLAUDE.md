# CLAUDE.md

@AGENTS.md

Claude Code entrypoint only:

- `AGENTS.md` holds the shared repository instructions. Read it first.
- Keep Claude-specific notes here short.
- Run `make ci-local` before any handoff; it runs `lint-loc` (600-LOC per-file budget).
- `clingen_sop_extract/models/` is the shared contract. Before growing a module
  past ~500 lines, propose a cohesive split rather than letting it grow.
- LLM and network calls must stay injectable so unit tests run offline.
