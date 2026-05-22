"""Simple entity linker seam."""

from __future__ import annotations

from mbr.evidence.models import EvidenceEvent


class Linker:
    def entity_for_event(self, event: EvidenceEvent) -> str:
        if event.scope.project_id:
            return f"project:{event.scope.project_id}"
        if event.scope.task_id:
            return f"task:{event.scope.task_id}"
        return "user:default"

    def artifact_for_entity(self, entity_id: str) -> str:
        return entity_id.replace(":", "-")
