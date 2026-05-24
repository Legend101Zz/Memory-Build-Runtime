# `mbr serve` + HTTP Auth + Request IDs + Error Envelope Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the first "real server" surface of MBR — a single `mbr serve --http` command that runs uvicorn programmatically, behind a bearer-token middleware, with per-request IDs and a structured error envelope, so a Codex CLI can attach to `http://127.0.0.1:<port>` with `MBR_HTTP_TOKEN` and round-trip `submit_event` / `request_context`.

**Architecture:** The FastAPI app gains three pieces of middleware applied in order: (1) request-ID assignment that echoes `X-Request-Id` and stamps a context var, (2) bearer-token auth that reads `MBR_HTTP_TOKEN` and rejects mismatches with a structured 401, (3) a global exception handler that wraps every uncaught error into `{error: {code, message, request_id}}`. A new `mbr serve` Typer command imports `uvicorn` at call time (so it stays in the `http` extra), binds to `127.0.0.1` by default, and refuses to start without `MBR_HTTP_TOKEN` set unless `--allow-insecure` is passed.

**Tech Stack:** FastAPI ≥0.111, uvicorn ≥0.30, Typer, pytest, `httpx` via FastAPI `TestClient`. All HTTP dependencies remain in the `http` extra — core install stays slim.

**Slice scope:** P0-B from `docs/next-session-production-prompt.md`. This is the slice that unblocks "Codex can attach via HTTP."

**Invariants preserved (must not break):**
- Evidence is append-only. This slice touches `adapters/http/` and `adapters/cli/`; never `evidence/`, `source/`, `compiler/`, `ir/`, `runtime/`.
- FastAPI and uvicorn remain optional. Core install (`pip install -e .`) must still import without them.
- The HTTP adapter remains harness-agnostic: nothing about Codex, Claude Code, or any specific harness enters the middleware or the route bodies.
- `mbr serve --http` defaults to `127.0.0.1`. Binding to `0.0.0.0` requires an explicit `--host 0.0.0.0` flag.
- `MBR_HTTP_TOKEN` is read at request time, not at startup, so a token rotation doesn't require a restart (but startup logs the SHA-256 prefix of the current token for operator visibility).

---

## File Structure

**Created:**
- `src/mbr/adapters/http/middleware.py` — `RequestIDMiddleware`, `BearerTokenMiddleware`, `error_envelope_handler`, and a `request_id_var: ContextVar[str]` for log enrichment.
- `src/mbr/adapters/http/errors.py` — `ErrorEnvelope` Pydantic model + `to_envelope(exc, request_id) -> ErrorEnvelope` mapper. Maps `ValidationFailure → 400`, `NotFound → 404`, `AdapterUnavailable → 503`, anything else → `500`. Pydantic `RequestValidationError` from FastAPI also maps to `400` with envelope.
- `tests/test_http_adapter.py` — FastAPI `TestClient` tests covering health (no auth), auth happy path, auth rejection (missing / mismatched), request-ID echo, error envelope shape for 400/404/500, end-to-end `submit_event` + `request_context` round-trip.

**Modified:**
- `src/mbr/adapters/http/app.py` — `create_app` registers the three middleware pieces and the exception handler. Routes stop returning bare dicts where they currently return Pydantic models (already mostly done, just verify).
- `src/mbr/adapters/cli/app.py` — new `serve_app = typer.Typer(...)` with `mbr serve --http [--host 127.0.0.1] [--port 8765] [--allow-insecure]`. Imports `uvicorn` lazily inside the command body so the core install doesn't pull it.
- `docs/v2-implementation-status.md` — move HTTP auth/request-ids/error-envelope from gaps to done.
- `docs/v2-production-readiness-audit.md` — close §8 sub-bullets that this slice resolves (auth, request IDs, structured errors, lifecycle command). Leave the MCP SDK gap open — that's P0-C.
- `docs/decisions.md` — add `D014: HTTP Bearer Auth + Structured Error Envelope`.
- `docs/sandbox-quickstart.md` — minimal stub (just the `mbr serve` block, Codex env vars, and a `curl` smoke test). Full quickstart is P0-E; this slice only adds the section it owns.

**Untouched (must stay untouched):**
- `src/mbr/evidence/**`, `src/mbr/source/**`, `src/mbr/compiler/**`, `src/mbr/ir/**`, `src/mbr/runtime/**`, `src/mbr/daemon/**`.
- `src/mbr/api/client.py` — no API surface changes; middleware sits above it.
- The MCP adapter (separate slice P0-C).

