"""Tests for the optional official MCP SDK server adapter."""

from __future__ import annotations

import anyio
import pytest

pytest.importorskip("mcp")

import mcp.types as types

from mbr.adapters.mcp import create_mcp_sdk_server


def test_mcp_sdk_server_lists_registry_tools(tmp_path) -> None:
    server = create_mcp_sdk_server(tmp_path / ".memory")

    async def run() -> list[str]:
        handler = server.request_handlers[types.ListToolsRequest]
        result = await handler(types.ListToolsRequest())
        return [tool.name for tool in result.root.tools]

    assert anyio.run(run) == [
        "mbr_init",
        "mbr_submit_event",
        "mbr_request_context",
        "mbr_explain_activation",
        "mbr_get_evidence",
    ]


def test_mcp_sdk_server_call_tool_returns_structured_content(tmp_path) -> None:
    server = create_mcp_sdk_server(tmp_path / ".memory")

    async def run() -> dict[str, object]:
        list_handler = server.request_handlers[types.ListToolsRequest]
        await list_handler(types.ListToolsRequest())
        call_handler = server.request_handlers[types.CallToolRequest]
        result = await call_handler(
            types.CallToolRequest(
                params=types.CallToolRequestParams(
                    name="mbr_init",
                    arguments={},
                )
            )
        )
        assert result.root.isError is False
        assert result.root.structuredContent is not None
        return result.root.structuredContent

    payload = anyio.run(run)
    assert str(payload["root"]).endswith(".memory")


def test_cli_serve_mcp_dry_run(tmp_path) -> None:
    from typer.testing import CliRunner

    from mbr.adapters.cli.app import app

    runner = CliRunner()
    result = runner.invoke(app, ["serve", "--mcp", "--root", str(tmp_path / ".memory"), "--dry-run"])
    assert result.exit_code == 0, result.output
    assert '"surface": "mcp"' in result.output
    assert str(tmp_path / ".memory") in result.output


def test_cli_serve_requires_a_surface(tmp_path) -> None:
    from typer.testing import CliRunner

    from mbr.adapters.cli.app import app

    runner = CliRunner()
    result = runner.invoke(app, ["serve", "--root", str(tmp_path / ".memory"), "--dry-run"])
    assert result.exit_code != 0
    assert "Specify a surface" in result.output
