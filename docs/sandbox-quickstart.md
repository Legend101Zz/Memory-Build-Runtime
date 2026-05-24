# Sandbox Quickstart (Work in Progress)

This file will grow as P0-B -> P0-E land. Today it covers the HTTP and MCP server pieces.

## HTTP server

```bash
export MBR_HTTP_TOKEN="$(openssl rand -hex 32)"
mbr init .memory
mbr serve --http
# Serves http://127.0.0.1:8765 with bearer auth.
```

Smoke test:

```bash
curl -H "Authorization: Bearer $MBR_HTTP_TOKEN" http://127.0.0.1:8765/health
# {"status":"ok"}
```

Pointing Codex at the server: TODO (P0-B follow-up doc).

## MCP server

Install the MCP extra, then run the stdio server:

```bash
python -m pip install -e ".[mcp]"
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

Pointing Claude Code at the server: TODO (verify with a real local client session).

## Evidence audit

The evidence hash index is derived. Rebuild and verify it any time:

```bash
mbr evidence audit --root .memory
```

Inspect commands: TODO (covered by P0-E).
