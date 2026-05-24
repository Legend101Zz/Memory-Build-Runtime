# Sandbox Quickstart

This is the current local sandbox path for trying MBR with real agent clients. It covers the server surfaces that are implemented now and the inspection commands you can run in another terminal.

## Install

```bash
python -m pip install -e ".[dev,http,mcp]"
mbr init .memory
```

## HTTP server

```bash
export MBR_HTTP_TOKEN="$(openssl rand -hex 32)"
mbr serve --http --root .memory
# Serves http://127.0.0.1:8765 with bearer auth.
```

Smoke test:

```bash
curl -H "Authorization: Bearer $MBR_HTTP_TOKEN" http://127.0.0.1:8765/health
# {"status":"ok"}
```

HTTP clients should send `Authorization: Bearer $MBR_HTTP_TOKEN`. Every response includes `X-Request-Id`; every error uses `{error: {code, message, request_id}}`.

## MCP server

Run the stdio server:

```bash
mbr serve --mcp --root .memory
```

Sample Claude Code-style MCP config:

```json
{
  "mcpServers": {
    "mbr": {
      "command": "mbr",
      "args": ["serve", "--mcp", "--root", ".memory"]
    }
  }
}
```

The MCP server exposes:

- `mbr_init`
- `mbr_submit_event`
- `mbr_request_context`
- `mbr_explain_activation`
- `mbr_get_evidence`

Real Claude Code attachment still needs a local client verification pass.

## Inspect

Run these while a sandbox is active:

```bash
mbr inspect build --root .memory
mbr inspect packet --root .memory --intent "current task"
mbr inspect session --root .memory --id <session_id>
```

`inspect packet` uses the runtime-led packet path and may create a runtime session. `inspect session` only reads an existing session.

## Evidence Audit

The evidence hash index is derived and rebuildable:

```bash
mbr evidence audit --root .memory
```

## What Still Needs Verification

- Point a real Codex CLI session at the HTTP server and confirm `submit_event` / `request_context` round trips.
- Point a real Claude Code session at the MCP stdio server and confirm all five tools are visible.
- Decide whether MCP SSE/socket serving is needed after stdio client testing.
- Add richer inspect views if daily dogfooding shows the compact JSON summaries are not enough.
