"""MCP adapter tools for MBR.

The module exposes a small pure-Python registry used by tests and can be wired
to the official MCP SDK when that optional dependency is installed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mbr.api.client import MemoryClient
from mbr.core.errors import AdapterUnavailable
from mbr.evidence.models import EventInput


class MCPToolRegistry:
    def __init__(self, root: str | Path = ".memory") -> None:
        self.client = MemoryClient(root)

    def tools(self) -> list[str]:
        return ["mbr_init", "mbr_submit_event", "mbr_request_context", "mbr_explain_activation", "mbr_get_evidence"]

    def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        if name == "mbr_init":
            self.client.init()
            return {"root": str(self.client.root)}
        if name == "mbr_submit_event":
            return self.client.submit_event(EventInput.model_validate(arguments)).model_dump(mode="json")
        if name == "mbr_request_context":
            packet = self.client.context(str(arguments["intent"]), budget_tokens=int(arguments.get("budget_tokens", 4000)), agent_id="mcp")
            return packet.model_dump(mode="json")
        if name == "mbr_explain_activation":
            return self.client.ir.explain_activation(str(arguments["query"]))
        if name == "mbr_get_evidence":
            return [record.model_dump(mode="json") for record in self.client.ir.get_provenance(str(arguments["claim_id"]))]
        raise KeyError(f"Unknown MCP tool: {name}")


TOOL_DESCRIPTIONS: dict[str, str] = {
    "mbr_init": "Initialize an MBR memory root.",
    "mbr_submit_event": "Append an evidence event to the MBR memory root.",
    "mbr_request_context": "Build a runtime context packet for an intent.",
    "mbr_explain_activation": "Explain why IR claims activate for a query.",
    "mbr_get_evidence": "Return evidence provenance records for a claim.",
}


def _tool_input_schema(name: str) -> dict[str, Any]:
    if name == "mbr_init":
        return {"type": "object", "properties": {}, "additionalProperties": False}
    if name == "mbr_submit_event":
        return EventInput.model_json_schema()
    if name == "mbr_request_context":
        return {
            "type": "object",
            "properties": {
                "intent": {"type": "string"},
                "budget_tokens": {"type": "integer", "default": 4000},
            },
            "required": ["intent"],
            "additionalProperties": False,
        }
    if name == "mbr_explain_activation":
        return {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
            "additionalProperties": False,
        }
    if name == "mbr_get_evidence":
        return {
            "type": "object",
            "properties": {"claim_id": {"type": "string"}},
            "required": ["claim_id"],
            "additionalProperties": False,
        }
    raise KeyError(f"Unknown MCP tool: {name}")


def create_mcp_sdk_server(root: str | Path = ".memory"):
    """Create an official MCP SDK server backed by the local registry."""

    try:
        import mcp.types as types
        from mcp.server import Server
    except ModuleNotFoundError as exc:
        raise AdapterUnavailable("Install memory-build-runtime[mcp] to use the MCP SDK adapter") from exc

    registry = MCPToolRegistry(root)
    server = Server("mbr", version="0.2.0", instructions="Memory Build Runtime local memory service")

    @server.list_tools()
    async def _list_tools() -> list[types.Tool]:
        return [
            types.Tool(
                name=name,
                description=TOOL_DESCRIPTIONS[name],
                inputSchema=_tool_input_schema(name),
            )
            for name in registry.tools()
        ]

    @server.call_tool()
    async def _call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = registry.call_tool(name, arguments)
        if isinstance(result, dict):
            return result
        return {"result": result}

    return server


async def run_mcp_stdio_server_async(root: str | Path = ".memory") -> None:
    """Run the official MCP SDK server over stdio."""

    try:
        from mcp.server.stdio import stdio_server
    except ModuleNotFoundError as exc:
        raise AdapterUnavailable("Install memory-build-runtime[mcp] to run mbr serve --mcp") from exc

    server = create_mcp_sdk_server(root)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def run_mcp_stdio_server(root: str | Path = ".memory") -> None:
    """Run the official MCP SDK server over stdio from synchronous callers."""

    try:
        import anyio
    except ModuleNotFoundError as exc:
        raise AdapterUnavailable("Install memory-build-runtime[mcp] to run mbr serve --mcp") from exc

    anyio.run(run_mcp_stdio_server_async, root)


def create_mcp_server(root: str | Path = ".memory") -> MCPToolRegistry:
    return MCPToolRegistry(root)
