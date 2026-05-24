# MBR V2 Production Readiness Audit

Date: 2026-05-23

This document answers: what work is left, and why the current repo should not yet be called production-done.

## Verdict

Current MBR V2 is a working local core and library slice, not a production service.

It has the right architecture boundaries:

```text
append-only evidence
  -> ArtifactPatch / ArtifactOps
  -> canonical artifact JSON
  -> compiled markdown / reports
  -> SQLite IR
  -> runtime context packets
  -> adapters
```

The remaining work is mostly about hardening: real provider behavior, retries, retention, crash recovery, migrations, HTTP/MCP server operation, security, broader testing, benchmarks, and operational packaging.

## What Is Working Now

- Python package layout under `src/mbr`.
- Append-only evidence events, spans, blob records, content hashes, and writer lock.
- Canonical source artifacts with branch refs, patch queues, accepted/rejected patches, commit log, and build IDs.
- ArtifactOps for create, add claim, update claim, supersede claim, mark stale, quarantine, add link, remove link, and reject as noise.
- Deterministic compiler outputs: index, project state, current task when present, per-kind markdown, stale report, contradiction report, manifest, and time links.
- SQLite IR with claims, entities, artifacts, evidence spans, temporal edges, FTS5, provenance, activation explanation, contradiction query, and blast-radius query.
- Runtime sessions, activation graph, active/cold/quarantine sets, sculptor operations in code, verification flags, and context packets.
- CLI and Python API.
- HTTP adapter boundary using FastAPI when optional dependencies are installed.
- MCP registry with concrete callable tools.
- Generic, Codex, Claude Code, Aider, and SWE-agent event translators.
- Fake deterministic daemon proposer.
- OpenAI-compatible proposer path for hosted OpenAI, custom endpoints, and local OpenAI-compatible servers.
- Dogfood report and focused pytest coverage.

## Why It Is Not Production-Done

### 1. Live Daemon Is Usable But Not Hardened

Current code supports `fake`, `openai`, `openrouter`, `openai-compatible`, and `local` daemon backends.

Closed in the latest hardening pass:

- OpenRouter is now first-class with `OPENROUTER_API_KEY`, `MBR_DAEMON_BACKEND=openrouter`, optional `MBR_DAEMON_SITE_URL`, optional `MBR_DAEMON_APP_TITLE`, and provider headers.
- Generic OpenAI-compatible and local/Ollama-compatible backends use the same provider boundary and fake-transport tests.
- Hosted OpenAI uses JSON schema structured output.
- Provider responses are parsed and Pydantic-validated locally as `ArtifactPatch`.
- CLI proposal uses a bounded validator-feedback repair loop and persists failed proposal metadata without mutating canonical source.
- Provider config checks redact API keys.
- Offline fake-transport tests cover valid output, invalid JSON, invalid patch shape, missing triggering evidence citation, and repair retry.

Not production-ready yet:

- No live OpenAI or local-model integration test has been run in this repo.
- No provider-specific handling for rate limits, refusal formats, partial output, or schema-mode incompatibilities.
- `AnthropicToolUseProposer` is still a boundary and raises `AdapterUnavailable`.
- Local model behavior is endpoint-compatible only; no model prompt quality benchmark exists.
- The daemon can propose patches, but there is no long-running daemon worker process, queue, or background scheduler.

Production bar:

- Fake transport tests.
- Mock HTTP tests.
- Optional skipped live-provider tests.
- Retry/repair loop using validator errors.
- Provider capability matrix.
- Clear daemon process mode with logs, metrics, and graceful failure.

### 2. Evidence Retention And Redaction Are Placeholders

Current evidence is append-only, which is correct for source truth.

Closed in the latest hardening pass:

- Evidence duplicate detection uses derived `evidence/hash-index.json` instead of scanning `events.jsonl` on every append.
- `mbr evidence audit` rebuilds and verifies the hash index from append-only evidence.
- Obvious API keys and bearer tokens are scanned before evidence append.
- Default policy redacts content before persistence and records `evidence/redactions.jsonl` metadata with original/redacted hashes and finding kinds.
- Manual redaction records can be appended through the CLI without rewriting `events.jsonl`.

