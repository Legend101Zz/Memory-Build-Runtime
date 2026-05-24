from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest
from typer.testing import CliRunner

from mbr.adapters.cli.app import app
from mbr.adapters.harnesses.claude_code import translate_claude_message
from mbr.adapters.harnesses.generic import translate_event
from mbr.adapters.mcp import create_mcp_server
from mbr.api.client import MemoryClient
from mbr.core.errors import ValidationFailure
from mbr.core.ids import new_id
from mbr.core.time import now_iso
from mbr.daemon.config import DaemonConfig
from mbr.daemon.decision_policy import classify_event
from mbr.daemon.proposer import (
    FakePatchProposer,
    LocalOpenAICompatibleProposer,
    OpenAICompatibleProposer,
    OpenAIStructuredOutputProposer,
    OpenRouterProposer,
    ProviderRequest,
    build_proposer,
    propose_with_validation,
)
from mbr.evidence.models import EventInput, Scope, SourceSpan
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
    RejectAsNoiseOp,
    RemoveLinkOp,
    SupersedeClaimOp,
    UpdateClaimOp,
)


def _client(root: Path) -> MemoryClient:
    client = MemoryClient(root)
    client.init()
    return client


def _create_user_patch(client: MemoryClient, event_id: str, observed_at: str, *, object_value: str = "light mode") -> ArtifactPatch:
    return ArtifactPatch(
        patch_id=new_id("patch"),
        parent_build_id=client.source.current_build_id(),
        target_artifact_id="user-default",
        evidence_ids=[event_id],
        rationale="seed user preference",
        proposed_by="test",
        proposed_at=now_iso(),
        ops=[
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="user-default",
                    kind="entity",
                    title="User Default",
                    entity_refs=["user:default"],
                    last_modified=now_iso(),
                    claims=[
                        Claim(
                            id="claim_theme",
                            status="current",
                            confidence=0.9,
                            text=f"User prefers {object_value}.",
                            predicate="theme_pref",
                            object=object_value,
                            evidence=[event_id],
                            section="preferences",
                            asserted_at=now_iso(),
                            valid_from=observed_at,
                        )
                    ],
                ),
            )
        ],
    )


def test_evidence_append_spans_blobs_and_dedupe_hash(tmp_path):
    client = _client(tmp_path / ".memory")
    event = client.submit_event(
        EventInput(
            kind="document",
            content="Artifact JSON is canonical.",
            source_pointer="file:docs/source.md",
            spans=[
                SourceSpan(
                    id="span_doc_1",
                    event_id="pending",
                    source_pointer="file:docs/source.md",
                    start_line=1,
                    end_line=3,
                )
            ],
        )
    )
    duplicate = client.submit_event(EventInput(kind="document", content="Artifact JSON is canonical.", source_pointer="file:docs/source.md"))
    blob = client.evidence.write_blob(event_id=event.id, kind="document", content="large document", source_pointer="file:large.md")

    assert event.content_hash == duplicate.content_hash
    assert duplicate.duplicate_of == event.id
    assert client.evidence.load_spans()[event.span_ids[0]].source_pointer == "file:docs/source.md"
    assert client.evidence.load_blobs()[blob.id].content_hash == blob.content_hash


def test_evidence_hash_index_is_derived_and_rebuildable(tmp_path):
    client = _client(tmp_path / ".memory")
    event = client.submit_event(EventInput(kind="document", content="Derived hash index.", source_pointer="test:index"))
    duplicate = client.submit_event(EventInput(kind="document", content="Derived hash index.", source_pointer="test:index"))

    index_path = client.evidence.hash_index_path
    assert index_path.exists()
    assert duplicate.duplicate_of == event.id

    index_path.unlink()
    report = client.evidence.audit_hash_index(rebuild=True)
    assert report["ok"] is True
    assert report["rebuilt"] is True
    assert report["event_count"] == 2
    assert report["indexed_hash_count"] == 1
    assert index_path.exists()


def test_cli_evidence_audit_rebuilds_hash_index(tmp_path):
    from typer.testing import CliRunner

    from mbr.adapters.cli.app import app

    client = _client(tmp_path / ".memory")
    client.submit_event(EventInput(kind="document", content="CLI audit rebuilds.", source_pointer="test:index"))
    client.evidence.hash_index_path.unlink()

    result = CliRunner().invoke(app, ["evidence", "audit", "--root", str(tmp_path / ".memory")])
    assert result.exit_code == 0, result.output
    assert '"ok": true' in result.output
    assert client.evidence.hash_index_path.exists()


