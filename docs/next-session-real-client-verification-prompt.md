# Next-Session Prompt: Real Client Sandbox Verification

Paste this into the next session at `/Users/comreton/Desktop/memory-layer/mvp-1`.

## Goal

Verify the runnable MBR sandbox with real clients instead of only local tests:

1. Point a real Codex-compatible HTTP client/session at `mbr serve --http`.
2. Point a real Claude Code MCP client/session at `mbr serve --mcp`.
3. Capture what works, what fails, and the exact setup commands in docs.
4. Only make code changes when real-client verification exposes a concrete bug.

## Current State

P0-A through P0-E are already implemented:

- source crash-recovery journal and `mbr source recover`
- `mbr serve --http` with bearer auth, request IDs, and error envelopes
- `mbr serve --mcp` over the official Python MCP SDK stdio server
- derived `evidence/hash-index.json` plus `mbr evidence audit`
- `mbr inspect build`, `mbr inspect packet`, and `mbr inspect session`
- `docs/sandbox-quickstart.md` with current local sandbox commands

The latest validation gate was green:

```bash
PATH="$PWD/.venv/bin:$PATH" make test
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make typecheck
PATH="$PWD/.venv/bin:$PATH" make docs-check
PATH="$PWD/.venv/bin:$PATH" make architecture-sim
```

`make architecture-sim` records 2,000 evidence appends at about `0.6211s` in the committed snapshot.

## Read First

1. `AGENTS.md`
2. `CLAUDE.md`
3. `docs/v2-implementation-status.md`
4. `docs/v2-production-readiness-audit.md`
5. `docs/sandbox-quickstart.md`
6. `docs/decisions.md` entries D014-D017

Do not use the deleted `docs/plans/` slice plans; those were completed one-off implementation plans.

## Work Plan

### 1. Baseline

Run:

```bash
PATH="$PWD/.venv/bin:$PATH" git status --short
PATH="$PWD/.venv/bin:$PATH" make test
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make typecheck
PATH="$PWD/.venv/bin:$PATH" make docs-check
```

Leave untracked `docs/learn/` untouched unless the user explicitly asks to add or edit it.

### 2. HTTP Client Verification

Start the server:

```bash
export MBR_HTTP_TOKEN="$(openssl rand -hex 32)"
PATH="$PWD/.venv/bin:$PATH" mbr init .memory-sandbox
PATH="$PWD/.venv/bin:$PATH" mbr serve --http --root .memory-sandbox
```

In another terminal, verify:

```bash
curl -i -H "Authorization: Bearer $MBR_HTTP_TOKEN" http://127.0.0.1:8765/health
curl -i http://127.0.0.1:8765/health
curl -i -X POST -H "Authorization: Bearer $MBR_HTTP_TOKEN" http://127.0.0.1:8765/init
```

Then attach the real Codex-compatible client if available. Confirm it can round-trip:

- `submit_event`
- `request_context`
- request IDs on responses
- structured error envelope on bad auth or bad input

### 3. MCP Client Verification

Use this MCP config shape:

```json
{
  "mcpServers": {
    "mbr": {
      "command": "mbr",
      "args": ["serve", "--mcp", "--root", ".memory-sandbox"]
    }
  }
}
```

Attach Claude Code or another real MCP client. Confirm these five tools are visible and callable:

- `mbr_init`
- `mbr_submit_event`
- `mbr_request_context`
- `mbr_explain_activation`
- `mbr_get_evidence`

### 4. Inspect While Running

Run:

```bash
PATH="$PWD/.venv/bin:$PATH" mbr inspect build --root .memory-sandbox
PATH="$PWD/.venv/bin:$PATH" mbr inspect packet --root .memory-sandbox --intent "sandbox verification"
PATH="$PWD/.venv/bin:$PATH" mbr evidence audit --root .memory-sandbox
```

If you have a session ID from the client:

```bash
PATH="$PWD/.venv/bin:$PATH" mbr inspect session --root .memory-sandbox --id <session_id>
```

### 5. Documentation Updates

Update these docs with exact verified commands, config snippets, and failures:

- `docs/sandbox-quickstart.md`
- `docs/v2-implementation-status.md`
- `docs/v2-production-readiness-audit.md`
- `docs/next-session-real-client-verification-prompt.md` if the next handoff changes

If a real-client issue requires code changes, add focused tests first and record the tradeoff in `docs/decisions.md`.

## Out Of Scope

- Do not add new provider backends.
- Do not redesign MCP tools.
- Do not implement SSE/socket MCP unless stdio verification proves it is required.
- Do not change core source/evidence/runtime semantics unless a verified client bug requires it.
- Do not add or edit untracked `docs/learn/` unless explicitly requested.

## Final Gate

Run:

```bash
PATH="$PWD/.venv/bin:$PATH" make test
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make typecheck
PATH="$PWD/.venv/bin:$PATH" make docs-check
PATH="$PWD/.venv/bin:$PATH" make architecture-sim
```

Commit only tracked, intentional changes. Do not commit generated `.memory*` roots.
