# Next-Session Production Prompt

Use this prompt to brief the next session focused on production-hardening MBR V2. It assumes you are continuing from `main` after the runtime-led packet selection slice landed.

## Where We Are

Read first:

1. `AGENTS.md`
2. `CLAUDE.md`
3. `docs/v2-architecture.md`
4. `docs/v2-implementation-status.md`
5. `docs/v2-production-readiness-audit.md`
6. `docs/architecture-review/architecture-review.md`
7. `docs/architecture-review/gap-analysis.md`
8. `docs/architecture-review/next-session-execution-plan.md`
9. `docs/architecture-review/simulation-findings.md`
10. `docs/decisions.md` (latest entry: D012 runtime-led packet selection)

What works today:

- Evidence append-only events, spans, blobs, hashes, duplicate links, pre-append obvious-secret redaction.
- Canonical artifact JSON source with branch refs and commit log.
- Discriminated `ArtifactOps` (create, add, update, supersede, mark stale, quarantine, add link, remove link, reject noise).
- Deterministic compiler outputs: per-kind markdown, index, project state, current task, manifest, stale and contradiction reports, time-links.
- SQLite IR with FTS5, provenance, temporal traversal, contradiction and blast-radius queries, schema version metadata.
- Runtime task frames, refs, generations, Sculptor operations, verification queue lifecycle.
- **Runtime-led packet selection**: `ContextPacketBuilder` reads from `RuntimeSession.active/cold/quarantine` plus Sculptor state; IR only hydrates content and provenance.
- Daemon proposer boundary with deterministic fake and live OpenAI / OpenRouter / generic OpenAI-compatible / local provider paths.
- CLI, Python API, HTTP boundary, MCP registry, harness translators.
- Dogfood command and report generation.

What is still open (in priority order):

- **P0: Source commit crash-recovery journal.** `SourceRepository.apply_patch` is not crash-atomic across branch artifact replacement, compile, branch ref update, commit log append, and accepted patch write. See `docs/architecture-review/next-session-execution-plan.md` for the proposed `SourceTransaction` model.
- **P0: HTTP auth, request IDs, structured error envelope.** The HTTP adapter is a real FastAPI app but ships open and unstructured.
- **P0: Official MCP SDK server process.** The MCP registry exists; the long-running SDK server is not wired.
- **P0: Live-provider verification on a controlled model matrix.** Optional `MBR_RUN_LIVE_PROVIDER_TESTS=1` tests exist; we need a curated matrix that runs in CI gated on credentials.
- **P0: Evidence hash index for scale.** Duplicate detection is O(n) per append. The 2k-event stress run took 7.17s.
- **P1: Retention audit + redaction tombstones for already-persisted content.**
- **P1: Anthropic tool-use proposer (live).**
- **P1: IR migrations + typed graph node tables (separate edge semantics from generic `temporal_edges`).**
- **P1: Session TTL, locking, build-advance invalidation for runtime sessions.**
- **P2: Per-kind artifact schemas beyond the generic envelope.**
- **P2: Generation promotion/decay automation (helpers exist but are not scheduled).**

## What To Build Next

Start with the smallest P0 that unlocks the most. The recommended order:

1. **Source transaction journal** — touches `src/mbr/source/repository.py` and adds a journal directory under `source/journal/`. Add `mbr source recover --dry-run`. Test by simulating mid-apply interruption with `tmp_path` and partial writes.
2. **HTTP auth + request IDs + error envelope** — touches `src/mbr/adapters/http/app.py`. Add a small `mbr.adapters.http.middleware` module. Decide on bearer-token-from-env as the MVP auth (`MBR_HTTP_TOKEN`).
3. **MCP SDK server process** — touches `src/mbr/adapters/mcp/`. Pull in the official `mcp` Python SDK as an optional extra (do not make it a hard dependency).
4. **Live-provider verification matrix** — adds `tests/integration/test_live_providers.py` with a clearly documented credential matrix. Gate on `MBR_RUN_LIVE_PROVIDER_TESTS=1`.
5. **Evidence hash index** — adds `evidence/hash-index.json` (derived). `EvidenceStore.append_event` consults the index under a writer lock; `mbr evidence audit` rebuilds and verifies it.

## Working Style

- Follow `AGENTS.md` invariants exactly. Evidence is append-only. Artifact JSON is canonical. Runtime never mutates source. All durable mutation flows through `ArtifactPatch`.
- Keep the project harness-agnostic and provider-agnostic. Do not make any single LLM, IDE, or harness mandatory.
- Plan before touching code. Write the plan to `docs/superpowers/plans/YYYY-MM-DD-<feature>.md`.
- Implement test-first.
- Update `docs/v2-implementation-status.md` and `docs/v2-production-readiness-audit.md` as gaps close.
- Add a `D0NN` entry to `docs/decisions.md` whenever a tradeoff is introduced.

## Commands

```bash
PATH="$PWD/.venv/bin:$PATH" make test
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make typecheck
PATH="$PWD/.venv/bin:$PATH" make architecture-sim
PATH="$PWD/.venv/bin:$PATH" make dogfood
```

`make docs-check` should pass after this file is present.

## What Not To Do

- Do not add another provider backend before the daemon job/pipeline model exists.
- Do not add adapter surface (more harnesses, more endpoint conventions) before HTTP auth and MCP SDK process are in.
- Do not redesign the IR graph in one shot — wait for the typed-node refactor planned in the architecture review.
- Do not bypass `ArtifactPatch` for any source mutation.
- Do not let runtime sessions mutate canonical artifacts directly. Only `ArtifactOps` mutate source.