def test_cli_inspect_build_packet_and_session(tmp_path):
    from typer.testing import CliRunner

    from mbr.adapters.cli.app import app

    root = tmp_path / ".memory"
    client = _client(root)
    event = client.submit_event(EventInput(kind="user_msg", content="User prefers inspectable sandboxes", source_pointer="test:inspect"))
    client.apply_patch(_create_user_patch(client, event.id, event.observed_at))

    runner = CliRunner()
    build_result = runner.invoke(app, ["inspect", "build", "--root", str(root)])
    assert build_result.exit_code == 0, build_result.output
    assert '"build_id": "build_002"' in build_result.output
    assert '"event_count": 1' in build_result.output

    packet_result = runner.invoke(app, ["inspect", "packet", "--root", str(root), "--intent", "inspectable sandboxes"])
    assert packet_result.exit_code == 0, packet_result.output
    assert '"current_claim_ids"' in packet_result.output

    session = client.open_session("inspectable sandboxes", agent_id="test")
    client.request_context(session.id)
    session_result = runner.invoke(app, ["inspect", "session", "--root", str(root), "--id", session.id])
    assert session_result.exit_code == 0, session_result.output
    assert f'"session_id": "{session.id}"' in session_result.output
    assert '"active_count"' in session_result.output


def test_patch_ops_commit_compiler_ir_runtime_supersede_flow(tmp_path):
    client = _client(tmp_path / ".memory")
    event_1 = client.submit_event(EventInput(kind="user_msg", content="User prefers light mode", source_pointer="test:turn1"))
    first_commit = client.apply_patch(_create_user_patch(client, event_1.id, event_1.observed_at))
    assert first_commit.build_id == "build_002"
    assert (tmp_path / ".memory" / "artifacts" / "build_002" / "index.md").exists()
    assert (tmp_path / ".memory" / "artifacts" / "build_002" / "manifest.json").exists()

    event_2 = client.submit_event(EventInput(kind="user_msg", content="User switched to dark mode", source_pointer="test:turn2"))
    supersede = ArtifactPatch(
        patch_id=new_id("patch"),
        parent_build_id=client.source.current_build_id(),
        target_artifact_id="user-default",
        evidence_ids=[event_2.id],
        rationale="newer preference supersedes previous theme preference",
        proposed_by="test",
        proposed_at=now_iso(),
        ops=[
            SupersedeClaimOp(
                kind="supersede_claim",
                artifact_id="user-default",
                old_claim_id="claim_theme",
                new_claim=Claim(
                    id="claim_theme_dark",
                    status="current",
                    confidence=0.93,
                    text="User prefers dark mode.",
                    predicate="theme_pref",
                    object="dark mode",
                    evidence=[event_2.id],
                    section="preferences",
                    asserted_at=now_iso(),
                    valid_from=event_2.observed_at,
                ),
            ),
            AddLinkOp(
                kind="add_link",
                artifact_id="user-default",
                link=Link(
                    id="link_theme_supersedes",
                    to="claim_theme_dark",
                    relation="supersedes",
                    confidence=0.95,
                    evidence=[event_2.id],
                    asserted_at=now_iso(),
                ),
            ),
        ],
    )
    second_commit = client.apply_patch(supersede)
    assert second_commit.build_id == "build_003"

    packet = client.context("user theme preference")
    assert [claim.text for claim in packet.current_claims] == ["User prefers dark mode."]
    assert packet.historical_context[0].claim_id == "claim_theme"
    assert packet.citations[0].evidence_ids == [event_2.id]
    assert "selection_reason" in packet.rendered_markdown
    assert client.ir.get_provenance("claim_theme_dark")
    conn = sqlite3.connect(client.ir.db_path(second_commit.build_id))
    try:
        assert conn.execute("SELECT value FROM ir_metadata WHERE key = 'schema_version'").fetchone()[0] == "1"
    finally:
        conn.close()