Not production-ready yet:

- `RetentionPolicy` now documents secret redaction behavior, but full retention deletion is still deferred.
- There is no redaction tombstone operation for already-persisted content beyond append-only records.
- There is no full integrity audit command for spans, blob records, redactions, and cross-file references.
- PII scanning is not implemented; only obvious secret formats are handled.

Production bar:

- Explicit retention/redaction commands.
- Redaction records that preserve IDs, hashes, timestamps, and reason.
- Integrity verification command.
- Secret/PII redaction hook before append.

### 3. Source Commits Need Crash-Recovery Hardening

Current source apply uses a per-transaction journal under `source/journal/`. Each `SourceRepository.apply_patch` call writes a `SourceTransaction` record before every destructive step (`validated → source_written → compiled → ref_written → commit_logged → accepted_patch_written → committed`) and moves the record into `source/journal/.completed/` on success.

Closed in this hardening pass:

- `SourceTransaction` journal records every stage transition with atomic JSON writes.
- `_replace_branch_artifacts` is rollback-safe via a `branch_base.backup-<tx_id>` rename; the backup is removed only after the journal records `committed`.
- `mbr source recover [--dry-run]` (and `SourceRepository.recover_transactions`) classifies in-flight entries as rollbackable (early stages — restore the backup), replayable (late stages — finish the remaining ref/commit/accepted-patch writes idempotently), or `requires_human` (corrupt JSON, untouched on disk).
- Replay is idempotent: `_append_commit_if_missing` scans the log before appending, and `_copy_proposed_to_accepted` uses `atomic_write_json`.

Not production-ready yet:

- No fsync discipline for commit-critical files beyond what `atomic_write_json` already does.
- No stress tests for multiple writers or interrupted writes under load.
- Branch support exists but merge/rebase/conflict flows do not.
- Checkout exists in code, but there is no full CLI/debug workflow around diff, rollback, and explain.

Production bar:

- Concurrent writer tests.
- Branch merge/rebase policy.
- CLI commands for diff, checkout, rollback, and explain failed patch.

### 4. Artifact Kinds Share A Generic Envelope

V2 supports the required kinds: `entity`, `task`, `decision`, `procedure`, `project`, and `contradiction`.

Not production-ready yet:

- The implementation uses one generic `Artifact` schema rather than rich per-kind schemas.
- Kind-specific invariants are thin. For example, task state and procedure steps are metadata conventions, not strict models.
- Split/merge ArtifactOps are deferred.

Production bar:

- Per-kind Pydantic models or discriminated envelopes.
- Kind-specific validation rules.
- Split/merge op design and tests.
- Stronger contradiction artifact workflow.

### 5. Compiler Is Deterministic But Minimal

Current compiler renders stable markdown and reports.

Not production-ready yet:

- Renderer is hand-built strings, not template-backed.
- Golden snapshots are limited.
- Large artifact sets and deterministic ordering under scale have not been stress-tested.
- Markdown remains derived, correctly, but report completeness is still basic.

Production bar:

- Golden snapshot suite.
- Larger fixture corpus.
- Template organization once report complexity grows.
- Report coverage for contradictions, stale claims, quarantine, verification queue, and branch diffs.

### 6. IR Works, But Needs Migrations And Query Hardening

Current IR is rebuildable SQLite with FTS5.

Closed in the latest hardening pass:

- Rebuilt IR databases now record schema version and build metadata in `ir_metadata`.

Not production-ready yet:

- No migration runner beyond rebuild plus schema metadata.
- No performance tests for large memory roots.
- FTS query escaping is minimal.
- Query ranking is simple.
- No optional semantic sidecar or reranker.
- IR rebuild deletes and recreates the DB; that is fine locally but should be explicit in production operations.

