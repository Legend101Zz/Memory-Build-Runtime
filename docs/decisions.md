# Decisions

## D001: Use Python For MVP

Python is the best practical MVP stack because the hardest early work is schema validation, JSON mutation, SQLite indexing, deterministic rendering, and fast iteration around daemon prompts. Pydantic, Typer, sqlite3, and pytest map directly to those needs.

TypeScript is attractive for IDE and web adapters, Rust/Go are attractive for a future single binary, but neither beats Python for validating the architecture quickly.

## D002: Make LLM Daemon Optional In Core Tests

The architecture expects a small LLM daemon to emit `ArtifactPatch` JSON. The MVP core will validate and apply structured patches without requiring a live provider. This keeps tests deterministic and lets future providers plug into a `PatchProposer` boundary.

## D003: CLI Is An Adapter

The CLI is implemented as an adapter over the Python API. Core behavior must remain usable by Codex-like, Claude Code-like, Cursor-like, Aider-like, SWE-agent-style, CI, MCP, HTTP, and custom local harnesses.

## D004: Deterministic Core Before LLM Daemon

The MVP includes a small `PatchProposer` boundary and deterministic heuristic proposer, but production memory mutation is already structured around `ArtifactPatch`. This lets the storage, validation, rendering, IR, runtime, and adapter contracts be tested without a live model. A provider-backed daemon can replace the proposer without changing the source-state mutation path.

## D005: Build-Per-Accepted-Patch

Each accepted patch creates a new `build_NNN` artifact snapshot. Unchanged artifacts are carried forward and rewritten with the new build ID. This keeps every runtime packet tied to a concrete artifact build and keeps the IR disposable.

## D006: V2 Source Tree Before Provider Intelligence

V2 replaces the spike layout with explicit `evidence`, `source`, `compiler`, `ir`, `runtime`, `daemon`, and `adapters` packages before adding live LLM proposer intelligence. This keeps the core invariant testable: provider output is only useful after source mutation is safe.

## D007: Optional HTTP, MCP, And Provider Dependencies

HTTP, MCP, and live provider clients are adapter concerns. They are implemented as real boundaries, but their third-party packages are optional extras so local core tests remain offline, deterministic, and harness-agnostic.

## D008: Current MVP Deviations

Split and merge ArtifactOps remain designed but deferred. The MCP adapter exposes a concrete registry but not a long-running SDK server. Static code verification is represented by source spans and verification flags rather than LSP/static-analysis proof. Source writes are atomic enough for local testing but do not yet include a crash-recovery journal.

## D009: OpenAI-Compatible Daemon First

The first live daemon path uses an OpenAI-compatible `/chat/completions` contract. Hosted OpenAI uses JSON schema structured output; custom or local endpoints can use JSON object mode or plain JSON instructions. This gives users a working API-key path and a local-model path without making any provider mandatory for tests.

## D010: Provider Backends Stay Behind One Proposer Boundary

OpenRouter, generic OpenAI-compatible APIs, and local model servers are implemented as provider adapters behind the daemon proposer boundary. They may differ in headers, credentials, response format, and base URL, but all must return locally parsed and Pydantic-validated `ArtifactPatch` objects before source validation or commit.

The CLI proposal path uses bounded validator-feedback repair. Failed proposal metadata is persisted under `daemon/failed-proposals*`, but canonical artifacts are not mutated unless `SourceRepository.apply_patch` accepts the patch.

## D011: Evidence Secret Redaction Is Pre-Append For MVP

The MVP does not rewrite `events.jsonl`. Obvious secret formats are scanned before append; the default policy stores redacted content and records redaction metadata with original and redacted hashes. Manual retention/redaction is represented by append-only records until a full retention policy and integrity audit command exist.

## D012: Runtime-Led Packet Selection

`ContextPacketBuilder` no longer re-resolves the query against the IR to pick claims. The session working set (`active/cold/quarantine`) is now the selection surface, and the IR only hydrates claim text, status, evidence, and provenance. Sculptor `hide/pin/fold/release/verify` operations are observable in the packet output.

