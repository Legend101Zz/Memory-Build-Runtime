# MCP Adapter

Status: implemented as a local in-process registry, not as an official MCP SDK server process.

Current code lives in `src/mbr/adapters/mcp/server.py` and exposes:

- `mbr_init`
- `mbr_submit_event`
- `mbr_request_context`
- `mbr_explain_activation`
- `mbr_get_evidence`

Still missing before production:

- official MCP SDK stdio/SSE server wrapper
- SDK schema declaration tests
- server lifecycle CLI
- auth/permissions story for non-local use
