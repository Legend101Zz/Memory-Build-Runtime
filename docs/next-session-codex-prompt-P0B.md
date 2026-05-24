# Next-Session Handoff Prompt (Codex CLI) — Slice P0-B

Paste the block below into a fresh Codex CLI session at the repo root. It is self-contained and assumes you have no prior context. The work is the sandbox-readiness slice P0-B from `docs/next-session-production-prompt.md`: `mbr serve --http` with bearer-token auth, request IDs, and a structured error envelope.

---

## Codex Prompt (copy from here ↓)

You are working in `/Users/comreton/Desktop/memory-layer/mvp-1`. This is the **Memory Build Runtime v2** repository (MBR) — a harness-agnostic local memory service for AI coding agents. Branch is `main`. The Python venv lives at `.venv/`; use `PATH="$PWD/.venv/bin:$PATH"` in every shell command.

You are continuing work that already landed slice P0-A (source commit crash-recovery journal). Today's job is slice **P0-B: `mbr serve` + HTTP bearer auth + request IDs + error envelope**.

### Read first (in this order, then stop reading)

1. `AGENTS.md` — invariants you must not break.
2. `CLAUDE.md` — codebase-level instructions for AI agents.
3. `docs/v2-architecture.md` — five-layer architecture overview.
4. `docs/v2-implementation-status.md` — what's done and what's left.
5. `docs/v2-production-readiness-audit.md` §8 — current HTTP/MCP gaps.
6. `docs/next-session-production-prompt.md` — the full sandbox-readiness sequencing. **You are doing P0-B from this doc.**
7. `docs/plans/2026-05-24-mbr-serve-http-auth.md` — the bite-sized implementation plan for THIS slice. **This is your primary working document.**

Then stop reading and start executing the plan. Do not re-read or re-derive what is already in the plan.

### Working style

You are the planner / orchestrator. The plan at `docs/plans/2026-05-24-mbr-serve-http-auth.md` is already decomposed into seven tasks with exact file paths, code blocks, and tests. Your job per task:

1. **Implement** — write the failing test first, then the minimal code, then run the test. Tasks 1, 2, and 5 each ship with concrete code blocks; type them in verbatim and adjust only if a real conflict surfaces.
2. **Verify** — after every task, run `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_http_adapter.py -v && PATH="$PWD/.venv/bin:$PATH" make lint && PATH="$PWD/.venv/bin:$PATH" make typecheck`. Do not move on if anything is red.
3. **Commit** — each task ends in a `git commit`. Use the commit message in the plan exactly. Stage only the files the task touches.

Codex equivalent of subagent dispatch: if your CLI supports parallel tool calls or sub-tasks, you may run lint + typecheck in parallel after implementation; otherwise sequence them. There is no requirement to fan out — the plan is small enough to execute linearly in this session.

If a task block looks wrong (e.g. an import that doesn't exist, a field name mismatch), STOP and read the relevant module before guessing. The plan was written against a real codebase snapshot, but file drift can happen. Prefer reading the real file over assuming.

### Invariants (the plan reminds you; here they are upfront)

- **Evidence is append-only.** This slice touches `src/mbr/adapters/http/` and `src/mbr/adapters/cli/app.py` only. Do not touch `src/mbr/evidence/`, `src/mbr/source/`, `src/mbr/compiler/`, `src/mbr/ir/`, `src/mbr/runtime/`, `src/mbr/daemon/`, or `src/mbr/api/`.
- **FastAPI and uvicorn stay optional.** Both are in the `http` extra (`pyproject.toml` lines 25–28). Core `pip install -e .` must keep working without them. Import them inside function bodies, not at module top-level.
- **`mbr serve` defaults to `127.0.0.1`.** Binding to `0.0.0.0` requires an explicit `--host 0.0.0.0` flag.
- **Harness-agnostic.** No Codex/Claude/Cursor-specific code in the middleware or routes. The HTTP surface is generic.
- **`/health` is always exempt from auth** so probes work.
- **Read `MBR_HTTP_TOKEN` at request time**, not at startup, so a token rotation doesn't require a restart.
- **All durable mutation still flows through `ArtifactPatch`.** The middleware sits above routes; routes call `MemoryClient`; nothing bypasses validation.

### Out of scope (do not start)

- Rate limiting, per-user tokens, OAuth, OpenAPI customization, TLS termination.
- The MCP SDK server process (that's slice P0-C, next session after this).
- The `mbr inspect` commands (slice P0-E).
- The evidence hash index performance work (slice P0-D).

If you finish P0-B with time to spare, **stop and report** — do not start the next slice without an explicit go-ahead. Each slice gets its own session so context stays tight.

### Validation gate (must all pass before reporting done)

```bash
PATH="$PWD/.venv/bin:$PATH" make test
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make typecheck
PATH="$PWD/.venv/bin:$PATH" make docs-check
PATH="$PWD/.venv/bin:$PATH" make architecture-sim
```

`make architecture-sim` may regenerate `docs/architecture-review/simulation-results.json` — commit it only if it changed materially.

### Common pitfalls to avoid

- Do not import `fastapi` or `uvicorn` at module top-level in `mbr.adapters.http.app` or `mbr.adapters.cli.app`. Both must be imported lazily inside function bodies so missing the `http` extra raises `AdapterUnavailable` cleanly, not `ImportError` at import time.
- Do not register middleware in the wrong order. FastAPI runs middleware in **reverse** registration order on the request path. Register `BearerTokenMiddleware` first, then `RequestIDMiddleware`, so request-ID assignment runs first.
- Do not use `==` to compare tokens. Use `hmac.compare_digest` to avoid timing leaks.
- Do not skip the `/health` exemption — if you forget it, `curl /health` will 401 and the deployment story breaks.
- Do not return bare dicts from new routes — use Pydantic models so FastAPI generates correct OpenAPI docs and the error handler doesn't have to second-guess content types.
- Do not commit the `.memory/` or `.memory-*/` directories — they're in `.gitignore` but it's easy to accidentally `git add -A` them.

### Reporting back

When you finish or hit a blocker, write a short summary covering:

1. Which tasks landed (commit SHAs).
2. Final state of the validation gate (which `make` commands are green).
3. Anything you deferred or surprised yourself with.
4. The next slice (P0-C: official MCP SDK server process) is unblocked once P0-B is green.

Start by reading the seven docs listed under "Read first" and then opening `docs/plans/2026-05-24-mbr-serve-http-auth.md`. Then execute Task 1.

---

## End of Codex Prompt (↑ copy ends here)
