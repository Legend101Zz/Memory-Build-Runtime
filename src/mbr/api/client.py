"""Public Python API for MBR v2."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mbr.compiler.builder import Compiler
from mbr.evidence.models import EventInput, EvidenceEvent
from mbr.evidence.store import EvidenceStore
from mbr.ir.repository import IRRepository
from mbr.runtime.models import ContextPacket, RuntimeSession, VerificationStatus
from mbr.runtime.service import Runtime
from mbr.source.models import ArtifactPatch, Commit
from mbr.source.repository import SourceRepository


class MemoryClient:
    """High-level harness-agnostic local API."""

    def __init__(self, root: str | Path = ".memory") -> None:
        self.root = Path(root)
        self.evidence = EvidenceStore(self.root)
        self.source = SourceRepository(self.root)
        self.ir = IRRepository(self.root)

    def init(self) -> None:
        self.source.init()

    def submit_event(self, event_input: EventInput) -> EvidenceEvent:
        return self.evidence.append_event(event_input)

    def apply_patch(self, patch: ArtifactPatch) -> Commit:
        commit = self.source.apply_patch(patch)
        self.rebuild_ir(commit.build_id)
        return commit

    def recover_source_transactions(self, dry_run: bool = False) -> dict[str, Any]:
        return self.source.recover_transactions(dry_run=dry_run)

    def rebuild_ir(self, build: str | None = None) -> Path:
        return self.ir.rebuild(build)

    def render_all(self) -> list[str]:
        manifest = Compiler(self.root).compile(build=self.source.current_build_id())
        return [artifact.path for artifact in manifest.artifacts]

    def open_session(self, intent: str, budget_tokens: int = 4000, agent_id: str = "unknown", goal: str | None = None) -> RuntimeSession:
        self.rebuild_ir()
        return Runtime(self.root).open_session(intent, budget_tokens=budget_tokens, agent_id=agent_id, goal=goal)

    def request_context(self, session_id: str, query: str | None = None) -> ContextPacket:
        return Runtime(self.root).request_context(session_id, query=query)

    def close_session(self, session_id: str) -> None:
        Runtime(self.root).close_session(session_id)

    def sculpt(
        self,
        session_id: str,
        op: str,
        claim_id: str,
        reason: str | None = None,
        verification_status: VerificationStatus = "requested",
    ) -> RuntimeSession:
        return Runtime(self.root).sculpt(
            session_id,
            op,
            claim_id,
            reason=reason,
            verification_status=verification_status,
        )

    def focus(self, session_id: str, claim_id: str) -> RuntimeSession:
        return self.sculpt(session_id, "focus", claim_id)

    def fold(self, session_id: str, claim_id: str) -> RuntimeSession:
        return self.sculpt(session_id, "fold", claim_id)

    def hide(self, session_id: str, claim_id: str, reason: str = "hidden by client") -> RuntimeSession:
        return self.sculpt(session_id, "hide", claim_id, reason=reason)

    def restore(self, session_id: str, claim_id: str) -> RuntimeSession:
        return self.sculpt(session_id, "restore", claim_id)

    def pin(self, session_id: str, claim_id: str) -> RuntimeSession:
        return self.sculpt(session_id, "pin", claim_id)

    def verify(
        self,
        session_id: str,
        claim_id: str,
        status: VerificationStatus = "requested",
        note: str | None = None,
    ) -> RuntimeSession:
        return self.sculpt(session_id, "verify", claim_id, reason=note, verification_status=status)

    def release(self, session_id: str, claim_id: str) -> RuntimeSession:
        return self.sculpt(session_id, "release", claim_id)

    def context(self, intent: str, budget_tokens: int = 4000, agent_id: str = "unknown") -> ContextPacket:
        session = self.open_session(intent, budget_tokens=budget_tokens, agent_id=agent_id)
        return self.request_context(session.id)

    @property
    def store(self) -> SourceRepository:
        """Compatibility alias for older MVP callers."""

        return self.source
