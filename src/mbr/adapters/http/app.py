"""FastAPI HTTP adapter."""

from __future__ import annotations

from pathlib import Path

from mbr.api.client import MemoryClient
from mbr.core.errors import AdapterUnavailable
from mbr.evidence.models import EventInput
from mbr.source.models import ArtifactPatch


def create_app(root: str | Path = ".memory"):
    try:
        from fastapi import FastAPI
    except ModuleNotFoundError as exc:
        raise AdapterUnavailable("Install memory-build-runtime[http] to use the HTTP adapter") from exc

    app = FastAPI(title="Memory Build Runtime", version="0.2.0")
    client = MemoryClient(root)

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
