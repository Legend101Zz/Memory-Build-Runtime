"""SWE-agent-style event translator."""

from __future__ import annotations

from typing import Any

from mbr.evidence.models import EventInput, Scope


def translate_swe_agent_event(payload: dict[str, Any]) -> EventInput:
    action = str(payload.get("action") or payload.get("kind") or "")
    if action in {"run_tests", "test_result"}:
        kind = "test_result"
    elif action in {"edit", "patch", "diff"}:
        kind = "file_diff"
    elif action in {"command", "tool_result"}:
        kind = "tool_result"
    else:
        kind = "document"
    return EventInput(
        kind=kind,  # type: ignore[arg-type]
        content=str(payload.get("content") or payload.get("observation") or payload.get("result") or ""),
        source_pointer=str(payload.get("source_pointer") or f"swe-agent:trajectory:{payload.get('trajectory_id', 'unknown')}"),
        scope=Scope.model_validate(payload.get("scope") or {}),
    )
