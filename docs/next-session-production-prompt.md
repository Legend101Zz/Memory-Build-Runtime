# Next-Session Production Prompt

Use this prompt to brief the next session. You are continuing from `main` after the runtime-led packet selection slice landed (D012). The north-star for the next two sessions is to turn this repo into a **runnable memory sandbox** — a local service that the user can point a real Codex CLI and a real Claude Code session at, use them on actual coding work, and observe the memory layer grow, recall, and self-correct.

Everything below is sequenced toward that goal. Hardening items that are not in the sandbox critical path are explicitly deferred.

Update: P0-A through P0-D have landed. The next sandbox-critical slice is P0-E: inspect commands plus the fuller sandbox quickstart.

## Where We Are

Read first:

1. `AGENTS.md`
2. `CLAUDE.md`
3. `docs/v2-architecture.md`
4. `docs/v2-implementation-status.md`
5. `docs/v2-production-readiness-audit.md`
6. `docs/architecture-review/architecture-review.md` (one-time deep read)
7. `docs/architecture-review/gap-analysis.md` (one-time deep read)
8. `docs/architecture-review/simulation-findings.md`
9. `docs/decisions.md` — latest entry is **D012 runtime-led packet selection**

What works today:

- Append-only evidence: events, spans, blobs, content hashes, duplicate links, pre-append obvious-secret redaction, plus a derived rebuildable hash index for fast duplicate lookup.
- Canonical artifact JSON source, branch refs, commit log, accepted/rejected patch records.
- Discriminated `ArtifactOps` (create, add, update, supersede, mark stale, quarantine, add link, remove link, reject noise) — the only durable mutation surface.
- Deterministic compiler outputs (per-kind markdown, index, project state, current task, manifest, stale and contradiction reports, time-links).
- SQLite IR with FTS5, provenance, temporal traversal, contradiction and blast-radius queries, schema version metadata.
- Runtime task frames, refs, generations, Sculptor operations, verification queue lifecycle.
- **Runtime-led packet selection**: `ContextPacketBuilder` consumes `RuntimeSelectionPolicy.select_for_packet`, which reads `RuntimeSession.active/cold/quarantine` and Sculptor state. IR is used only to hydrate claim content and provenance.
- Daemon proposer boundary with deterministic fake + live OpenAI / OpenRouter / generic OpenAI-compatible / local provider paths.
- CLI (Typer), Python API, FastAPI HTTP adapter, MCP local tool registry, harness translators (claude_code, codex, aider, swe_agent, generic).
- `mbr dogfood` end-to-end report, `make architecture-sim` reproducible simulation.

## The Sandbox End State

Concrete definition of "done enough to dogfood on real work":

1. **Run a single command, get a long-running server.** `mbr serve` brings up the HTTP boundary and the MCP SDK process (selectable, both, or one). Logs structured. Bound to localhost by default.
2. **Auth on both surfaces.** HTTP uses a bearer token from `MBR_HTTP_TOKEN`. MCP runs over the official Python SDK with stdio or local socket — whatever the SDK recommends for a single-user local install.
3. **Codex CLI can attach via HTTP.** Document the exact env vars / config to point Codex at `http://127.0.0.1:<port>` with the bearer token, and confirm the harness translator round-trips `submit_event` and `request_context` calls during a real session.
4. **Claude Code can attach via MCP.** Add a `.mcp.json` snippet to the repo (or document the user-level config) that exposes `mbr` as an MCP server, with the five existing tools surfaced.
5. **The sandbox is inspectable while it runs.** Add `mbr inspect build`, `mbr inspect packet`, `mbr inspect session` so the user can watch a session evolve in another terminal. Lean on existing IR queries — do not invent new state.
6. **The sandbox is recoverable.** A mid-write crash on a real coding session must not leave the source tree wedged. Source commits flow through a journal with `mbr source recover`.
7. **The sandbox is honest about scale.** Evidence append no longer scans the JSONL on every event. 2k events should append in <1s, not 7s.
8. **One quickstart doc.** `docs/sandbox-quickstart.md` shows the user how to: install, init a memory root, start the server, point Codex at it, point Claude Code at it, and inspect what's growing.

