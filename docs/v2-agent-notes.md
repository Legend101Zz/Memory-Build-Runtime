# V2 Agent Notes

Status: historical snapshot. Use `CLAUDE.md`, `docs/v2-production-readiness-audit.md`, and `docs/next-session-production-prompt.md` for current next-step guidance.

Current state:

- v2 package layout is implemented under `src/mbr`.
- compatibility imports remain for older `mbr.client`, `mbr.models`, `mbr.storage`, `mbr.ops`, and `mbr.cli` paths.
- tests live in `tests/test_mbr_v2.py`.
- production readiness audit lives in `docs/v2-production-readiness-audit.md`.
- next-session production prompt lives in `docs/next-session-production-prompt.md`.
- root Claude Code-style continuation instructions live in `CLAUDE.md`.

Important decisions:

- source JSON is canonical; markdown/IR/runtime are derived.
- OpenAI, OpenRouter, generic OpenAI-compatible, and local provider proposers work through explicit config but are not required for default tests.
- HTTP/MCP dependencies are optional extras.
- current repo is a functional local MVP, not a production service.

Next useful commands:

```bash
pytest
mbr dogfood
MBR_DAEMON_BACKEND=local mbr daemon propose <event_id>
make smoke-cli
make smoke-mcp
```
