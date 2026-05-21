# CLAUDE.md

Instructions for Claude Code-style agents working in this repository.

## Read First

1. `AGENTS.md`
2. `README.md`
3. `docs/v2-production-readiness-audit.md`
4. `docs/v2-architecture.md`
5. `docs/v2-noob-codebase-walkthrough.md`
6. `docs/next-session-production-prompt.md` when starting production-hardening work

The current source of truth for "what is left before production" is:

```text
docs/v2-production-readiness-audit.md
```

The handoff prompt for a fresh production-hardening session is:

```text
docs/next-session-production-prompt.md
```

## Core Rules

- Evidence is append-only.
- Artifact JSON is canonical.
- Markdown, reports, SQLite IR, runtime sessions, and packets are derived.
- Do not mutate canonical artifact JSON outside `ArtifactPatch` / `ArtifactOps`.
- Keep adapters outside core semantics.
- Do not make one provider, IDE, harness, or prompt format mandatory.
- Do not commit generated memory roots, caches, venvs, build outputs, or dogfood runtime state.

## Current State

This repo is a working local MBR V2 MVP, not production-done.

Implemented:

- evidence/source/compiler/IR/runtime layers
- CLI and Python API
- HTTP adapter boundary
- MCP local registry
- harness translators
- fake daemon proposer
- hosted OpenAI, OpenRouter, generic OpenAI-compatible, and local/Ollama-compatible daemon proposer paths
- provider fake-transport tests and bounded validator-feedback repair loop
- public runtime Sculptor operations and verification queue lifecycle
- pre-append obvious-secret redaction records
- focused pytest suite
- dogfood report

Not production-done:

- no CI/pre-commit gate
- no live-provider integration verification
- no Anthropic live proposer
- no official MCP SDK server process
- no HTTP auth, request IDs, or structured error envelope
- no full retention/deletion workflow for already-persisted content
- no crash-recovery journal
- no IR migrations
- no full verification queue workflow
- no per-kind artifact schemas beyond the generic artifact envelope

## Recommended Next Task

Start with P0 items from `docs/v2-production-readiness-audit.md`.

Best first implementation slice:

1. Add source commit crash-recovery journal or recovery command.
2. Add HTTP auth/request IDs/structured errors.
3. Wire official MCP SDK server process.
4. Add live-provider verification on a controlled model matrix.
5. Add retention audit/redaction tombstone commands for already-persisted content.

## Commands

Use the local venv if present:

```bash
PATH="$PWD/.venv/bin:$PATH" make test
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make typecheck
PATH="$PWD/.venv/bin:$PATH" make docs-check
```

Dogfood is allowed, but generated `.memory-dogfood/` stays ignored:

```bash
PATH="$PWD/.venv/bin:$PATH" make dogfood
```

## Git

The repo has been initialized on branch `main`.

Do not make the first commit unless explicitly asked. When committing later, keep generated outputs out of git.
