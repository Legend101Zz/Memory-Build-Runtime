"""Daemon routing policy."""

from __future__ import annotations

from mbr.evidence.models import EvidenceEvent


class EventRouter:
    def should_process(self, event: EvidenceEvent) -> bool:
        if event.kind in {"tool_call"}:
            return False
        return bool(event.content.strip())

    def is_noise(self, event: EvidenceEvent) -> bool:
        return event.content.strip().lower() in {"ok", "okay", "sounds good", "thanks", "thank you"}
