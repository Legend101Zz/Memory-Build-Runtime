"""Aider-style event translator."""

from __future__ import annotations

from typing import Any

from mbr.evidence.models import EventInput, Scope


def translate_aider_event(payload: dict[str, Any]) -> EventInput:
    kind = "file_diff" if payload.get("diff") else "user_msg" if payload.get("role") == "user" else "agent_msg"
    content = payload.get("diff") or payload.get("content") or payload.get("message") or ""
    return EventInput(
        kind=kind,  # type: ignore[arg-type]
        content=str(content),
        source_pointer=str(payload.get("source_pointer") or f"aider:session:{payload.get('session_id', 'unknown')}"),
        scope=Scope.model_validate(payload.get("scope") or {}),
    )