---

## Design Reference

### Middleware order

FastAPI middleware runs in REVERSE registration order on the request, FORWARD order on the response. To get the desired runtime sequence — request enters → assign request ID → check auth → route → response leaves with `X-Request-Id` — register in this order:

```python
app.add_middleware(BearerTokenMiddleware)   # 2nd to run on request
app.add_middleware(RequestIDMiddleware)     # 1st to run on request, last on response
```

`RequestIDMiddleware` sets the `request_id_var` ContextVar before any other code runs so the auth middleware and route handlers can log with the same ID.

### Exception → envelope mapping

| Exception (Python)                  | HTTP status | `error.code`           |
| ----------------------------------- | ----------- | ---------------------- |
| `mbr.core.errors.ValidationFailure` | 400         | `validation_failure`   |
| `fastapi.exceptions.RequestValidationError` | 400 | `request_validation`   |
| `mbr.core.errors.NotFound`          | 404         | `not_found`            |
| Auth missing/mismatch               | 401         | `unauthorized`         |
| `mbr.core.errors.AdapterUnavailable`| 503         | `adapter_unavailable`  |
| `mbr.core.errors.ConcurrencyFailure`| 409         | `concurrency_failure`  |
| anything else                       | 500         | `internal_error`       |

Body shape (sorted keys, deterministic):

```json
{
  "error": {
    "code": "not_found",
    "message": "Unknown branch: main",
    "request_id": "req_8b1f…"
  }
}
```

`request_id` is always present even on 500s — taken from the context var so logs and clients can correlate.

### Auth model

- Reads `MBR_HTTP_TOKEN` at request time (env, not config object — so a token rotation is picked up on the next request).
- If env var is empty AND server was started without `--allow-insecure`, the middleware returns 401 with code `unauthorized` and message `MBR_HTTP_TOKEN not configured`.
- If env var is set, the request must send `Authorization: Bearer <token>` exactly matching. Constant-time comparison (`hmac.compare_digest`).
- `--allow-insecure` flag on `mbr serve` skips the env-var presence check (so users running fully local + behind a firewall can opt out). The middleware itself still runs; it just allows requests through when the env var is empty.
- `GET /health` is always exempt from auth (so probes work).

### `mbr serve` defaults

```
mbr serve --http               # 127.0.0.1:8765, requires MBR_HTTP_TOKEN
mbr serve --http --port 9001
mbr serve --http --host 0.0.0.0 --allow-insecure   # explicit opt-out for local dev
```

The command imports `uvicorn` inside the function body so missing the `http` extra raises `AdapterUnavailable` cleanly via the existing `create_app` path.

---

## Task 1: Add the error envelope + exception handler

**Files:**
- Create: `src/mbr/adapters/http/errors.py`
- Create: `tests/test_http_adapter.py` (first tests)

- [ ] **Step 1: Write the failing test**

Create `tests/test_http_adapter.py`:

```python
"""Tests for the FastAPI HTTP adapter middleware and error envelope."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from mbr.adapters.http.app import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MBR_HTTP_TOKEN", "test-token")
    app = create_app(tmp_path / "memory")
    return TestClient(app)


def _auth(token: str = "test-token") -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_error_envelope_on_not_found(client: TestClient) -> None:
    # Initialize the memory root so the route can run.
    client.post("/init", headers=_auth())
    # Request context on an unknown session id → 404 with envelope.
    response = client.get("/sessions/unknown-session/context", headers=_auth())
    assert response.status_code == 404
    body = response.json()
    assert set(body["error"].keys()) == {"code", "message", "request_id"}
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"].startswith("req_")


def test_error_envelope_on_internal_error(client: TestClient, monkeypatch) -> None:
    # Force any handler to raise a generic exception → 500 with envelope.
    from mbr.adapters.http import app as app_module

    def boom(*_a, **_kw):
        raise RuntimeError("simulated explosion")

    monkeypatch.setattr(app_module, "create_app", create_app)
    # Use the existing app rather than rebuilding; patch a method on MemoryClient.
    client.post("/init", headers=_auth())
    from mbr.api.client import MemoryClient

    monkeypatch.setattr(MemoryClient, "submit_event", boom)
    response = client.post(
        "/events",
        headers=_auth(),
        json={"kind": "user_msg", "content": "hi", "source_pointer": "test:t1"},
    )
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_error"
    assert body["error"]["request_id"].startswith("req_")
```

