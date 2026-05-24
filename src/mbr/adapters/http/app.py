"""FastAPI HTTP adapter."""

from __future__ import annotations

from pathlib import Path

from mbr.api.client import MemoryClient
from mbr.core.errors import AdapterUnavailable
from mbr.evidence.models import EventInput
from mbr.source.models import ArtifactPatch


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

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/init")
    def init() -> dict[str, str]:
        client.init()
        return {"root": str(client.root)}

    @app.post("/events")
    def submit_event(event: EventInput):
        return client.submit_event(event)

    @app.post("/patches/apply")
    def apply_patch(patch: ArtifactPatch):
        return client.apply_patch(patch)

    @app.post("/ir/rebuild")
    def rebuild_ir() -> dict[str, str]:
        return {"path": str(client.rebuild_ir())}

    @app.post("/sessions")
    def open_session(intent: str, budget_tokens: int = 4000, agent_id: str = "http"):
        return client.open_session(intent, budget_tokens=budget_tokens, agent_id=agent_id)

    @app.get("/sessions/{session_id}/context")
    def request_context(session_id: str, query: str | None = None):
        return client.request_context(session_id, query=query)

    @app.get("/context")
    def context(intent: str, budget_tokens: int = 4000):
        return client.context(intent, budget_tokens=budget_tokens, agent_id="http")

    return app
