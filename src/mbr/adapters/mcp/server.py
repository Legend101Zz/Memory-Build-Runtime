"""MCP adapter tools for MBR.

The module exposes a small pure-Python registry used by tests and can be wired
to the official MCP SDK when that optional dependency is installed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mbr.api.client import MemoryClient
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


def create_mcp_server(root: str | Path = ".memory") -> MCPToolRegistry:
    return MCPToolRegistry(root)