- [ ] **Step 2: Run test to verify failure**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_http_adapter.py -v`
Expected: failures — envelope module doesn't exist yet; current HTTP app returns FastAPI's default error shape.

- [ ] **Step 3: Implement the envelope module**

Create `src/mbr/adapters/http/errors.py`:

```python
"""HTTP error envelope and exception → status mapping."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from mbr.core.errors import (
    AdapterUnavailable,
    ConcurrencyFailure,
    NotFound,
    ValidationFailure,
)


class ErrorBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    message: str
    request_id: str


class ErrorEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    error: ErrorBody


def to_envelope(exc: BaseException, request_id: str) -> tuple[int, ErrorEnvelope]:
    """Map an exception to (status_code, envelope)."""

    if isinstance(exc, ValidationFailure):
        return 400, ErrorEnvelope(error=ErrorBody(code="validation_failure", message=str(exc), request_id=request_id))
    if isinstance(exc, NotFound):
        return 404, ErrorEnvelope(error=ErrorBody(code="not_found", message=str(exc), request_id=request_id))
    if isinstance(exc, ConcurrencyFailure):
        return 409, ErrorEnvelope(error=ErrorBody(code="concurrency_failure", message=str(exc), request_id=request_id))
    if isinstance(exc, AdapterUnavailable):
        return 503, ErrorEnvelope(error=ErrorBody(code="adapter_unavailable", message=str(exc), request_id=request_id))
    return 500, ErrorEnvelope(error=ErrorBody(code="internal_error", message=str(exc) or exc.__class__.__name__, request_id=request_id))


def request_validation_envelope(detail: Any, request_id: str) -> ErrorEnvelope:
    return ErrorEnvelope(
        error=ErrorBody(
            code="request_validation",
            message=str(detail),
            request_id=request_id,
        )
    )
```

The handler itself is wired in Task 3.

- [ ] **Step 4: Commit (test still failing until Task 3)**

```bash
git add src/mbr/adapters/http/errors.py tests/test_http_adapter.py
git commit -m "http: ErrorEnvelope model + exception status mapping"
```

---

## Task 2: Implement request-ID + bearer-token middleware

**Files:**
- Create: `src/mbr/adapters/http/middleware.py`
- Test: `tests/test_http_adapter.py` (append)

- [ ] **Step 1: Write the failing test**

Append:

```python
def test_request_id_header_echoed_on_success(client: TestClient) -> None:
    response = client.get("/health")  # health is exempt from auth
    assert response.status_code == 200
    assert response.headers["X-Request-Id"].startswith("req_")


def test_request_id_header_respected_when_supplied(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-Id": "req_supplied_123"})
    assert response.headers["X-Request-Id"] == "req_supplied_123"


def test_missing_token_rejected_with_envelope(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("MBR_HTTP_TOKEN", raising=False)
    app = create_app(tmp_path / "memory")
    c = TestClient(app)
    response = c.post("/init")
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "unauthorized"
    assert "MBR_HTTP_TOKEN" in body["error"]["message"]


def test_wrong_token_rejected_with_envelope(client: TestClient) -> None:
    response = client.post("/init", headers={"Authorization": "Bearer wrong"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_health_endpoint_skips_auth(client: TestClient, monkeypatch) -> None:
    # Even with no token configured, /health works.
    monkeypatch.delenv("MBR_HTTP_TOKEN", raising=False)
    response = client.get("/health")
    assert response.status_code == 200
```

- [ ] **Step 2: Run tests to verify failure**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_http_adapter.py -v`
Expected: failures — no middleware exists yet.

- [ ] **Step 3: Implement the middleware module**

Create `src/mbr/adapters/http/middleware.py`:

```python
"""Request-ID and bearer-token middleware for the HTTP adapter."""

from __future__ import annotations

import hmac
import os
from contextvars import ContextVar

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from mbr.adapters.http.errors import ErrorBody, ErrorEnvelope
from mbr.core.ids import new_id

request_id_var: ContextVar[str] = ContextVar("request_id_var", default="req_unset")

HEALTH_PATHS: frozenset[str] = frozenset({"/health"})


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-Id") or new_id("req")
        token = request_id_var.set(request_id)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-Id"] = request_id
        return response


class BearerTokenMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, allow_insecure: bool = False) -> None:
        super().__init__(app)
        self.allow_insecure = allow_insecure

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path in HEALTH_PATHS:
            return await call_next(request)
        expected = os.environ.get("MBR_HTTP_TOKEN", "")
        if not expected:
            if self.allow_insecure:
                return await call_next(request)
            return self._reject("MBR_HTTP_TOKEN not configured on the server")
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return self._reject("Missing Bearer token")
        presented = header.removeprefix("Bearer ").strip()
        if not hmac.compare_digest(presented, expected):
            return self._reject("Bearer token does not match MBR_HTTP_TOKEN")
        return await call_next(request)

    def _reject(self, message: str) -> JSONResponse:
        envelope = ErrorEnvelope(
            error=ErrorBody(code="unauthorized", message=message, request_id=request_id_var.get())
        )
        return JSONResponse(status_code=401, content=envelope.model_dump(mode="json"))
```

- [ ] **Step 4: Commit**

```bash
git add src/mbr/adapters/http/middleware.py tests/test_http_adapter.py
git commit -m "http: request-id + bearer-token middleware"
```

Tests still fail until Task 3 wires them in.

---

## Task 3: Wire middleware + exception handler into `create_app`

**Files:**
- Modify: `src/mbr/adapters/http/app.py`

- [ ] **Step 1: Update `create_app`**

Replace the existing `create_app` with:

```python
def create_app(root: str | Path = ".memory", allow_insecure: bool = False):
    try:
        from fastapi import FastAPI, Request
        from fastapi.exceptions import RequestValidationError
        from starlette.responses import JSONResponse
    except ModuleNotFoundError as exc:
        raise AdapterUnavailable("Install memory-build-runtime[http] to use the HTTP adapter") from exc

    from mbr.adapters.http.errors import request_validation_envelope, to_envelope
    from mbr.adapters.http.middleware import (
        BearerTokenMiddleware,
        RequestIDMiddleware,
        request_id_var,
    )

    app = FastAPI(title="Memory Build Runtime", version="0.2.0")
    client = MemoryClient(root)

    # Middleware order: register auth first, request-ID second, so request-ID
    # runs FIRST on the request path (and last on the response path).
    app.add_middleware(BearerTokenMiddleware, allow_insecure=allow_insecure)
    app.add_middleware(RequestIDMiddleware)

    @app.exception_handler(Exception)
    async def _exception_handler(_request: Request, exc: Exception):
        status_code, envelope = to_envelope(exc, request_id_var.get())
        return JSONResponse(status_code=status_code, content=envelope.model_dump(mode="json"))

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(_request: Request, exc: RequestValidationError):
        envelope = request_validation_envelope(exc.errors(), request_id_var.get())
        return JSONResponse(status_code=400, content=envelope.model_dump(mode="json"))

    # ... existing routes unchanged ...
```

Keep the existing route definitions (`/health`, `/init`, `/events`, `/patches/apply`, `/ir/rebuild`, `/sessions`, `/sessions/{session_id}/context`, `/context`) verbatim. They will now flow through the new middleware automatically.

- [ ] **Step 2: Run all HTTP tests**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_http_adapter.py -v`
Expected: all tests in Tasks 1 and 2 now pass (7 tests).

- [ ] **Step 3: Run full suite**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest -q && PATH="$PWD/.venv/bin:$PATH" make lint && PATH="$PWD/.venv/bin:$PATH" make typecheck`
All must pass.

- [ ] **Step 4: Commit**

```bash
git add src/mbr/adapters/http/app.py
git commit -m "http: wire middleware + exception envelope into create_app"
```

---

## Task 4: Add round-trip integration test

**Files:**
- Test: `tests/test_http_adapter.py` (append)

- [ ] **Step 1: Write the integration test**

```python
def test_submit_event_then_request_context_round_trip(client: TestClient) -> None:
    client.post("/init", headers=_auth())
    event_response = client.post(
        "/events",
        headers=_auth(),
        json={"kind": "user_msg", "content": "User prefers dark mode", "source_pointer": "codex:turn1"},
    )
    assert event_response.status_code == 200, event_response.text
    assert event_response.headers["X-Request-Id"].startswith("req_")

    packet_response = client.get("/context", params={"intent": "dark mode preference"}, headers=_auth())
    assert packet_response.status_code == 200, packet_response.text
    assert packet_response.headers["X-Request-Id"].startswith("req_")
    payload = packet_response.json()
    # Packet shape — keys may evolve but these must be present.
    assert "current_claims" in payload
    assert "active_constraints" in payload
```

- [ ] **Step 2: Run + commit**

```bash
PATH="$PWD/.venv/bin:$PATH" pytest tests/test_http_adapter.py -v
git add tests/test_http_adapter.py
git commit -m "http: end-to-end submit_event + request_context round-trip test"
```

---

## Task 5: Add `mbr serve --http` CLI command

**Files:**
- Modify: `src/mbr/adapters/cli/app.py`
- Test: `tests/test_http_adapter.py` (one smoke test for the CLI options)

- [ ] **Step 1: Write the failing test**

```python
def test_cli_serve_rejects_missing_token(tmp_path, monkeypatch) -> None:
    from typer.testing import CliRunner
    from mbr.adapters.cli.app import app

    monkeypatch.delenv("MBR_HTTP_TOKEN", raising=False)
    runner = CliRunner()
    result = runner.invoke(app, ["serve", "--http", "--root", str(tmp_path / "memory"), "--dry-run"])
    # --dry-run prints the resolved config without booting uvicorn; if no token and no --allow-insecure, exit 1.
    assert result.exit_code != 0
    assert "MBR_HTTP_TOKEN" in result.output


def test_cli_serve_dry_run_with_token(tmp_path, monkeypatch) -> None:
    from typer.testing import CliRunner
    from mbr.adapters.cli.app import app

    monkeypatch.setenv("MBR_HTTP_TOKEN", "test-token")
    runner = CliRunner()
    result = runner.invoke(app, ["serve", "--http", "--root", str(tmp_path / "memory"), "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "127.0.0.1" in result.output
    assert "8765" in result.output


def test_cli_serve_allow_insecure_skips_token_check(tmp_path, monkeypatch) -> None:
    from typer.testing import CliRunner
    from mbr.adapters.cli.app import app

    monkeypatch.delenv("MBR_HTTP_TOKEN", raising=False)
    runner = CliRunner()
    result = runner.invoke(app, [
        "serve", "--http", "--root", str(tmp_path / "memory"),
        "--allow-insecure", "--dry-run",
    ])
    assert result.exit_code == 0, result.output
```

- [ ] **Step 2: Implement the CLI command**

In `src/mbr/adapters/cli/app.py`, add a new sub-app and command:

```python
serve_app = typer.Typer(help="Long-running server commands")
app.add_typer(serve_app, name="serve")


@serve_app.callback(invoke_without_command=True)
def serve(
    http: bool = typer.Option(False, "--http", help="Run the FastAPI HTTP adapter"),
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8765, "--port"),
    root: Path = typer.Option(Path(".memory"), "--root"),
    allow_insecure: bool = typer.Option(
        False, "--allow-insecure", help="Allow startup without MBR_HTTP_TOKEN (localhost dev only)"
    ),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print resolved server config and exit"),
) -> None:
    if not http:
        console.print("Specify a surface: --http")
        raise typer.Exit(code=1)
    import os

    token_present = bool(os.environ.get("MBR_HTTP_TOKEN", "").strip())
    if not token_present and not allow_insecure:
        console.print(
            "MBR_HTTP_TOKEN is not set. Either export it or pass --allow-insecure for localhost dev."
        )
        raise typer.Exit(code=1)
    config = {
        "surface": "http",
        "host": host,
        "port": port,
        "root": str(root),
        "allow_insecure": allow_insecure,
        "token_configured": token_present,
    }
    if dry_run:
        console.print(json.dumps(config, indent=2, sort_keys=True))
        raise typer.Exit(code=0)

    try:
        import uvicorn
    except ModuleNotFoundError as exc:
        raise typer.BadParameter("Install memory-build-runtime[http] to run mbr serve --http") from exc

    from mbr.adapters.http.app import create_app

    fastapi_app = create_app(root, allow_insecure=allow_insecure)
    console.print(f"Serving HTTP on http://{host}:{port} (allow_insecure={allow_insecure})")
    uvicorn.run(fastapi_app, host=host, port=port, log_level="info")
```

- [ ] **Step 3: Run and commit**

```bash
PATH="$PWD/.venv/bin:$PATH" pytest tests/test_http_adapter.py -v
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make typecheck
git add src/mbr/adapters/cli/app.py tests/test_http_adapter.py
git commit -m "cli: mbr serve --http with token check and dry-run"
```

---

## Task 6: Docs + decision record + sandbox-quickstart stub

**Files:**
- Modify: `docs/v2-implementation-status.md`
- Modify: `docs/v2-production-readiness-audit.md`
- Modify: `docs/decisions.md`
- Create: `docs/sandbox-quickstart.md` (stub)

- [ ] **Step 1: `docs/v2-implementation-status.md`** — add to Done:

```markdown
- `mbr serve --http` runs uvicorn programmatically with bearer-token middleware (`MBR_HTTP_TOKEN`), per-request `X-Request-Id` propagation, and a structured `{error: {code, message, request_id}}` envelope; `/health` is exempt from auth; `--allow-insecure` allows localhost dev without a token
```

In Remaining Gaps, remove the "HTTP adapter is real and has TestClient integration coverage … auth/rate limiting remain future work" bullet and replace with:

```markdown
- HTTP rate limiting and multi-user permissions remain future work; auth is bearer-token only (single shared secret per server)
- MCP adapter has a concrete registry; full SDK server process wiring is the next slice (P0-C)
```

- [ ] **Step 2: `docs/v2-production-readiness-audit.md`** — §8: replace the four "Not production-ready yet" bullets covered by this slice. Keep the MCP bullet open.

- [ ] **Step 3: `docs/decisions.md`** — append:

```markdown
## D014: HTTP Bearer Auth + Structured Error Envelope

The HTTP adapter uses a single bearer token from `MBR_HTTP_TOKEN`, checked at request time with `hmac.compare_digest`. The middleware is composable (`BearerTokenMiddleware`, `RequestIDMiddleware`) so future per-route auth or per-user tokens can wrap or replace it without touching routes. Every response carries `X-Request-Id`; every error response uses `{error: {code, message, request_id}}`. `mbr serve --http --allow-insecure` is the explicit opt-out for localhost-only dev.

Tradeoff: a single shared secret is not multi-user. The MVP scope is "Codex CLI attaches to a single-user local server"; multi-user permissions are deferred. The middleware boundary is the seam for that future work — routes stay free of auth code.
```

- [ ] **Step 4: `docs/sandbox-quickstart.md`** (stub — full doc is P0-E):

```markdown
# Sandbox Quickstart (Work in Progress)

This file will grow as P0-B → P0-E land. Today it covers the HTTP server piece only.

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
```

- [ ] **Step 5: Run docs check and commit**

```bash
PATH="$PWD/.venv/bin:$PATH" make docs-check
git add docs/v2-implementation-status.md docs/v2-production-readiness-audit.md docs/decisions.md docs/sandbox-quickstart.md
git commit -m "docs: D014 HTTP auth envelope; sandbox-quickstart HTTP section"
```

---

## Task 7: Full validation

- [ ] **Step 1:**

```bash
PATH="$PWD/.venv/bin:$PATH" make test
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make typecheck
PATH="$PWD/.venv/bin:$PATH" make docs-check
PATH="$PWD/.venv/bin:$PATH" make architecture-sim
```

All must pass. `make architecture-sim` will regenerate `docs/architecture-review/simulation-results.json` — no semantic change expected from this slice, but commit the regenerated file if it diverges materially.

---

## Self-Review Notes

- **Spec coverage:** All four P0-B bullets from the next-session prompt (bearer-token middleware, request IDs, error envelope, `mbr serve --http` running uvicorn programmatically) are covered by Tasks 1–5.
- **Invariants:** Evidence/source/compiler/IR/runtime untouched. FastAPI/uvicorn stay in the `http` extra. `mbr serve` defaults to `127.0.0.1`. `/health` always public so probes work.
- **Decomposition:** Tasks 1 and 2 can be implemented in any order (separate files). Tasks 3 and 4 depend on both. Task 5 depends on Task 3. Tasks 6 and 7 can run after 5 lands.
- **Out of scope (intentionally):** rate limiting, per-user tokens, OAuth, OpenAPI customization, TLS termination, the MCP server process (P0-C), the `mbr inspect` commands (P0-E), and the evidence hash index (P0-D).