The two non-negotiables: **append-only evidence stays append-only**, and **runtime never mutates source outside `ArtifactPatch`**.

## Priority Order (Pick the Top One Each Session)

The order is chosen so each step makes the sandbox more real — not so it ticks off every P0.

### P0-A — Source commit crash-recovery journal *(done)*

Touches `src/mbr/source/repository.py`. Add a `source/journal/` directory and a `SourceTransaction` record with stages:

```
validated → source_written → compiled → ref_written → commit_logged → accepted_patch_written → committed
```

Write the journal entry before any destructive step. Add `mbr source recover [--dry-run]` that scans `source/journal/`, classifies each in-flight transaction (replayable / rollbackable / requires-human), and applies. Test by writing partial state under `tmp_path` and asserting recovery converges.

### P0-B — `mbr serve` + HTTP auth + request IDs + error envelope *(done)*

Touches `src/mbr/adapters/cli/app.py` (new `serve` command), `src/mbr/adapters/http/app.py`, new `src/mbr/adapters/http/middleware.py`.

- Bearer-token middleware reads `MBR_HTTP_TOKEN`; reject with `401` + structured envelope if absent/mismatched.
- Generate a request ID per request, echo as `X-Request-Id`, include in every log line.
- Wrap exceptions into `{error: {code, message, request_id}}` JSON; map validation errors to `400`, missing to `404`, internal to `500`.
- `mbr serve --http` runs uvicorn programmatically (don't require a separate uvicorn command).

### P0-C — Official MCP SDK server process *(done)*

Touches `src/mbr/adapters/mcp/`. Add the official `mcp` Python SDK as an **optional extra** (`pip install mbr[mcp]`). Wire `MCPToolRegistry` to an SDK `Server` instance exposing the same five tools. `mbr serve --mcp` starts it over stdio (matches Claude Code's expectations). Add a sample `.mcp.json` snippet to `docs/sandbox-quickstart.md`.

### P0-D — Evidence hash index *(done)*

Added derived `evidence/hash-index.json`. `EvidenceStore.append_event` consults the index under the existing writer lock; on miss, appends and updates the index. The index is rebuildable from `events.jsonl` and never authoritative. `mbr evidence audit` rebuilds and verifies it. `make architecture-sim` now records 2,000 event appends at 0.6823s.

### P0-E — Inspect commands + sandbox quickstart *(blocks "sandbox is inspectable")*

Add three commands to the CLI: `mbr inspect build [--build BUILD]`, `mbr inspect packet --intent ...`, `mbr inspect session --id ...`. Each should print a compact human-readable view backed by existing IR/runtime queries — no new state. Write `docs/sandbox-quickstart.md` covering: install, `mbr init`, `mbr serve --http --mcp`, Codex setup, Claude Code setup, sample dogfood loop, how to read what grew.

### Deferred to a later session (NOT in the sandbox critical path)

- Anthropic tool-use proposer (live).
- Live-provider verification matrix in CI (gated on `MBR_RUN_LIVE_PROVIDER_TESTS=1`).
- Retention audit + redaction tombstones for already-persisted content.
- IR migrations + typed graph node tables (separate edge semantics from generic `temporal_edges`).
- Session TTL + locking + build-advance invalidation.
- Per-kind artifact schemas beyond the generic envelope.
- Generation promotion/decay automation.

These are real gaps. They just don't block the user from pointing two real agents at the sandbox.

## Working Style — Agent Swarm

Run this session as a swarm, not a single thread. **You are the main planner / orchestrator.** Decompose each P0 slice into independent tasks and dispatch subagents for execution and verification. The main thread should hold the architecture in its head and never touch implementation directly until a subagent has reported.

Role layout per slice:

- **Planner (you, main thread)** — read context, write the slice plan to `docs/plans/YYYY-MM-DD-<slice>.md`, decompose into tasks with explicit inputs / outputs / success criteria, hold invariants, decide model assignments. Stay on Opus.
- **Implementer subagents** — one per independent task. Each gets the plan section, the file paths it may touch, the test it must make pass, and the invariants it must not break. Run multiple in parallel when tasks are truly independent (e.g. `mbr serve` CLI command + middleware module + `.mcp.json` snippet).
- **Spec-compliance reviewer subagent** — dispatched after each implementer reports. Verifies the change matches the plan, the invariants hold, no scope creep. Independent context — does not see the implementer's reasoning.
- **Code-quality reviewer subagent** — dispatched only after spec-compliance passes. Checks for clean decomposition, test coverage, file responsibility, and that the change didn't significantly grow files beyond what the task required. Template: `~/.claude/plugins/cache/claude-plugins-official/superpowers/5.1.0/skills/subagent-driven-development/code-quality-reviewer-prompt.md`.
- **Verifier subagent (final)** — runs `make test lint typecheck docs-check architecture-sim` and reports the actual output. Trust evidence, not summaries.

Model assignment guidance (subagent model is set per dispatch via the Agent tool's `model` field):

- `sonnet` — default for implementers and reviewers. Fast, accurate enough for bounded tasks with a clear spec.
- `opus` — use only for tasks that require holding the whole MBR mental model: cross-layer refactors, the source transaction journal state machine, anything touching invariants. **Never use opus for a task that is just "wire this CLI command" or "add this middleware."**
- `haiku` — use for narrow mechanical tasks: rename, format, regenerate fixture, run a curated command and report output. Skip if the task needs any judgment about MBR semantics.

The planner (you) stays on Opus throughout. Cost discipline lives in subagent model selection, not in the orchestrator.

Dispatch rules:

- **Trust but verify.** A subagent's summary describes intent, not result. After every implementer, read the diff yourself before marking the task done.
- **Parallel when independent, sequential when not.** Multiple Agent calls in a single message run in parallel — use that. Do not parallelize tasks that touch the same file or share state.
- **Brief each subagent like a stranger.** Subagents do not see this conversation. The prompt must contain: the goal, the plan section, the exact files to touch, the test to pass, the invariants, and "stop and report if X" exit conditions.
- **Never delegate understanding.** Do not write "based on your findings, implement X" — push the synthesis into the prompt yourself with file paths and line numbers.
- **One slice at a time end-to-end.** Plan → implement (parallel where safe) → spec-review → quality-review → verifier → commit. Do not start the next slice until the current one is green.

Process invariants (apply to every slice):

- Follow `AGENTS.md` invariants exactly. Evidence is append-only. Artifact JSON is canonical. Runtime never mutates source. All durable mutation flows through `ArtifactPatch`.
- Keep the project harness-agnostic and provider-agnostic. Codex + Claude Code are the first two sandbox clients, not the only ones. No code path should assume either is present.
- **Plan before touching code.** Write the plan to `docs/plans/YYYY-MM-DD-<slice>.md` (the old `docs/superpowers/plans/` location was removed — use `docs/plans/`).
- **Implement test-first.** Each slice ships with tests that fail before the change and pass after.
- Update `docs/v2-implementation-status.md` and `docs/v2-production-readiness-audit.md` as gaps close.
- Add a `D013…` entry to `docs/decisions.md` whenever a non-obvious tradeoff is introduced.
- After landing a slice, re-run `make architecture-sim` and update `docs/architecture-review/simulation-findings.md` only if numbers or behavior changed materially.

## Validation

```bash
PATH="$PWD/.venv/bin:$PATH" make test
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make typecheck
PATH="$PWD/.venv/bin:$PATH" make docs-check
PATH="$PWD/.venv/bin:$PATH" make architecture-sim
PATH="$PWD/.venv/bin:$PATH" make dogfood
```

`make docs-check` should pass after this file is present. `make architecture-sim` should regenerate `docs/architecture-review/simulation-results.json` locally — that file is gitignored.

## What Not To Do

- Do not add another provider backend before the daemon job/pipeline model exists.
- Do not add adapter surface (more harnesses, more endpoint conventions) before `mbr serve`, HTTP auth, and the MCP SDK process are in.
- Do not redesign the IR graph in one shot — that's the typed-node refactor reserved for a later session.
- Do not bypass `ArtifactPatch` for any source mutation.
- Do not let runtime sessions mutate canonical artifacts directly — only `ArtifactOps` mutate source.
- Do not bind `mbr serve` to `0.0.0.0` by default. Localhost only. The sandbox is a single-user local service for now.
- Do not make the MCP SDK or FastAPI hard dependencies. Both stay optional extras.