def test_update_mark_stale_quarantine_remove_link_and_noise_ops(tmp_path):
    client = _client(tmp_path / ".memory")
    event = client.submit_event(EventInput(kind="user_msg", content="User prefers light mode", source_pointer="test:turn1"))
    client.apply_patch(_create_user_patch(client, event.id, event.observed_at))
    event_2 = client.submit_event(EventInput(kind="user_msg", content="correction and noise", source_pointer="test:turn2"))
    patch = ArtifactPatch(
        patch_id=new_id("patch"),
        parent_build_id=client.source.current_build_id(),
        target_artifact_id="user-default",
        evidence_ids=[event_2.id],
        rationale="exercise patch ops",
        proposed_by="test",
        proposed_at=now_iso(),
        ops=[
            UpdateClaimOp(kind="update_claim", artifact_id="user-default", claim_id="claim_theme", updates={"confidence": 0.95}),
            AddClaimOp(
                kind="add_claim",
                artifact_id="user-default",
                claim=Claim(
                    id="claim_tmp",
                    status="tentative",
                    confidence=0.5,
                    text="Temporary claim.",
                    evidence=[event_2.id],
                    section="tmp",
                    asserted_at=now_iso(),
                ),
            ),
            MarkStaleOp(kind="mark_stale", artifact_id="user-default", claim_id="claim_tmp", reason="temporary state expired"),
            AddLinkOp(
                kind="add_link",
                artifact_id="user-default",
                link=Link(
                    id="link_tmp",
                    to="claim_tmp",
                    relation="mentions",
                    confidence=0.5,
                    evidence=[event_2.id],
                    asserted_at=now_iso(),
                ),
            ),
            RemoveLinkOp(kind="remove_link", artifact_id="user-default", link_id="link_tmp"),
            QuarantineOp(kind="quarantine", artifact_id="user-default", claim_id="claim_theme", reason="conflicting correction"),
            RejectAsNoiseOp(kind="reject_as_noise", event_id=event_2.id, reason="no durable memory"),
        ],
    )
    client.apply_patch(patch)
    artifact = client.source.load_artifact("user-default")
    assert artifact.claims[0].status == "quarantine"
    assert artifact.claims[0].requires_verification is True
    assert not artifact.links
    assert (tmp_path / ".memory" / "source" / "noise.jsonl").exists()


def test_validation_rejects_missing_evidence_and_scope_mismatch_without_new_build(tmp_path):
    client = _client(tmp_path / ".memory")
    event = client.submit_event(EventInput(kind="user_msg", content="User prefers tabs", source_pointer="test:turn1"))
    client.apply_patch(_create_user_patch(client, event.id, event.observed_at, object_value="tabs"))
    bad_evidence = ArtifactPatch(
        patch_id="patch_bad_evidence",
        parent_build_id=client.source.current_build_id(),
        target_artifact_id="user-default",
        evidence_ids=["missing"],
        rationale="bad",
        proposed_by="test",
        proposed_at=now_iso(),
        ops=[RejectAsNoiseOp(kind="reject_as_noise", event_id="missing", reason="bad")],
    )
    with pytest.raises(ValidationFailure):
        client.apply_patch(bad_evidence)
    assert client.source.current_build_id() == "build_002"

    event_2 = client.submit_event(
        EventInput(
            kind="user_msg",
            content="Use spaces for this project",
            source_pointer="test:turn2",
            scope=Scope(project_id="demo"),
        )
    )
    scoped_supersede = ArtifactPatch(
        patch_id="patch_scope_bad",
        parent_build_id=client.source.current_build_id(),
        target_artifact_id="user-default",
        evidence_ids=[event_2.id],
        rationale="wrongly overwrite global with project scope",
        proposed_by="test",
        proposed_at=now_iso(),
        ops=[
            SupersedeClaimOp(
                kind="supersede_claim",
                artifact_id="user-default",
                old_claim_id="claim_theme",
                new_claim=Claim(
                    id="claim_spaces",
                    status="current",
                    confidence=0.8,
                    text="Use spaces for this project.",
                    predicate="theme_pref",
                    object="spaces",
                    evidence=[event_2.id],
                    section="style",
                    asserted_at=now_iso(),
                    scope=Scope(project_id="demo"),
                ),
            )
        ],
    )
    with pytest.raises(ValidationFailure):
        client.apply_patch(scoped_supersede)
    assert client.source.current_build_id() == "build_002"


