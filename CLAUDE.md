# CLAUDE.md

Instructions for Claude Code-style agents working in this repository.

## Read First

1. `AGENTS.md`
2. `README.md`
3. `docs/v2-production-readiness-audit.md`
4. `docs/v2-architecture.md`
5. `docs/v2-noob-codebase-walkthrough.md`
6. `docs/next-session-real-client-verification-prompt.md` when starting sandbox verification work

The current source of truth for "what is left before production" is:

```text
docs/v2-production-readiness-audit.md
```

The handoff prompt for the next sandbox-verification session is:

```text
docs/next-session-real-client-verification-prompt.md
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
- source crash-recovery journal and `mbr source recover`
- HTTP server command with bearer auth, request IDs, and structured error envelopes
- official MCP SDK stdio server command
- derived evidence hash index and `mbr evidence audit`
- inspect commands for build, packet, and session state
- focused pytest suite
- dogfood report

Not production-done:

- no CI/pre-commit gate
- no live-provider integration verification
- no Anthropic live proposer
- no full retention/deletion workflow for already-persisted content
- no IR migrations
- no full verification queue workflow
- no real Codex HTTP attachment verification yet
- no real Claude Code MCP attachment verification yet
- no per-kind artifact schemas beyond the generic artifact envelope

## Recommended Next Task

Start with real sandbox client verification.

Best next slice:

1. Point a real Codex-compatible client at `mbr serve --http`.
2. Point a real Claude Code MCP client at `mbr serve --mcp`.
3. Update `docs/sandbox-quickstart.md` with exact verified setup.
4. Fix only concrete client-integration bugs found during verification.
5. Then move to CI/pre-commit, retention tombstones, IR migrations, and live-provider verification.

## Commands

Use the local venv if present:

```bash
PATH="$PWD/.venv/bin:$PATH" make test
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make typecheck
PATH="$PWD/.venv/bin:$PATH" make docs-check
PATH="$PWD/.venv/bin:$PATH" make architecture-sim
```

Dogfood is allowed, but generated `.memory-dogfood/` stays ignored:

```bash
PATH="$PWD/.venv/bin:$PATH" make dogfood
```

## Git

The repo has been initialized on branch `main`.

Do not make the first commit unless explicitly asked. When committing later, keep generated outputs out of git.
