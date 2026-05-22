"""Runtime session service."""

from __future__ import annotations

from pathlib import Path

from mbr.core.ids import new_id
from mbr.core.jsonio import append_jsonl, read_json, write_json
from mbr.core.time import now_iso
from mbr.ir.repository import IRRepository
from mbr.runtime.activation import ActivationGraphBuilder
from mbr.runtime.models import ContextPacket, RuntimeSession, VerificationStatus
from mbr.runtime.packet import ContextPacketBuilder
from mbr.runtime.sculptor import Sculptor
from mbr.runtime.task_frame import make_task_frame


class Runtime:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.ir = IRRepository(self.root)

    def open_session(self, intent: str, budget_tokens: int = 4000, agent_id: str = "unknown", goal: str | None = None) -> RuntimeSession:
        build = self.ir.current_build_id()
        session_id = new_id("session")
        roots, objects = ActivationGraphBuilder(self.ir).activate(
            session_id=session_id,
            intent=intent,
            depth=2,
            build=build,
        )
        task_frame, goal_stack = make_task_frame(intent, goal, roots)
        session = RuntimeSession(
            id=session_id,
            agent_id=agent_id,
            build_id=build,
            task_frame=task_frame,
            goal_stack=goal_stack,
            active={claim_id: obj for claim_id, obj in objects.items() if obj.generation not in {"cold", "quarantine"}},
            cold={claim_id: obj for claim_id, obj in objects.items() if obj.generation == "cold"},
            quarantine={claim_id: obj for claim_id, obj in objects.items() if obj.generation == "quarantine"},
            budget_tokens=budget_tokens,
            opened_at=now_iso(),
        )
        self._write_session(session)
        return session

    def request_context(self, session_id: str, query: str | None = None) -> ContextPacket:
        session = self.load_session(session_id)
        packet = ContextPacketBuilder(self.ir).build(session, query=query)
        session.last_packet_at = now_iso()
        self._write_session(session)
        append_jsonl(self._session_dir(session_id) / "context-packets.jsonl", packet)
        return packet

    def close_session(self, session_id: str) -> None:
        (self._session_dir(session_id) / "closed_at").write_text(now_iso() + "\n", encoding="utf-8")

    def sculpt(
        self,
        session_id: str,
        op: str,
        claim_id: str,
        reason: str | None = None,
        verification_status: VerificationStatus = "requested",
    ) -> RuntimeSession:
        session = self.load_session(session_id)
        sculptor = Sculptor(session)
        if op == "focus":
            session = sculptor.focus(claim_id)
        elif op == "fold":
            session = sculptor.fold(claim_id)
        elif op == "hide":
            session = sculptor.hide(claim_id, reason or "hidden by sculptor")
        elif op == "restore":
            session = sculptor.restore(claim_id)
        elif op == "pin":
            session = sculptor.pin(claim_id)
        elif op == "verify":
            session = sculptor.verify(claim_id, status=verification_status, note=reason)
        elif op == "release":
            session = sculptor.release(claim_id)
        else:
            raise ValueError(f"Unknown sculptor op: {op}")
        self._write_session(session)
        return session

    def load_session(self, session_id: str) -> RuntimeSession:
        return RuntimeSession.model_validate(read_json(self._session_dir(session_id) / "session.json"))

    def _write_session(self, session: RuntimeSession) -> None:
        self._session_dir(session.id).mkdir(parents=True, exist_ok=True)
        write_json(self._session_dir(session.id) / "session.json", session)

    def _session_dir(self, session_id: str) -> Path:
        return self.root / "runtime" / "sessions" / session_id
