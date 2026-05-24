# Official MCP SDK Server Process Plan

Goal: ship P0-C from `docs/next-session-production-prompt.md`: wrap the existing pure-Python `MCPToolRegistry` in the official Python MCP SDK, expose the same five tools, and add `mbr serve --mcp` over stdio without making `mcp` a core dependency.

## Tasks

- [ ] Add SDK adapter helpers under `src/mbr/adapters/mcp/server.py`.
  - Keep the existing `MCPToolRegistry` intact for direct tests.
  - Add `create_mcp_sdk_server(root)` that imports `mcp` lazily, creates an SDK `Server`, registers `tools/list` and `tools/call`, and delegates execution to `MCPToolRegistry`.
  - Add `run_mcp_stdio_server(root)` that imports the SDK stdio transport lazily and runs the SDK server over stdio.
  - Raise `AdapterUnavailable` with an install hint when `mcp` is missing.

- [ ] Add SDK-level tests.
  - Verify `create_mcp_sdk_server` registers the same five tool names.
  - Verify an SDK `tools/call` request can call `mbr_init` and return structured content.
  - Keep tests skipped when the optional `mcp` extra is not installed.

- [ ] Extend `mbr serve`.
  - Add `--mcp` to the existing `serve` command.
  - `mbr serve --mcp` runs the stdio server and does not require `MBR_HTTP_TOKEN`.
  - Dry-run output should report `surface: "mcp"` for MCP-only and keep HTTP behavior unchanged.

- [ ] Update docs and decision records.
  - Record P0-C as done in implementation status and production audit.
  - Add a decision entry for using the official SDK over stdio while keeping the registry pure Python.
  - Add a Claude Code `.mcp.json` snippet to `docs/sandbox-quickstart.md`.

## Validation

Run:

```bash
PATH="$PWD/.venv/bin:$PATH" make test
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make typecheck
PATH="$PWD/.venv/bin:$PATH" make docs-check
PATH="$PWD/.venv/bin:$PATH" make architecture-sim
```

Commit in small slices and keep `.memory*` generated roots out of git.
