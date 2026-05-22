"""Sculptor-style focus operations for runtime sessions."""

from __future__ import annotations

from mbr.core.time import now_iso
from mbr.runtime.models import RuntimeSession, VerificationQueueItem, VerificationStatus


class Sculptor:
    def __init__(self, session: RuntimeSession) -> None:
        self.session = session

    def focus(self, claim_id: str) -> RuntimeSession:
        obj = self._restore_object(claim_id)
        if obj:
            obj.sculptor_state = "focused"
            self.session.active[claim_id] = obj
        return self.session

    def fold(self, claim_id: str) -> RuntimeSession:
        if claim_id in self.session.active:
            self.session.active[claim_id].sculptor_state = "folded"
        return self.session

    def hide(self, claim_id: str, reason: str = "hidden by sculptor") -> RuntimeSession:
        obj = self.session.active.pop(claim_id, None)
        if obj:
            obj.sculptor_state = "hidden"
            self.session.cold[claim_id] = obj
            self.session.hidden[claim_id] = reason
        return self.session

    def restore(self, claim_id: str) -> RuntimeSession:
        return self.focus(claim_id)

    def pin(self, claim_id: str) -> RuntimeSession:
        obj = self._restore_object(claim_id)
        if obj:
            obj.sculptor_state = "pinned"
            if self.session.id not in obj.pinned_by:
                obj.pinned_by.append(self.session.id)
            self.session.active[claim_id] = obj
        return self.session

    def verify(self, claim_id: str, status: VerificationStatus = "requested", note: str | None = None) -> RuntimeSession:
        obj = self._find_object(claim_id)
        if obj:
            obj.must_verify_before_use = status not in {"passed", "released", "expired"}
            now = now_iso()
            existing = self.session.verification_queue.get(claim_id)
            requested_at = existing.requested_at if existing else now
            self.session.verification_queue[claim_id] = VerificationQueueItem(
                claim_id=claim_id,
                status=status,
                requested_at=requested_at,
                updated_at=now,
                reason=note or (existing.reason if existing else "runtime verification requested"),
                checked_at=now if status in {"checked", "passed", "failed"} else (existing.checked_at if existing else None),
                result=note if status in {"checked", "passed", "failed", "expired", "released"} else (existing.result if existing else None),
            )
        return self.session

    def release(self, claim_id: str) -> RuntimeSession:
        obj = self.session.active.get(claim_id)
        if obj:
            obj.sculptor_state = "released"
            obj.pinned_by = [item for item in obj.pinned_by if item != self.session.id]
            obj.must_verify_before_use = False
        if claim_id in self.session.verification_queue:
            self.verify(claim_id, status="released", note="released by sculptor")
        return self.session

    def _restore_object(self, claim_id: str):
        return self.session.active.get(claim_id) or self.session.cold.pop(claim_id, None) or self.session.quarantine.get(claim_id)

    def _find_object(self, claim_id: str):
        return self.session.active.get(claim_id) or self.session.cold.get(claim_id) or self.session.quarantine.get(claim_id)