Production bar:

- Schema versioning.
- Migration/rebuild policy.
- Query benchmark fixtures.
- Ranking tests.
- Optional semantic sidecar that never becomes source truth.

### 7. Runtime Selection Is A Good Skeleton, Not A Full Runtime

Current runtime opens sessions, activates memory, separates active/cold/quarantine, and builds packets.

Closed in the latest hardening pass:

- Runtime activation objects now reference the final `RuntimeSession.id`.
- Sculptor operations are exposed through `MemoryClient` and `mbr session sculpt`.
- Verification flags are now backed by a small queue lifecycle: `requested`, `checked`, `passed`, `failed`, `expired`, `released`.
- **Runtime-led packet selection**: `ContextPacketBuilder` now selects from `RuntimeSession.active/cold/quarantine` and applies Sculptor `hide/pin/fold/release/verify` state. IR is used only to hydrate claim content and provenance.

Not production-ready yet:

- Runtime session writes are simple JSON writes without their own locking.
- Generation aging and promotion are helper-level, not a complete lifecycle.
- No source-build-advance invalidation for open sessions.

Production bar:

- Public sculptor API and CLI commands.
- Verification queue lifecycle: requested, checked, passed, failed, expired.
- Session locking or transaction model.
- Runtime lifecycle tests.
- Fix activation/session ID mismatch.

### 8. HTTP And MCP Are Real Boundaries, Not Full Server Products

Current HTTP adapter imports FastAPI only when installed and exposes basic endpoints.

Current MCP adapter is a concrete local registry used by tests and an official MCP SDK stdio server process.

Closed in the latest hardening pass:

- HTTP has FastAPI `TestClient` integration coverage when the `http` extra is installed.
- HTTP has bearer-token auth from `MBR_HTTP_TOKEN`, request ID propagation through `X-Request-Id`, and a structured `{error: {code, message, request_id}}` envelope.
- `mbr serve --http` starts the HTTP adapter through uvicorn programmatically and defaults to `127.0.0.1`.
- `mbr serve --mcp` starts the official MCP Python SDK server over stdio with the same five MBR tools exposed through SDK tool declarations.

Not production-ready yet:

- HTTP rate limiting and multi-user permissions are still deferred.
- MCP SSE/socket serving, client-specific config verification, and richer tool metadata are still deferred.

Exact MCP SDK gap:

- The current adapter keeps the pure Python registry as the execution surface and wraps it in an official SDK stdio server.
- Remaining MCP hardening is operational: verify real Claude Code attachment, add richer schemas/descriptions where useful, and decide whether SSE/socket serving is needed.

Production bar:

- FastAPI TestClient tests.
- Auth story for local and remote modes.
- Official MCP SDK process.
- CLI commands for `mbr serve --http` and `mbr serve --mcp`.

### 8a. Sandbox Inspection

Closed in the latest hardening pass:

- `mbr inspect build` summarizes the current or selected build, artifact counts, event count, and IR database path.
- `mbr inspect packet --intent ...` generates a compact context-packet summary through the runtime-led packet path.
- `mbr inspect session --id ...` summarizes active/cold/quarantine counts, hidden state, verification queue size, and packet timestamps for an existing runtime session.
- `docs/sandbox-quickstart.md` now covers install, HTTP, MCP, evidence audit, inspect commands, and remaining real-client verification.

Not production-ready yet:

- Inspect output is compact JSON only; richer human views can wait for dogfood feedback.
- Real Codex HTTP attachment and real Claude Code MCP attachment still need live local verification.

### 9. Harness Translators Are Shallow

Current translators normalize common shapes for generic, Codex, Claude Code, Aider, and SWE-agent style events.

Not production-ready yet:

- Translators are based on observed/simple event shapes, not exhaustive real harness fixtures.
- Cursor-like integration is generic only; there is no dedicated Cursor translator.
- Tool result parsing, diffs, command metadata, file spans, and test results need richer normalization.
- No end-to-end harness fixture corpus exists.

