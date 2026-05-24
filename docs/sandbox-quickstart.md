# Sandbox Quickstart (Work in Progress)

This file will grow as P0-B -> P0-E land. Today it covers the HTTP server piece only.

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
Pointing Claude Code at the server: TODO (covered by P0-C).
Inspect commands: TODO (covered by P0-E).