def test_failure_modes_context_budget_contradiction_code_verify_multihop_and_rot_proxy(tmp_path):
    client = _client(tmp_path / ".memory")
    events = [client.submit_event(EventInput(kind="document", content=f"evidence {idx}", source_pointer=f"test:e{idx}")) for idx in range(8)]
    now = now_iso()
    patch = ArtifactPatch(
        patch_id=new_id("patch"),
        parent_build_id=client.source.current_build_id(),
        target_artifact_id="project-demo",
        evidence_ids=[event.id for event in events],
        rationale="failure catalog fixture",
        proposed_by="test",
        proposed_at=now,
        ops=[
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="project-demo",
                    kind="project",
                    title="Project Demo",
                    entity_refs=["project:demo"],
                    last_modified=now,
                    claims=[
                        Claim(
                            id=f"claim_budget_{idx}",
                            status="current",
                            confidence=0.5 + idx / 20,
                            text="Long reachable context claim " + ("x" * 120),
                            evidence=[events[idx].id],
                            section="budget",
                            asserted_at=now,
                        )
                        for idx in range(6)
                    ],
                ),
            ),
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="decision-demo",
                    kind="decision",
                    title="Decision Demo",
                    entity_refs=["decision:demo"],
                    last_modified=now,
                    claims=[
                        Claim(
                            id="claim_decision",
                            status="current",
                            confidence=0.9,
                            text="The demo task depends on the source repository validator.",
                            evidence=[events[6].id],
                            section="decision",
                            asserted_at=now,
                        )
                    ],
                ),
            ),
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="procedure-demo",
                    kind="procedure",
                    title="Procedure Demo",
                    entity_refs=["procedure:demo"],
                    last_modified=now,
                    claims=[
                        Claim(
                            id="claim_code",
                            status="current",
                            confidence=0.9,
                            text="file:src/mbr/source/repository.py applies ArtifactPatch objects.",
                            evidence=[events[7].id],
                            section="code",
                            asserted_at=now,
                            requires_verification=True,
                        )
                    ],
                ),
            ),
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="contradiction-demo",
                    kind="contradiction",
                    title="Contradiction Demo",
                    entity_refs=["contradiction:demo"],
                    last_modified=now,
                    claims=[
                        Claim(
                            id="claim_conflict",
                            status="conflicted",
                            confidence=0.7,
                            text="A conflicting memory exists and must be resolved.",
                            evidence=[events[0].id],
                            section="conflict",
                            asserted_at=now,
                        )
                    ],
                ),
            ),
            AddLinkOp(
                kind="add_link",
                artifact_id="project-demo",
                link=Link(
                    id="link_project_decision",
                    to="decision:demo",
                    relation="depends_on",
                    confidence=0.9,
                    evidence=[events[6].id],
                    asserted_at=now,
                ),
            ),
            AddLinkOp(
                kind="add_link",
                artifact_id="decision-demo",
                link=Link(
                    id="link_decision_procedure",
                    to="procedure:demo",
                    relation="depends_on",
                    confidence=0.9,
                    evidence=[events[7].id],
                    asserted_at=now,
                ),
            ),
            AddLinkOp(
                kind="add_link",
                artifact_id="project-demo",
                link=Link(
                    id="link_project_conflict",
                    to="contradiction:demo",
                    relation="contradicts",
                    confidence=0.9,
                    evidence=[events[0].id],
                    asserted_at=now,
                ),
            ),
        ],
    )
    client.apply_patch(patch)
    packet = client.context("project demo edit source repository validator", budget_tokens=80)

    assert packet.omitted_but_reachable
    assert packet.warnings[0] == "Source verification required before high-risk use."
    assert "claim_code" in packet.verification_required
    assert "claim_conflict" in "\n".join(packet.warnings)
    assert client.ir.what_would_break_if_removed("project:demo")
    assert client.ir.explain_activation("project demo")["edge_count"] >= 2
    assert packet.rendered_markdown.index("## Active Constraints") < packet.rendered_markdown.index("## Historical Context")
    all_reachable = client.ir.claims_for_neighborhood(["project:demo"], depth=2)
    assert len(packet.current_claims) < len([claim for claim in all_reachable if claim.status == "current"])