Production bar:

- Real transcript fixtures per harness.
- Dedicated Cursor translator if Cursor is a target.
- Span extraction for diffs, commands, tests, and tool reads.
- Adapter contract tests per harness.

Current Cursor position:

- No stable Cursor event fixture is present in this repo, so a dedicated translator would be guesswork.
- Cursor-style integration should use the generic translator until real transcript shapes are collected.

### 10. Security And Secret Handling Are Not Production-Grade

Current CLI warns that API keys should come from env vars.

Closed in the latest hardening pass:

- Obvious secret scanner runs before evidence append and records redactions.
- HTTP uses bearer auth from `MBR_HTTP_TOKEN` with constant-time token comparison.
- `mbr evidence audit` verifies and rebuilds the derived evidence hash index.

Not production-ready yet:

- No permissions model for multi-user memory roots.
- No encrypted storage option.
- No full audit command for accidental credential capture across already-persisted content.
- No PII scanner beyond obvious secret patterns.

Production bar:

- Secret/PII scanning.
- Redaction policy.
- Local-only default safety.
- Optional auth for server adapters.
- Clear credential handling docs and tests.

### 11. Test Coverage Is Focused, Not Sufficient

Current tests validate core behavior in one focused test module. Last measured coverage was 73%.

Not production-ready yet:

- No property tests.
- No golden renderer snapshots across all artifact kinds.
- No live-provider optional tests.
- No HTTP request tests.
- No official MCP SDK tests.
- No large-data/performance tests.
- No CI workflow.
- No pre-commit configuration.

Production bar:

- Split unit/integration/provider/performance suites.
- Hypothesis for patch and IR invariants.
- Golden snapshots.
- GitHub Actions or equivalent CI.
- Coverage threshold.

### 12. Packaging And Tooling Are Still MVP-Level

Current package builds with setuptools and Makefile scripts.

Not production-ready yet:

- No `uv.lock`.
- No pre-commit config.
- No release workflow.
- Optional dependencies are declared, but not exercised in CI.
- No versioning/changelog process.

Production bar:

- `uv.lock` or documented lock policy.
- `pre-commit` or equivalent quality gate.
- Release checklist.
- CI matrix for core, HTTP, MCP, providers without credentials, and docs.

## Priority Work Left

### P0: Before Calling It Production

1. Verify a real Codex-compatible client against `mbr serve --http`.
2. Verify a real Claude Code MCP client against `mbr serve --mcp`.
3. Add CI and pre-commit quality gates.
4. Add optional live-provider tests on a controlled model matrix.
5. Implement real retention/redaction tombstone commands for already-persisted content.
6. Add IR migrations beyond the current schema-version metadata.
7. Add per-kind artifact schemas or validators.
8. Add broader evidence integrity audit coverage for spans, blobs, redactions, and cross-file references.

### P1: Before Serious Daily Use

1. Expand harness fixture corpus, including Cursor-specific translation if needed.
2. Add golden compiler snapshots.
3. Add query ranking benchmarks and larger memory-root tests.
4. Add rollback/diff/explain CLI commands.
5. Add janitor automation for stale/conflicting claims.
6. Add richer structured logging beyond HTTP request IDs.
7. Add docs for provider compatibility and local model setup.

### P2: Later Hardening

1. Optional semantic sidecar or reranker.
2. Cross-platform lock implementation.
3. Binary packaging or packaged app wrapper.
4. LSP/static-analysis source verification.
5. Long-running context-rot and self-degradation benchmark suite.

## Current Best Description

Use this wording:

> MBR V2 is a functional local MVP of the architecture with strong source/derived boundaries, runnable HTTP/MCP server surfaces, crash recovery, fast evidence append, and inspectable runtime state. It is not production-ready yet because real client attachment, live-provider behavior, retention/redaction tombstones, migrations, CI/security gates, and broader benchmark coverage still need hardening.