Tradeoff: when the working set is empty (for example, a brand new session before activation), the packet will also be empty. Activation, not packet construction, is now responsible for choosing what enters the session. This makes the runtime layer the single source of truth for packet content and removes a hidden coupling to IR query heuristics.

## D013: Source Commit Crash-Recovery Journal

Each call to `SourceRepository.apply_patch` writes a `SourceTransaction` JSON record under `source/journal/<tx_id>.json` and rewrites it atomically before each subsequent destructive step. On success the record is moved into `source/journal/.completed/` for audit. On crash, `mbr source recover` (and `SourceRepository.recover_transactions`) classifies each active entry as rollbackable (early stages — undo via a backup-rename of `source/branches/<branch>/artifacts.backup-<tx_id>`) or replayable (late stages — finish the remaining ref/commit/accepted-patch writes idempotently). Corrupt or unknown entries are classified `requires_human` and left untouched.

Tradeoff: each successful commit now writes the journal six extra times (one per stage) and creates+removes a backup directory. That cost buys a system where a `kill -9` between any two stages converges deterministically on the next `mbr source recover`. The journal is *only* a recovery aid — it is never authoritative for source state.

## D014: HTTP Bearer Auth + Structured Error Envelope

The HTTP adapter uses a single bearer token from `MBR_HTTP_TOKEN`, checked at request time with `hmac.compare_digest`. The middleware is composable (`BearerTokenMiddleware`, `RequestIDMiddleware`) so future per-route auth or per-user tokens can wrap or replace it without touching routes. Every response carries `X-Request-Id`; every error response uses `{error: {code, message, request_id}}`. `mbr serve --http --allow-insecure` is the explicit opt-out for localhost-only dev.

Tradeoff: a single shared secret is not multi-user. The MVP scope is "Codex CLI attaches to a single-user local server"; multi-user permissions are deferred. The middleware boundary is the seam for that future work — routes stay free of auth code.

## D015: Official MCP SDK Stdio Server Over The Existing Registry

The MCP adapter keeps `MCPToolRegistry` as the pure-Python execution boundary and wraps it with the official Python MCP SDK only in `create_mcp_sdk_server` / `run_mcp_stdio_server`. The SDK dependency stays optional under the `mcp` extra, and imports are lazy so core installs can still use the CLI, API, and registry tests without the SDK installed.

Tradeoff: P0-C implements stdio because that is the local single-user path expected by Claude Code-style MCP clients. SSE/socket serving, richer tool metadata, and real client attach verification are deferred to sandbox hardening docs rather than pushed into core behavior now.

## D016: Derived Evidence Hash Index For Duplicate Detection

Evidence duplicate detection now uses `evidence/hash-index.json`, a derived mapping from content hash to the first event ID that carried that hash. `EvidenceStore.append_event` loads or rebuilds the index under the writer lock, consults it for `duplicate_of`, appends the event to `events.jsonl`, and incrementally updates the derived index. `mbr evidence audit` rebuilds and verifies the index from append-only evidence.

Tradeoff: the index is a performance cache, not source truth. It can be deleted or rebuilt from `events.jsonl`; audit is the repair path. Evidence event and span appends do not force `fsync` per event because that made the sandbox scale target unstable; the append-only log plus rebuildable audit path remain the local MVP recovery story. Broader evidence integrity checks for spans, blobs, and redaction records remain future work.

## D017: Compact JSON Inspect Commands For Sandbox Observation

The sandbox inspection commands are CLI adapters over existing APIs: `mbr inspect build` reads source/evidence/IR state, `mbr inspect packet` uses the runtime-led packet path, and `mbr inspect session` reads an existing runtime session file through the runtime service. They return compact JSON so users can pipe, diff, and paste outputs while dogfooding.

Tradeoff: `inspect packet` may create a runtime session because packet generation is intentionally runtime-led. Richer human dashboards and read-only dry packet previews are deferred until real sandbox use shows what views are worth maintaining.