def test_fts_exact_entity_beats_naive_similarity(tmp_path):
    client = _client(tmp_path / ".memory")
    event = client.submit_event(EventInput(kind="document", content="The exact entity is file:src/mbr/source/repository.py", source_pointer="test"))
    patch = ArtifactPatch(
        patch_id=new_id("patch"),
        parent_build_id=client.source.current_build_id(),
        target_artifact_id="file-repository",
        evidence_ids=[event.id],
        rationale="exact entity",
        proposed_by="test",
        proposed_at=now_iso(),
        ops=[
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="file-repository",
                    kind="entity",
                    title="Source Repository File",
                    entity_refs=["file:src/mbr/source/repository.py"],
                    last_modified=now_iso(),
                    claims=[
                        Claim(
                            id="claim_file_exact",
                            status="current",
                            confidence=0.95,
                            text="file:src/mbr/source/repository.py contains source patch validation.",
                            evidence=[event.id],
                            section="code",
                            asserted_at=now_iso(),
                            requires_verification=True,
                        )
                    ],
                ),
            )
        ],
    )
    client.apply_patch(patch)
    assert client.ir.resolve_entity("file:src/mbr/source/repository.py")[0] == "file:src/mbr/source/repository.py"


def test_fake_proposer_decision_policy_cases(tmp_path):
    client = _client(tmp_path / ".memory")
    event = client.submit_event(EventInput(kind="user_msg", content="User prefers compact packets", source_pointer="test"))
    novelty = FakePatchProposer().propose(event, client.source.current_build_id(), [])
    assert classify_event(event.content, [], scoped=False) == "novelty"
    commit = client.apply_patch(novelty)
    existing = client.ir.claims_for_neighborhood(["user:default"], depth=1, build=commit.build_id)
    assert classify_event("User prefers compact packets", existing) == "reinforcement"
    assert classify_event("User switched to verbose packets", existing) == "supersede"
    assert classify_event("okay", existing) == "noise"
    assert classify_event("Use verbose packets here", existing, scoped=True) == "scoped_change"


def test_openai_compatible_proposer_validates_provider_json(tmp_path):
    client = _client(tmp_path / ".memory")
    event = client.submit_event(EventInput(kind="user_msg", content="User prefers compact packets", source_pointer="test"))
    expected = FakePatchProposer().propose(event, client.source.current_build_id(), [])
    captured = {}

    def transport(request: ProviderRequest):
        captured.update(request.payload)
        captured["url"] = request.url
        return {"choices": [{"message": {"content": expected.model_dump_json()}}]}

    proposer = OpenAICompatibleProposer(
        model="local-test",
        base_url="http://localhost:11434/v1",
        response_format="json_object",
        transport=transport,
    )
    patch = proposer.propose(event, client.source.current_build_id(), [])

    assert patch.patch_id == expected.patch_id
    assert captured["model"] == "local-test"
    assert captured["url"] == "http://localhost:11434/v1/chat/completions"
    assert captured["response_format"] == {"type": "json_object"}


def test_provider_fake_transports_and_validation_failures(tmp_path):
    client = _client(tmp_path / ".memory")
    event = client.submit_event(EventInput(kind="user_msg", content="User prefers compact packets", source_pointer="test"))
    expected = FakePatchProposer().propose(event, client.source.current_build_id(), [])
    seen: list[ProviderRequest] = []

    def valid_transport(request: ProviderRequest):
        seen.append(request)
        return {"choices": [{"message": {"content": expected.model_dump_json()}}]}

    openai = OpenAIStructuredOutputProposer(api_key="sk-test", transport=valid_transport)
    assert openai.propose(event, client.source.current_build_id(), []).patch_id == expected.patch_id
    assert seen[-1].payload["response_format"]["type"] == "json_schema"

    openrouter = OpenRouterProposer(
        api_key="sk-or-test",
        site_url="https://example.test",
        app_title="MBR Tests",
        transport=valid_transport,
    )
    assert openrouter.propose(event, client.source.current_build_id(), []).patch_id == expected.patch_id
    assert seen[-1].headers["HTTP-Referer"] == "https://example.test"
    assert seen[-1].headers["X-Title"] == "MBR Tests"
    assert seen[-1].headers["Authorization"] == "Bearer sk-or-test"

    generic = OpenAICompatibleProposer(
        model="generic-test",
        base_url="https://llm.example/v1",
        api_key="secret-value",
        transport=valid_transport,
    )
    assert generic.propose(event, client.source.current_build_id(), []).patch_id == expected.patch_id
    assert seen[-1].url == "https://llm.example/v1/chat/completions"

    local = LocalOpenAICompatibleProposer(transport=valid_transport)
    assert local.propose(event, client.source.current_build_id(), []).patch_id == expected.patch_id
    assert seen[-1].url == "http://localhost:11434/v1/chat/completions"

    invalid_json = OpenAICompatibleProposer(transport=lambda request: {"choices": [{"message": {"content": "{not-json"}}]})
    with pytest.raises(ValidationFailure):
        invalid_json.propose(event, client.source.current_build_id(), [])

    invalid_patch = expected.model_copy(update={"evidence_ids": []})
    invalid_model = OpenAICompatibleProposer(transport=lambda request: {"choices": [{"message": {"content": invalid_patch.model_dump_json()}}]})
    with pytest.raises(ValidationFailure):
        invalid_model.propose(event, client.source.current_build_id(), [])

    missing_trigger = expected.model_copy(update={"evidence_ids": ["event_other"]})
    missing_evidence = OpenAICompatibleProposer(transport=lambda request: {"choices": [{"message": {"content": missing_trigger.model_dump_json()}}]})
    with pytest.raises(ValidationFailure):
        missing_evidence.propose(event, client.source.current_build_id(), [])


