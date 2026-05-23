"""Reusable architecture-review simulation against the local MBR implementation.

Exercises real `MemoryClient`, `EvidenceStore`, `SourceRepository`, compiler, IR,
runtime, sculptor, and context packet paths. Stays deterministic and offline by
design; live provider credentials are never required.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mbr.api.client import MemoryClient
from mbr.core.ids import new_id
from mbr.core.time import now_iso
from mbr.evidence.models import EventInput, Scope
from mbr.source.models import (
    AddClaimOp,
    AddLinkOp,
    ArtifactDraft,
    ArtifactPatch,
    Claim,
    CreateArtifactOp,
    Link,
    MarkStaleOp,
    QuarantineOp,
    SupersedeClaimOp,
)


@dataclass
class SimulationConfig:
    root: Path = Path("/tmp/mbr-architecture-sim")
    output: Path | None = Path("docs/architecture-review/simulation-results.json")
    stress_events: int = 2000
    stress_artifacts: int = 180
    reset_root: bool = True


@dataclass
class SimulationReport:
    root: str
    started_at: str
    finished_at: str
    scenario_a: dict[str, Any] = field(default_factory=dict)
    scenario_b: dict[str, Any] = field(default_factory=dict)
    scenario_c: dict[str, Any] = field(default_factory=dict)
    scenario_d: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "root": self.root,
            "started_at": self.started_at,
            "scenario_a": self.scenario_a,
            "scenario_b": self.scenario_b,
            "scenario_c": self.scenario_c,
            "scenario_d": self.scenario_d,
            "finished_at": self.finished_at,
        }


def run_simulation(config: SimulationConfig | None = None) -> SimulationReport:
    config = config or SimulationConfig()
    if config.reset_root and config.root.exists():
        shutil.rmtree(config.root)
    config.root.parent.mkdir(parents=True, exist_ok=True)
    client = MemoryClient(config.root)
    client.init()

    started = now_iso()
    report = SimulationReport(root=str(config.root), started_at=started, finished_at=started)
    report.scenario_a = scenario_a(client)
    report.scenario_b = scenario_b(client)
    report.scenario_c = scenario_c(client)
    report.scenario_d = scenario_d(
        client,
        event_count=config.stress_events,
        artifact_count=config.stress_artifacts,
    )
    report.finished_at = now_iso()

    if config.output is not None:
        config.output.parent.mkdir(parents=True, exist_ok=True)
        config.output.write_text(
            json.dumps(report.to_dict(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    return report


def scenario_a(client: MemoryClient) -> dict[str, Any]:
    events = [
        _submit(client, "user_msg", "User prefers compact packets", "scenario-a:user:1"),
        _submit(client, "agent_msg", "Assistant will keep context packets compact.", "scenario-a:assistant:1"),
        _submit(client, "tool_call", "Read src/mbr/runtime/packet.py", "scenario-a:tool:1"),
        _submit(client, "tool_result", "packet builder reads IR every request", "scenario-a:tool-result:1"),
        _submit(client, "user_msg", "Correction: user now prefers detailed packets for architecture reviews", "scenario-a:user:2"),
        _submit(client, "test_result", "context packet test failed for stale warning ordering", "scenario-a:test:1"),
        _submit(client, "user_msg", "Conflicting note: compact packets are still required for quick status updates", "scenario-a:user:3"),
    ]
    now = now_iso()
    seed = ArtifactPatch(
        patch_id=new_id("patch"),
        parent_build_id=client.source.current_build_id(),
        target_artifact_id="user-default",
        evidence_ids=[event.id for event in events[:4]],
        rationale="seed conversational memory",
        proposed_by="architecture-simulation",
        proposed_at=now,
        ops=[
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="user-default",
                    kind="entity",
                    title="Default User",
                    entity_refs=["user:default"],
                    last_modified=now,
                    claims=[
                        _claim("claim_packet_compact", "current", "User prefers compact packets.", events[0].id, predicate="preference", obj="compact packets"),
                        _claim("claim_packet_builder_reads_ir", "current", "Runtime packet construction reads the IR on every context request.", events[3].id, predicate="implementation", obj="packet reads IR"),
                    ],
                ),
            ),
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="task-architecture-review",
                    kind="task",
                    title="Architecture Review",
                    entity_refs=["task:architecture-review"],
                    last_modified=now,
                    metadata={"state": "open"},
                    claims=[_claim("claim_review_task_open", "current", "Architecture review is an active task.", events[1].id, predicate="task", obj="architecture review")],
                ),
            ),
            AddLinkOp(
                kind="add_link",
                artifact_id="task-architecture-review",
                link=_link("link_task_user", "user:default", "depends_on", events[1].id),
            ),
        ],
    )
    client.apply_patch(seed)

    correction = ArtifactPatch(
        patch_id=new_id("patch"),
        parent_build_id=client.source.current_build_id(),
        target_artifact_id="user-default",
        evidence_ids=[event.id for event in events[4:]],
        rationale="exercise correction, stale, and conflict lifecycle",
        proposed_by="architecture-simulation",
        proposed_at=now_iso(),
        ops=[
            SupersedeClaimOp(
                kind="supersede_claim",
                artifact_id="user-default",
                old_claim_id="claim_packet_compact",
                new_claim=_claim(
                    "claim_packet_detailed_reviews",
                    "current",
                    "User prefers detailed packets for architecture reviews.",
                    events[4].id,
                    predicate="preference",
                    obj="detailed architecture packets",
                ),
            ),
            MarkStaleOp(kind="mark_stale", artifact_id="user-default", claim_id="claim_packet_builder_reads_ir", reason="implementation needs re-check"),
            AddClaimOp(
                kind="add_claim",
                artifact_id="user-default",
                claim=_claim(
                    "claim_quick_status_compact",
                    "conflicted",
                    "Compact packets may still be required for quick status updates.",
                    events[6].id,
                    predicate="preference",
                    obj="compact quick status",
                ),
            ),
            QuarantineOp(kind="quarantine", artifact_id="user-default", claim_id="claim_quick_status_compact", reason="conflicts with detailed architecture review preference"),
        ],
    )
    client.apply_patch(correction)
    packet = client.context("user packet preference architecture review", budget_tokens=300)
    artifact = client.source.load_artifact("user-default")
    return {
        "build_id": client.source.current_build_id(),
        "event_count": len(events),
        "claim_statuses": {item.id: item.status for item in artifact.claims},
        "packet_current": [item.claim_id for item in packet.current_claims],
        "packet_historical": [item.claim_id for item in packet.historical_context],
        "packet_warnings": packet.warnings,
        "verification_required": packet.verification_required,
    }


def scenario_b(client: MemoryClient) -> dict[str, Any]:
    first = client.open_session("architecture review packet preference", agent_id="sim-a", goal="review memory lifecycle")
    first_claim = next(iter(first.active), None)
    if first_claim:
        client.pin(first.id, first_claim)
        client.verify(first.id, first_claim, status="requested", note="source-sensitive architecture claim")
        client.close_session(first.id)
    resumed = client.open_session("resume architecture review packet preference", agent_id="sim-b", goal="resume review")
    resumed_packet = client.request_context(resumed.id)
    return {
        "first_session_id": first.id,
        "first_active_count": len(first.active),
        "first_pinned_claim": first_claim,
        "resumed_session_id": resumed.id,
        "resumed_active_count": len(resumed.active),
        "resumed_current_claims": [c.claim_id for c in resumed_packet.current_claims],
        "resumed_warnings": resumed_packet.warnings,
        "closed_marker_exists": (client.root / "runtime" / "sessions" / first.id / "closed_at").exists(),
    }


def scenario_c(client: MemoryClient) -> dict[str, Any]:
    build = client.source.current_build_id()
    build_dir = client.root / "artifacts" / build
    before_hashes = _tree_hashes(build_dir)
    client.render_all()
    after_render_hashes = _tree_hashes(build_dir)
    client.rebuild_ir(build)
    session = client.open_session("runtime hydration architecture review")
    loaded = client.request_context(session.id)
    orphan_edges = _count_orphan_edges(client, build)
    return {
        "build_id": build,
        "artifact_file_count": len(before_hashes),
        "deterministic_except_manifest": _compare_hashes(before_hashes, after_render_hashes),
        "session_roundtrip_id": loaded.task_session_id,
        "session_file_exists": (client.root / "runtime" / "sessions" / session.id / "session.json").exists(),
        "orphan_edges": orphan_edges,
    }


def scenario_d(client: MemoryClient, event_count: int, artifact_count: int) -> dict[str, Any]:
    started = time.perf_counter()
    events = [
        _submit(client, "document", f"stress evidence {idx} for entity {idx % artifact_count}", f"scenario-d:event:{idx}", scope=Scope(project_id="stress"))
        for idx in range(event_count)
    ]
    event_seconds = time.perf_counter() - started
    now = now_iso()
    ops = []
    for idx in range(artifact_count):
        evidence_id = events[idx % len(events)].id
        claims = [
            _claim(f"claim_stress_{idx}_{claim_idx}", "current", f"Stress entity {idx} claim {claim_idx}.", events[(idx + claim_idx) % len(events)].id, predicate="stress", obj=str(idx))
            for claim_idx in range(4)
        ]
        ops.append(
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id=f"stress-{idx}",
                    kind="entity",
                    title=f"Stress Entity {idx}",
                    entity_refs=[f"stress:{idx}"],
                    last_modified=now,
                    claims=claims,
                    links=[_link(f"link_stress_{idx}", f"stress:{(idx + 1) % artifact_count}", "depends_on", evidence_id)],
                ),
            )
        )
    patch_started = time.perf_counter()
    client.apply_patch(
        ArtifactPatch(
            patch_id=new_id("patch"),
            parent_build_id=client.source.current_build_id(),
            target_artifact_id="stress",
            evidence_ids=[event.id for event in events],
            rationale="stress and scale simulation",
            proposed_by="architecture-simulation",
            proposed_at=now_iso(),
            ops=ops,  # type: ignore[arg-type]
        )
    )
    patch_seconds = time.perf_counter() - patch_started
    context_started = time.perf_counter()
    packet = client.context("stress:42", budget_tokens=220)
    context_seconds = time.perf_counter() - context_started
    build = client.source.current_build_id()
    with sqlite3.connect(client.ir.db_path(build)) as conn:
        counts = {
            "claims": conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0],
            "entities": conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0],
            "edges": conn.execute("SELECT COUNT(*) FROM temporal_edges").fetchone()[0],
        }
    return {
        "event_count": event_count,
        "artifact_count": artifact_count,
        "build_id": build,
        "event_append_seconds": round(event_seconds, 4),
        "patch_apply_seconds": round(patch_seconds, 4),
        "context_seconds": round(context_seconds, 4),
        "ir_counts": counts,
        "packet_current_count": len(packet.current_claims),
        "packet_omitted_count": len(packet.omitted_but_reachable),
        "packet_warning_count": len(packet.warnings),
    }


def _submit(client: MemoryClient, kind: str, content: str, pointer: str, scope: Scope | None = None):
    return client.submit_event(EventInput(kind=kind, content=content, source_pointer=pointer, scope=scope or Scope()))  # type: ignore[arg-type]


def _claim(claim_id: str, status: str, text: str, evidence_id: str, *, predicate: str | None = None, obj: str | None = None) -> Claim:
    return Claim(
        id=claim_id,
        status=status,  # type: ignore[arg-type]
        confidence=0.82,
        text=text,
        predicate=predicate,
        object=obj,
        evidence=[evidence_id],
        section="simulation",
        asserted_at=now_iso(),
    )


def _link(link_id: str, to: str, relation: str, evidence_id: str) -> Link:
    return Link(id=link_id, to=to, relation=relation, confidence=0.75, evidence=[evidence_id], asserted_at=now_iso())  # type: ignore[arg-type]


def _tree_hashes(root: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            hashes[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def _compare_hashes(before: dict[str, str], after: dict[str, str]) -> dict[str, list[str]]:
    changed = sorted(path for path, digest in before.items() if after.get(path) != digest)
    added = sorted(path for path in after if path not in before)
    removed = sorted(path for path in before if path not in after)
    return {"changed": changed, "added": added, "removed": removed}


def _count_orphan_edges(client: MemoryClient, build: str) -> dict[str, int]:
    with sqlite3.connect(client.ir.db_path(build)) as conn:
        rows = conn.execute("SELECT from_id, to_id FROM temporal_edges").fetchall()
        known = {row[0] for row in conn.execute("SELECT id FROM claims")}
        known.update(row[0] for row in conn.execute("SELECT id FROM entities"))
        known.update(row[0] for row in conn.execute("SELECT id FROM evidence_spans"))
    return {
        "total_edges": len(rows),
        "to_unknown": sum(1 for _from_id, to_id in rows if to_id not in known),
        "from_unknown": sum(1 for from_id, _to_id in rows if from_id not in known),
    }
