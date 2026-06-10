# Memory Build Runtime V2

Memory Build Runtime (MBR) is a harness-agnostic local memory service/library for AI coding agents.

Core invariant:

```text
raw evidence
  -> structured ArtifactPatch / ArtifactOps
  -> canonical artifact JSON source
  -> deterministic compiled artifacts
  -> SQLite temporal IR
  -> ephemeral runtime activation
  -> cited context packets
```

Authoritative state is only append-only evidence plus canonical artifact JSON. Markdown, reports, SQLite IR, runtime sessions, and context packets are derived and rebuildable.

## Quickstart

```bash
python -m pip install -e ".[dev]"
mbr init .memory
mbr event submit --kind user_msg --content "User prefers compact packets" --source-pointer "manual:demo"
mbr daemon propose <event_id> --output patch.json
mbr patch apply patch.json
mbr context "user packet preferences"
```

The daemon defaults to deterministic fake mode so local tests do not need a network call.

Evidence submission scans for obvious API keys and bearer tokens before append. The default policy stores redacted content and append-only redaction metadata under `evidence/redactions.jsonl`.

Hosted OpenAI structured output:

```bash
export MBR_DAEMON_BACKEND=openai
export MBR_DAEMON_MODEL=gpt-4.1-mini
export MBR_DAEMON_API_KEY=sk-...
mbr daemon propose <event_id> --output patch.json
```

OpenRouter:

```bash
export MBR_DAEMON_BACKEND=openrouter
export OPENROUTER_API_KEY=sk-or-...
export MBR_DAEMON_MODEL=openai/gpt-4.1-mini
export MBR_DAEMON_SITE_URL=https://example.test        # optional
export MBR_DAEMON_APP_TITLE="Memory Build Runtime"     # optional
mbr daemon propose <event_id> --output patch.json
```

Generic OpenAI-compatible hosted endpoint:

```bash
export MBR_DAEMON_BACKEND=openai-compatible
export MBR_DAEMON_BASE_URL=https://provider.example/v1
export MBR_DAEMON_API_KEY=...
export MBR_DAEMON_MODEL=provider-model
mbr daemon propose <event_id> --output patch.json
```

Local OpenAI-compatible model server, for example Ollama or llama.cpp:

```bash
export MBR_DAEMON_BACKEND=local
export MBR_DAEMON_BASE_URL=http://localhost:11434/v1
export MBR_DAEMON_MODEL=qwen2.5-coder:7b
mbr daemon propose <event_id> --output patch.json
```

Provider utility commands:

```bash
mbr daemon backends
mbr daemon config-check
```

`config-check` redacts credentials and never prints API keys.

Useful scripts:

```bash
make test
make coverage
make lint
make typecheck
make build
make dogfood
make smoke-cli
make smoke-http
make smoke-mcp
make architecture-sim
```

HTTP is optional:

```bash
python -m pip install -e ".[http]"
uvicorn "mbr.adapters.http.app:create_app()" --factory
```

## Main Docs

- [V2 Architecture](docs/v2-architecture.md)
- [V2 Data Flow](docs/v2-data-flow.md)
- [Adapter Contract](docs/v2-adapter-contract.md)
- [Noob Walkthrough](docs/v2-noob-codebase-walkthrough.md)
- [Advanced Python Techniques](docs/v2-advanced-python-techniques.md)
- [Implementation Status](docs/v2-implementation-status.md)
- [Production Readiness Audit](docs/v2-production-readiness-audit.md)
- [Next Session Production Prompt](docs/next-session-production-prompt.md)
- [Architecture Review](docs/architecture-review/architecture-review.md)
- [Architecture Gap Analysis](docs/architecture-review/gap-analysis.md)
- [Architecture Simulation Findings](docs/architecture-review/simulation-findings.md)

## Repository Hygiene

Generated memory roots, local virtualenvs, uv caches, Python caches, coverage output, build artifacts, and local `.env` files are ignored by git. `src/mbr/py.typed` is intentionally empty and should stay tracked because it marks the package as typed.

## Development log

### 2026-05-26
- Pin the daemon propose step so the two paths can no longer disagree.
- Hoist the compiled artifact so the ordering holds across runs.
- Validate the event log so the cost is paid once instead of once per page.

### 2026-05-28
- Correct the temporal IR so the ordering holds across runs.
- Pin the daemon propose step so the message is written once and read by everyone.
- Hoist the inspection command so the cost is paid once instead of once per page.

### 2026-05-29
- Harden the compiled artifact so the slow path is only taken when it is needed.

### 2026-05-30
- Tighten the daemon propose step so the old behaviour stays reachable behind the same flag.

### 2026-06-01
- Rewrite the temporal IR so a failure names the thing that actually failed.
- Guard the inspection command so a truncated input is rejected rather than silently accepted.
- Fix the daemon propose step so the cost is paid once instead of once per page.

### 2026-06-03
- Correct the event log so a failure names the thing that actually failed.
- Instrument the inspection command so a failure names the thing that actually failed.
- Fix the compiled artifact so the retry stops at the first success.

### 2026-06-04
- Simplify the context packet so the two paths can no longer disagree.
- Harden the event log so the reported count matches the count actually performed.

### 2026-06-10
- Fix the inspection command so the retry stops at the first success.
- Tighten the daemon propose step so the old behaviour stays reachable behind the same flag.
