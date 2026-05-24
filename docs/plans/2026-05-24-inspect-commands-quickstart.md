# Inspect Commands + Sandbox Quickstart Plan

Goal: ship P0-E from `docs/next-session-production-prompt.md`: make the sandbox inspectable while it runs and expand `docs/sandbox-quickstart.md` into the current operator guide.

## Tasks

- [ ] Add `mbr inspect build`.
  - Print current build ID, artifact counts by kind, evidence event count, IR path, and whether the IR database exists.
  - Use existing source/evidence/IR APIs; no new state.

- [ ] Add `mbr inspect packet --intent ...`.
  - Build a context packet through the existing runtime path and print a compact JSON summary: build, session, current claim IDs, warnings, verification list, omitted claims.
  - This may create a runtime session because packet generation is runtime-led.

- [ ] Add `mbr inspect session --id ...`.
  - Load the existing runtime session and print build, agent, goal/intent, active/cold/quarantine counts, hidden count, verification queue count, opened/last packet timestamps.

- [ ] Expand `docs/sandbox-quickstart.md`.
  - Cover install, init, HTTP server, MCP server, evidence audit, inspect commands, and what remains to verify with real clients.

- [ ] Update status/audit/decisions as needed and run the full validation gate.
