# V2 Implementation Status

Status: implemented local v2 core with deterministic fake daemon plus hardened OpenAI-compatible provider paths.

For the current production gap list, see `docs/v2-production-readiness-audit.md`.

## Done

- append-only evidence events, spans, blobs, hashes, duplicate links, retention placeholder, and pre-append obvious-secret redaction records
- canonical artifact JSON source tree with branch refs and commit log
- discriminated ArtifactOps for create, add, update, supersede, mark stale, quarantine, add link, remove link, reject noise
- patch validation before source mutation
- deterministic compiler outputs: index, project state, current task, per-kind markdown, stale report, contradiction report, manifest, time links
- SQLite IR with memory objects, claims, entities, evidence spans, temporal edges, FTS5, provenance, activation explanation, contradiction and blast-radius queries, plus schema version metadata
- runtime task frames, refs, generations, public Sculptor operations, verification queue lifecycle, and runtime-led packet selection where the session working set (with Sculptor hide/pin/fold/release/verify state) drives packet output and IR is used only to hydrate claim content and provenance
- source commit crash-recovery journal at `source/journal/<tx_id>.json` with stage transitions (`validated → source_written → compiled → ref_written → commit_logged → accepted_patch_written → committed`); `mbr source recover [--dry-run]` rolls back early stages or replays late stages; rollback-safe `_replace_branch_artifacts` via backup-rename
- derived `evidence/hash-index.json` accelerates duplicate detection without becoming source truth; `mbr evidence audit` rebuilds and verifies it from append-only `events.jsonl`; architecture simulation now appends 2,000 events in 0.6211s
- fake daemon proposer plus concrete provider adapters for hosted OpenAI, OpenRouter, generic OpenAI-compatible APIs, and local model servers such as Ollama
- daemon config through `MBR_DAEMON_*` environment variables, OpenRouter env vars, CLI flags, backend listing, redacted config checks, provider fake transports, bounded validation repair, and failed proposal persistence
- `mbr serve --http` runs uvicorn programmatically with bearer-token middleware (`MBR_HTTP_TOKEN`), per-request `X-Request-Id` propagation, and a structured `{error: {code, message, request_id}}` envelope; `/health` is exempt from auth; `--allow-insecure` allows localhost dev without a token
- `mbr serve --mcp` runs the official MCP Python SDK server over stdio, exposing the existing five registry tools with SDK tool schemas while keeping the pure-Python registry available for local tests
- `mbr inspect build`, `mbr inspect packet --intent ...`, and `mbr inspect session --id ...` expose compact JSON views of build, packet, and runtime session state for sandbox observation
- CLI, Python API, HTTP adapter boundary, MCP registry, generic/Codex/Claude Code/Aider/SWE-agent translators
- dogfood command and report generation
- pytest coverage for the main failure catalog mechanisms

## Remaining Gaps

- live provider calls are implemented but skipped by default; optional tests require credentials and `MBR_RUN_LIVE_PROVIDER_TESTS=1`
- Anthropic tool-use proposer remains a boundary, not a live client
- HTTP rate limiting and multi-user permissions remain future work; auth is bearer-token only (single shared secret per server)
- MCP stdio serving is wired; SSE/socket serving, richer tool metadata, and client-specific setup verification remain future work
- real Codex HTTP attachment and real Claude Code MCP attachment still need local client verification
- crash-recovery journal and `mbr source recover` ship; concurrent-writer stress tests, branch merge/rebase semantics, and full diff/rollback/explain CLI remain future work
- split/merge ArtifactOps are still designed but deferred
- static code verification is represented by verification flags and source spans, not LSP-backed proof
