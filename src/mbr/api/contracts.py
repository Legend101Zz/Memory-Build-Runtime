"""Harness-facing API contracts."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from mbr.evidence.models import EventInput, EvidenceEvent
from mbr.runtime.models import ContextPacket, RuntimeSession
from mbr.source.models import ArtifactPatch, Commit


class MemoryAPI(Protocol):
    def init(self) -> None: ...

    def submit_event(self, event_input: EventInput) -> EvidenceEvent: ...

    def apply_patch(self, patch: ArtifactPatch) -> Commit: ...

    def rebuild_ir(self) -> Path: ...

    def open_session(self, intent: str, budget_tokens: int = 4000, agent_id: str = "unknown") -> RuntimeSession: ...

    def request_context(self, session_id: str, query: str | None = None) -> ContextPacket: ...
