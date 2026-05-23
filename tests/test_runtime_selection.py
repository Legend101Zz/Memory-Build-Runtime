from __future__ import annotations

from pathlib import Path

from mbr.api.client import MemoryClient
from mbr.core.ids import new_id
from mbr.core.time import now_iso
from mbr.evidence.models import EventInput
from mbr.runtime.selection import RuntimeSelectionResult, select_for_packet
from mbr.runtime.service import Runtime
from mbr.source.models import (
    AddClaimOp,  # noqa: F401
    ArtifactDraft,
    ArtifactPatch,
    Claim,
    CreateArtifactOp,
    MarkStaleOp,  # noqa: F401
    QuarantineOp,  # noqa: F401
)


def _client(root: Path) -> MemoryClient:
    client = MemoryClient(root)
    client.init()
    return client


def _seed_two_claims(client: MemoryClient) -> tuple[str, str]:
    event = client.submit_event(
        EventInput(kind="user_msg", content="seed", source_pointer="test:seed")
    )
    now = now_iso()
    client.apply_patch(
        ArtifactPatch(
            patch_id=new_id("patch"),
            parent_build_id=client.source.current_build_id(),
            target_artifact_id="user-default",
            evidence_ids=[event.id],
            rationale="seed",
            proposed_by="test",
            proposed_at=now,
            ops=[
                CreateArtifactOp(
                    kind="create_artifact",
                    artifact=ArtifactDraft(
                        artifact_id="user-default",
                        kind="entity",
                        title="User",
                        entity_refs=["user:default"],
                        last_modified=now,
                        claims=[
                            Claim(
                                id="claim_alpha",
                                status="current",
                                confidence=0.9,
                                text="Alpha claim text.",
                                predicate="p",
                                object="alpha",
                                evidence=[event.id],
                                section="s",
                                asserted_at=now,
                            ),
                            Claim(
                                id="claim_beta",
                                status="current",
                                confidence=0.8,
                                text="Beta claim text.",
                                predicate="p",
                                object="beta",
                                evidence=[event.id],
                                section="s",
                                asserted_at=now,
                            ),
                        ],
                    ),
                )
            ],
        )
    )
    return "claim_alpha", "claim_beta"


def test_ir_get_claims_by_ids_hydrates_known_and_skips_missing(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, beta = _seed_two_claims(client)
    rows = client.ir.get_claims_by_ids([alpha, "claim_missing", beta])
    by_id = {row.claim_id: row for row in rows}
    assert [r.claim_id for r in rows] == [alpha, beta]
    assert set(by_id) == {alpha, beta}
    assert by_id[alpha].text == "Alpha claim text."
    assert by_id[beta].status == "current"
    assert by_id[alpha].selection_reason == "runtime hydration"


def test_select_for_packet_partitions_session_state(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, beta = _seed_two_claims(client)
    session = client.open_session("user default")
    # Move beta to cold via hide
    client.hide(session.id, beta, reason="too noisy")
    session = Runtime(client.root).load_session(session.id)
    result = select_for_packet(session, client.ir, query=None)
    assert isinstance(result, RuntimeSelectionResult)
    selected_ids = [c.claim.claim_id for c in result.selected]
    assert alpha in selected_ids
    assert beta not in selected_ids
    omitted_ids = [c.claim_id for c in result.omitted]
    assert beta in omitted_ids
    omitted_reasons = {c.claim_id: c.reason for c in result.omitted}
    assert "hidden" in omitted_reasons[beta].lower()


def test_packet_build_reflects_session_active_set(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, beta = _seed_two_claims(client)
    session = client.open_session("user default")
    packet = client.request_context(session.id)
    current_ids = {c.claim_id for c in packet.current_claims}
    assert {alpha, beta}.issubset(current_ids)
    # Citation present for every selected claim
    cited = {c.claim_id for c in packet.citations}
    assert cited == current_ids
    for citation in packet.citations:
        assert citation.evidence_ids, f"citation for {citation.claim_id} has no evidence_ids"


def test_hidden_claim_absent_from_active_constraints(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, beta = _seed_two_claims(client)
    session = client.open_session("user default")
    client.hide(session.id, beta, reason="too noisy")
    packet = client.request_context(session.id)
    current_ids = [c.claim_id for c in packet.current_claims]
    assert beta not in current_ids
    assert all(beta not in text for text in packet.active_constraints)
    omitted_reasons = {o.claim_id: o.reason for o in packet.omitted_but_reachable}
    assert beta in omitted_reasons, f"{beta} should be in omitted_but_reachable"
    assert "hidden" in omitted_reasons[beta].lower()


def test_pinned_claim_survives_tight_budget(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, beta = _seed_two_claims(client)
    session = client.open_session("user default", budget_tokens=4)
    client.pin(session.id, beta)
    packet = client.request_context(session.id)
    current_ids = [c.claim_id for c in packet.current_claims]
    assert beta in current_ids
    omitted_ids = {o.claim_id for o in packet.omitted_but_reachable}
    assert beta not in omitted_ids


def test_folded_claim_appears_compactly(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, _beta = _seed_two_claims(client)
    session = client.open_session("user default")
    client.fold(session.id, alpha)
    packet = client.request_context(session.id)
    assert any("[folded]" in text for text in packet.active_constraints)
    assert alpha in [c.claim_id for c in packet.current_claims], f"{alpha} missing from current_claims"
    reasons = packet.selection_reasons
    assert "folded" in reasons[alpha].lower()


def test_released_claim_can_be_omitted_under_budget(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, beta = _seed_two_claims(client)
    session = client.open_session("user default", budget_tokens=6)
    client.release(session.id, beta)
    packet = client.request_context(session.id)
    omitted_ids = {o.claim_id for o in packet.omitted_but_reachable}
    assert beta in omitted_ids
    omitted_reasons = {o.claim_id: o.reason for o in packet.omitted_but_reachable}
    assert "released" in omitted_reasons[beta].lower()


def test_verification_queue_surfaces_in_warnings(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, _beta = _seed_two_claims(client)
    session = client.open_session("user default")
    client.verify(session.id, alpha, status="requested", note="confirm with source")
    packet = client.request_context(session.id)
    assert alpha in packet.verification_required
    assert any("requested" in w and alpha in w for w in packet.warnings)


def test_packet_still_cites_evidence(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, beta = _seed_two_claims(client)
    session = client.open_session("user default")
    packet = client.request_context(session.id)
    by_claim = {c.claim_id: c for c in packet.citations}
    assert set(by_claim) == {alpha, beta}
    for citation in packet.citations:
        assert citation.evidence_ids, f"expected evidence ids for {citation.claim_id}"