def test_provider_validation_retry_repair_loop_persists_failures(tmp_path):
    client = _client(tmp_path / ".memory")
    event = client.submit_event(EventInput(kind="user_msg", content="User prefers compact packets", source_pointer="test"))
    valid = FakePatchProposer().propose(event, client.source.current_build_id(), [])
    calls: list[ProviderRequest] = []

    def repair_transport(request: ProviderRequest):
        calls.append(request)
        if len(calls) == 1:
            bad = valid.model_copy(update={"parent_build_id": "build_wrong"})
            return {"choices": [{"message": {"content": bad.model_dump_json()}}]}
        assert request.payload["messages"][1]["content"].find("previous_validation_errors") != -1
        return {"choices": [{"message": {"content": valid.model_dump_json()}}]}

    patch = propose_with_validation(
        proposer=OpenAICompatibleProposer(transport=repair_transport),
        event=event,
        current_build_id=client.source.current_build_id(),
        existing_claims=[],
        validate_patch=client.source.validate_patch,
        root=client.root,
        max_retries=1,
    )
    assert patch.patch_id == valid.patch_id
    assert len(calls) == 2

    def always_bad(_request: ProviderRequest):
        bad = valid.model_copy(update={"parent_build_id": "build_wrong"})
        return {"choices": [{"message": {"content": bad.model_dump_json()}}]}

    with pytest.raises(ValidationFailure):
        propose_with_validation(
            proposer=OpenAICompatibleProposer(transport=always_bad),
            event=event,
            current_build_id=client.source.current_build_id(),
            existing_claims=[],
            validate_patch=client.source.validate_patch,
            root=client.root,
            max_retries=1,
        )
    assert (client.root / "daemon" / "failed-proposals.jsonl").exists()


def test_daemon_config_builds_local_proposer(monkeypatch):
    monkeypatch.setenv("MBR_DAEMON_BACKEND", "local")
    monkeypatch.setenv("MBR_DAEMON_MODEL", "qwen2.5-coder:7b")
    monkeypatch.setenv("MBR_DAEMON_BASE_URL", "http://localhost:11434/v1/")
    config = DaemonConfig.from_env()

    assert config.backend == "local"
    assert config.base_url == "http://localhost:11434/v1"
    assert isinstance(build_proposer(config), LocalOpenAICompatibleProposer)


