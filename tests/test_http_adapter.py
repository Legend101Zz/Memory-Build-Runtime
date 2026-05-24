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
    # Packet shape - keys may evolve but these must be present.
    assert "current_claims" in payload
    assert "active_constraints" in payload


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
    result = runner.invoke(
        app,
        [
            "serve",
            "--http",
            "--root",
            str(tmp_path / "memory"),
            "--allow-insecure",
            "--dry-run",
        ],
    )
    assert result.exit_code == 0, result.output
