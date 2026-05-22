"""Codex-style event translator."""

from __future__ import annotations

from typing import Any

from mbr.adapters.harnesses.generic import translate_event
from mbr.evidence.models import EventInput


def translate_codex_event(payload: dict[str, Any]) -> EventInput:
    role = payload.get("role") or payload.get("type") or payload.get("kind")
    source = payload.get("source_pointer") or f"codex:thread:{payload.get('thread_id', 'unknown')}:turn:{payload.get('turn_id', 'unknown')}"
    return translate_event(
        {
            **payload,
            "kind": "user" if role == "user" else "assistant" if role == "assistant" else role,
            "content": payload.get("content") or payload.get("message") or "",
            "source_pointer": source,
        }
    )