def test_openrouter_config_and_cli_redacts_api_key(monkeypatch, tmp_path):
    monkeypatch.setenv("MBR_DAEMON_BACKEND", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-secret")
    monkeypatch.setenv("MBR_DAEMON_SITE_URL", "https://example.test")
    monkeypatch.setenv("MBR_DAEMON_APP_TITLE", "MBR Tests")
    config = DaemonConfig.from_env()
    assert config.backend == "openrouter"
    assert config.base_url == "https://openrouter.ai/api/v1"
    assert config.api_key == "sk-or-secret"
    assert config.redacted()["api_key"] == "***"

    result = CliRunner().invoke(app, ["daemon", "config-check"])
    assert result.exit_code == 0
    assert "sk-or-secret" not in result.output


def test_runtime_session_id_sculptor_api_and_verification_queue(tmp_path):
    client = _client(tmp_path / ".memory")
    event = client.submit_event(EventInput(kind="user_msg", content="User prefers light mode", source_pointer="test:turn1"))
    client.apply_patch(_create_user_patch(client, event.id, event.observed_at))
    session = client.open_session("user theme preference")
    claim_id = next(iter(session.active))
    assert session.active[claim_id].scope_frame_id == session.id

    folded = client.fold(session.id, claim_id)
    assert folded.active[claim_id].sculptor_state == "folded"
    hidden = client.hide(session.id, claim_id, reason="too noisy")
    assert claim_id in hidden.cold
    restored = client.restore(session.id, claim_id)
    assert claim_id in restored.active
    pinned = client.pin(session.id, claim_id)
    assert session.id in pinned.active[claim_id].pinned_by
    requested = client.verify(session.id, claim_id, status="requested", note="check source")
    assert requested.verification_queue[claim_id].status == "requested"
    passed = client.verify(session.id, claim_id, status="passed", note="checked")
    assert passed.verification_queue[claim_id].status == "passed"
    released = client.release(session.id, claim_id)
    assert released.verification_queue[claim_id].status == "released"


def test_secret_scanning_redacts_before_evidence_append(tmp_path):
    client = _client(tmp_path / ".memory")
    event = client.submit_event(
        EventInput(
            kind="user_msg",
            content="token sk-1234567890abcdefghijklmnopqrstuvwxyz should not persist",
            source_pointer="test:secret",
        )
    )
    assert "sk-1234567890abcdefghijklmnopqrstuvwxyz" not in event.content
    assert event.metadata["redacted"] is True
    redactions = client.evidence.load_redactions()
    assert len(redactions) == 1
    assert next(iter(redactions.values())).event_id == event.id


def test_http_adapter_with_testclient_when_installed(tmp_path, monkeypatch):
    try:
        from fastapi.testclient import TestClient
    except ModuleNotFoundError:
        pytest.skip("fastapi/http extra is not installed")

    from mbr.adapters.http import create_app

    monkeypatch.setenv("MBR_HTTP_TOKEN", "test-token")
    http = TestClient(create_app(tmp_path / ".memory"))
    auth = {"Authorization": "Bearer test-token"}
    assert http.get("/health").json() == {"status": "ok"}
    assert http.post("/init", headers=auth).status_code == 200
    event_response = http.post(
        "/events",
        headers=auth,
        json={"kind": "user_msg", "content": "User prefers compact packets", "source_pointer": "http:test"},
    )
    assert event_response.status_code == 200
    assert event_response.json()["kind"] == "user_msg"


@pytest.mark.integration
def test_optional_live_openai_provider_smoke(tmp_path):
    if os.getenv("MBR_RUN_LIVE_PROVIDER_TESTS") != "1" or not (os.getenv("OPENAI_API_KEY") or os.getenv("MBR_DAEMON_API_KEY")):
        pytest.skip("live OpenAI provider test requires MBR_RUN_LIVE_PROVIDER_TESTS=1 and credentials")
    client = _client(tmp_path / ".memory")
    event = client.submit_event(EventInput(kind="user_msg", content="User prefers compact packets", source_pointer="live:openai"))
    config = DaemonConfig.from_env(backend="openai")
    patch = build_proposer(config).propose(event, client.source.current_build_id(), [])
    assert event.id in patch.evidence_ids


@pytest.mark.integration
def test_optional_live_openrouter_provider_smoke(tmp_path):
    if os.getenv("MBR_RUN_LIVE_PROVIDER_TESTS") != "1" or not os.getenv("OPENROUTER_API_KEY"):
        pytest.skip("live OpenRouter provider test requires MBR_RUN_LIVE_PROVIDER_TESTS=1 and OPENROUTER_API_KEY")
    client = _client(tmp_path / ".memory")
    event = client.submit_event(EventInput(kind="user_msg", content="User prefers compact packets", source_pointer="live:openrouter"))
    config = DaemonConfig.from_env(backend="openrouter")
    patch = build_proposer(config).propose(event, client.source.current_build_id(), [])
    assert event.id in patch.evidence_ids


def test_harness_and_mcp_adapters(tmp_path):
    generic = translate_event({"kind": "user", "content": "hello", "source": "generic:1"})
    assert generic.kind == "user_msg"
    claude_events = translate_claude_message(
        {
            "uuid": "abc",
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "text", "text": "done"},
                    {"type": "tool_use", "name": "Read", "input": {"file_path": "a.py"}},
                ]
            },
        },
        session_id="s1",
    )
    assert [event.kind for event in claude_events] == ["agent_msg", "tool_call"]
    registry = create_mcp_server(tmp_path / ".memory")
    assert "mbr_submit_event" in registry.tools()
    assert registry.call_tool("mbr_init", {})["root"].endswith(".memory")
