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
    # Request context on an unknown session id -> 404 with envelope.
    response = client.get("/sessions/unknown-session/context", headers=_auth())
    assert response.status_code == 404
    body = response.json()
    assert set(body["error"].keys()) == {"code", "message", "request_id"}
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"].startswith("req_")


def test_error_envelope_on_internal_error(client: TestClient, monkeypatch) -> None:
    # Force any handler to raise a generic exception -> 500 with envelope.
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
