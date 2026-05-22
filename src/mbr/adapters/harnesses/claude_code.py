"""Claude Code-style transcript translator based on observed local harness shapes."""

from __future__ import annotations

from typing import Any

from mbr.evidence.models import EventInput, Scope


def translate_claude_message(message: dict[str, Any], *, session_id: str = "unknown", scope: Scope | None = None) -> list[EventInput]:
    uuid = str(message.get("uuid") or "unknown")
    msg_type = message.get("type")
    source = f"claude:session:{session_id}:message:{uuid}"
    result: list[EventInput] = []
    if msg_type == "user":
        result.append(EventInput(kind="user_msg", content=_text_content(message), source_pointer=source, scope=scope or Scope()))
        return result
    if msg_type == "assistant":
        content = message.get("message", {}).get("content", message.get("content", ""))
        if isinstance(content, list):
            text_parts: list[str] = []
            for block in content:
                if block.get("type") == "tool_use":
                    result.append(
                        EventInput(
                            kind="tool_call",
                            content=str(block.get("input", "")),
                            source_pointer=f"{source}:tool:{block.get('name', 'unknown')}",
                            scope=scope or Scope(),
                            metadata={"tool_name": block.get("name")},
                        )
                    )
                elif block.get("type") == "text":
                    text_parts.append(str(block.get("text", "")))
            if text_parts:
                result.insert(
                    0,
                    EventInput(kind="agent_msg", content="\n".join(text_parts), source_pointer=source, scope=scope or Scope()),
                )
        else:
            result.append(EventInput(kind="agent_msg", content=str(content), source_pointer=source, scope=scope or Scope()))
    return result


def _text_content(message: dict[str, Any]) -> str:
    content = message.get("message", {}).get("content", message.get("content", ""))
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(block.get("text", "")) for block in content if block.get("type") == "text")
    return str(content)
