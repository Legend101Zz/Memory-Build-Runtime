"""Generic coding-agent event translator."""

from __future__ import annotations

from typing import Any

from mbr.evidence.models import EventInput, Scope

KIND_MAP = {
    "user": "user_msg",
    "assistant": "agent_msg",
    "agent": "agent_msg",
    "tool_call": "tool_call",
    "tool_result": "tool_result",
    "diff": "file_diff",
    "test": "test_result",
    "document": "document",
}


def translate_event(payload: dict[str, Any]) -> EventInput:
    raw_kind = str(payload.get("kind") or payload.get("type") or "document")
    scope_data = payload.get("scope") or {}
    return EventInput(
        kind=KIND_MAP.get(raw_kind, raw_kind),  # type: ignore[arg-type]
        content=str(payload.get("content") or payload.get("text") or ""),
        source_pointer=str(payload.get("source_pointer") or payload.get("source") or "generic:event"),
        observed_at=payload.get("observed_at"),
        scope=Scope.model_validate(scope_data),
        metadata={key: value for key, value in (payload.get("metadata") or {}).items() if _metadata_value(value)},
    )


def _metadata_value(value: Any) -> bool:
    return value is None or isinstance(value, str | int | float | bool)
