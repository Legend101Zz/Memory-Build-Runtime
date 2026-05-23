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
- fake daemon proposer plus concrete provider adapters for hosted OpenAI, OpenRouter, generic OpenAI-compatible APIs, and local model servers such as Ollama
- daemon config through `MBR_DAEMON_*` environment variables, OpenRouter env vars, CLI flags, backend listing, redacted config checks, provider fake transports, bounded validation repair, and failed proposal persistence
- CLI, Python API, HTTP adapter boundary, MCP registry, generic/Codex/Claude Code/Aider/SWE-agent translators
- dogfood command and report generation
- pytest coverage for the main failure catalog mechanisms

## Remaining Gaps

- live provider calls are implemented but skipped by default; optional tests require credentials and `MBR_RUN_LIVE_PROVIDER_TESTS=1`
- Anthropic tool-use proposer remains a boundary, not a live client
- HTTP adapter is real and has TestClient integration coverage when the `http` extra is installed; auth/rate limiting remain future work
- MCP adapter has a concrete registry; full SDK server process wiring is future work
- source transaction recovery is local-filesystem safe for tests and has atomic artifact replacement, but not a full crash-recovery journal
- split/merge ArtifactOps are still designed but deferred
- static code verification is represented by verification flags and source spans, not LSP-backed proof
