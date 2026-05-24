"""Tests for the source transaction journal."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from mbr.adapters.cli.app import app
from mbr.core.ids import new_id
from mbr.core.time import now_iso
from mbr.source.journal import JournalStore, SourceTransaction
from mbr.source.models import ARTIFACT_KIND_DIRS, Artifact, ArtifactDraft, ArtifactPatch, Claim, CreateArtifactOp
from mbr.source.repository import SourceRepository


def _make_tx(tx_id: str = "tx_test_0001") -> SourceTransaction:
    return SourceTransaction(
        tx_id=tx_id,
        patch_id="patch_abc",
        branch_id="main",
        parent_build_id="build_001",
        next_build_id="build_002",
        parent_commit_id=None,
        commit_id="commit_xyz",
        branch_base_path="source/branches/main/artifacts",
        branch_ref_path="source/branches/main/ref.json",
        branch_base_backup_path="source/branches/main/artifacts.backup-tx_test_0001",
        tmp_branch_paths=[],
        stage="validated",
        created_at="2026-05-24T00:00:00Z",
        last_updated_at="2026-05-24T00:00:00Z",
    )


def test_journal_round_trips_active_transaction(tmp_path: Path) -> None:
    store = JournalStore(tmp_path)
    tx = _make_tx()
    store.write(tx)
    loaded = list(store.iter_active())
    assert len(loaded) == 1
    assert loaded[0] == tx


def test_journal_advance_overwrites_atomically(tmp_path: Path) -> None:
    store = JournalStore(tmp_path)
    tx = _make_tx()
    store.write(tx)
    advanced = tx.advance("compiled", "2026-05-24T00:00:01Z")
    store.write(advanced)
    loaded = list(store.iter_active())
    assert len(loaded) == 1
    assert loaded[0].stage == "compiled"


def test_journal_complete_moves_entry_out_of_active(tmp_path: Path) -> None:
    store = JournalStore(tmp_path)
    tx = _make_tx()
    store.write(tx)
    store.complete(tx.tx_id)
    assert list(store.iter_active()) == []
    completed_dir = tmp_path / "journal" / ".completed"
    assert any(completed_dir.iterdir())


def test_journal_ignores_completed_subdir(tmp_path: Path) -> None:
    store = JournalStore(tmp_path)
    store.write(_make_tx("tx_a"))
    store.complete("tx_a")
    store.write(_make_tx("tx_b"))
    active = list(store.iter_active())
    assert [tx.tx_id for tx in active] == ["tx_b"]


def test_invalid_stage_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        _make_tx().advance("not_a_stage", "2026-05-24T00:00:00Z")  # type: ignore[arg-type]


def test_journal_discard_removes_entry(tmp_path: Path) -> None:
    store = JournalStore(tmp_path)
    store.write(_make_tx())
    assert len(list(store.iter_active())) == 1
    store.discard("tx_test_0001")
    assert list(store.iter_active()) == []


def test_journal_discard_missing_is_noop(tmp_path: Path) -> None:
    store = JournalStore(tmp_path)
    # No write first; discard should not raise.
    store.discard("tx_does_not_exist")
    assert list(store.iter_active()) == []


def test_advance_rejects_backward_transition() -> None:
    tx = _make_tx().advance("compiled", "2026-05-24T00:00:01Z")
    with pytest.raises(ValueError, match="forward-only"):
        tx.advance("validated", "2026-05-24T00:00:02Z")


def test_advance_rejects_same_stage() -> None:
    tx = _make_tx()  # stage="validated"
    with pytest.raises(ValueError, match="forward-only"):
        tx.advance("validated", "2026-05-24T00:00:02Z")


def _seed_repo(tmp_path: Path) -> SourceRepository:
    repo = SourceRepository(tmp_path / "memory")
    repo.init()
    return repo


def _make_artifact(artifact_id: str = "entity-x", build: str = "build_002") -> Artifact:
    return Artifact(
        artifact_id=artifact_id,
        kind="entity",
        title="X",
        entity_refs=[],
        last_modified=now_iso(),
        build_id=build,
    )


def test_replace_branch_artifacts_creates_backup_when_branch_exists(tmp_path: Path) -> None:
    repo = _seed_repo(tmp_path)
    tx_id = "tx_replace_0001"
    repo._replace_branch_artifacts("main", [_make_artifact()], tx_id=tx_id)
    backup = repo._branch_artifacts_dir("main").with_name(
        repo._branch_artifacts_dir("main").name + f".backup-{tx_id}"
    )
    assert backup.exists()
    # New branch dir contains the new artifact JSON.
    new_path = repo._branch_artifacts_dir("main") / ARTIFACT_KIND_DIRS["entity"] / "entity-x.json"
    assert new_path.exists()


def test_replace_branch_artifacts_no_backup_when_branch_missing(tmp_path: Path) -> None:
    repo = _seed_repo(tmp_path)
    branch_dir = repo._branch_artifacts_dir("main")
    shutil.rmtree(branch_dir)
    tx_id = "tx_replace_0002"
    repo._replace_branch_artifacts("main", [_make_artifact()], tx_id=tx_id)
    backup = branch_dir.with_name(branch_dir.name + f".backup-{tx_id}")
    assert not backup.exists()


# TODO: extract to a conftest helper once a third caller exists.
def _create_user_patch_inline(client: Any, event_id: str, observed_at: str) -> Any:
    """Inline equivalent of test_mbr_v2._create_user_patch for cross-file use."""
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
                            text="User prefers light mode.",
                            predicate="theme_pref",
                            object="light mode",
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


def test_apply_patch_clears_journal_on_success(tmp_path: Path) -> None:
    from mbr.api.client import MemoryClient
    from mbr.evidence.models import EventInput
    from mbr.source.journal import JournalStore

    client = MemoryClient(tmp_path / "memory")
    client.init()
    event = client.submit_event(
        EventInput(kind="user_msg", content="hello", source_pointer="test:t1")
    )
    client.apply_patch(_create_user_patch_inline(client, event.id, event.observed_at))
    store = JournalStore(client.source.source_dir)
    assert list(store.iter_active()) == []
    # Completed entry should exist under .completed/ for audit.
    completed = list((store.completed_root).glob("*.json"))
    assert len(completed) == 1


def test_apply_patch_removes_backup_on_success(tmp_path: Path) -> None:
    from mbr.api.client import MemoryClient
    from mbr.evidence.models import EventInput

    client = MemoryClient(tmp_path / "memory")
    client.init()
    event = client.submit_event(
        EventInput(kind="user_msg", content="hello", source_pointer="test:t1")
    )
    client.apply_patch(_create_user_patch_inline(client, event.id, event.observed_at))
    branch_dir = client.source._branch_artifacts_dir("main")
    backups = list(branch_dir.parent.glob(f"{branch_dir.name}.backup-*"))
    assert backups == []


# ---------------------------------------------------------------------------
# Recovery tests (Task 4)
# ---------------------------------------------------------------------------


def _simulate_partial_commit(client: Any, stage: str) -> SourceTransaction:
    """Run apply_patch but raise once the journal records `stage`, leaving partial state."""
    from mbr.evidence.models import EventInput

    event = client.submit_event(
        EventInput(kind="user_msg", content="hello", source_pointer="test:t1")
    )
    patch = _create_user_patch_inline(client, event.id, event.observed_at)

    import mbr.source.repository as repo_mod
    original = repo_mod.JournalStore

    class CrashingStore(JournalStore):
        def write(self, tx):  # type: ignore[override]
            path = super().write(tx)
            if tx.stage == stage:
                raise RuntimeError(f"simulated crash after {stage}")
            return path

    repo_mod.JournalStore = CrashingStore  # type: ignore[assignment]
    try:
        with pytest.raises(RuntimeError):
            client.apply_patch(patch)
    finally:
        repo_mod.JournalStore = original  # type: ignore[assignment]

    store = JournalStore(client.source.source_dir)
    [entry] = list(store.iter_active())
    assert entry.stage == stage
    return entry


def test_recovery_rolls_back_at_validated_stage(tmp_path: Path) -> None:
    from mbr.api.client import MemoryClient

    client = MemoryClient(tmp_path / "memory")
    client.init()
    _simulate_partial_commit(client, "validated")
    parent_build = client.source.current_build_id("main")
    report = client.source.recover_transactions()
    assert report["rollbackable"] == 1
    assert report["replayable"] == 0
    assert client.source.current_build_id("main") == parent_build
    assert list(JournalStore(client.source.source_dir).iter_active()) == []


def test_recovery_rolls_back_after_source_written(tmp_path: Path) -> None:
    from mbr.api.client import MemoryClient

    client = MemoryClient(tmp_path / "memory")
    client.init()
    _simulate_partial_commit(client, "source_written")
    parent_build = client.source.current_build_id("main")
    # Branch artifacts are the *new* (uncommitted) set right now; recovery restores parent.
    report = client.source.recover_transactions()
    assert report["rollbackable"] == 1
    # Branch ref still points at the parent build (we never wrote the new ref).
    assert client.source.current_build_id("main") == parent_build
    # The create-artifact op was rolled back, so the branch should hold no artifacts.
    assert client.source.list_artifacts("main") == []


def test_recovery_replays_after_ref_written(tmp_path: Path) -> None:
    from mbr.api.client import MemoryClient

    client = MemoryClient(tmp_path / "memory")
    client.init()
    entry = _simulate_partial_commit(client, "ref_written")
    report = client.source.recover_transactions()
    assert report["replayable"] == 1
    assert client.source.current_build_id("main") == entry.next_build_id
    # Commit log contains entry.commit_id exactly once.
    log_text = client.source.commit_log_path.read_text(encoding="utf-8")
    assert log_text.count(entry.commit_id) == 1
    # Accepted patch was written.
    accepted_dir = client.source.patches_dir / "accepted"
    assert any(accepted_dir.glob("*.json"))
    # Journal cleared.
    assert list(JournalStore(client.source.source_dir).iter_active()) == []


def test_recovery_is_idempotent(tmp_path: Path) -> None:
    from mbr.api.client import MemoryClient

    client = MemoryClient(tmp_path / "memory")
    client.init()
    entry = _simulate_partial_commit(client, "compiled")
    client.source.recover_transactions()
    second = client.source.recover_transactions()
    assert second["rollbackable"] == 0
    assert second["replayable"] == 0
    # The replayed commit landed in the log exactly once across both recovery runs.
    log_text = client.source.commit_log_path.read_text(encoding="utf-8")
    assert log_text.count(entry.commit_id) == 1


def test_recovery_dry_run_does_not_mutate(tmp_path: Path) -> None:
    from mbr.api.client import MemoryClient

    client = MemoryClient(tmp_path / "memory")
    client.init()
    _simulate_partial_commit(client, "compiled")
    before_active = len(list(JournalStore(client.source.source_dir).iter_active()))
    report = client.source.recover_transactions(dry_run=True)
    after_active = len(list(JournalStore(client.source.source_dir).iter_active()))
    assert before_active == after_active == 1
    assert report["replayable"] == 1


def test_recovery_flags_corrupt_entry_as_requires_human(tmp_path: Path) -> None:
    from mbr.api.client import MemoryClient

    client = MemoryClient(tmp_path / "memory")
    client.init()
    journal_root = client.source.source_dir / "journal"
    journal_root.mkdir(parents=True, exist_ok=True)
    (journal_root / "tx_bad.json").write_text("{ not json", encoding="utf-8")
    report = client.source.recover_transactions()
    assert report["requires_human"] == 1
    # File untouched on disk.
    assert (journal_root / "tx_bad.json").exists()


# ---------------------------------------------------------------------------
# CLI tests (Task 5)
# ---------------------------------------------------------------------------


def test_cli_source_recover_dry_run(tmp_path: Path) -> None:
    from mbr.api.client import MemoryClient

    runner = CliRunner()
    root = tmp_path / "memory"
    client = MemoryClient(root)
    client.init()
    _simulate_partial_commit(client, "compiled")
    result = runner.invoke(app, ["source", "recover", "--dry-run", "--root", str(root)])
    assert result.exit_code == 0, result.output
    assert "replayable" in result.output
    # Still in-flight after dry-run.
    assert len(list(JournalStore(client.source.source_dir).iter_active())) == 1


def test_cli_source_recover_applies(tmp_path: Path) -> None:
    from mbr.api.client import MemoryClient

    runner = CliRunner()
    root = tmp_path / "memory"
    client = MemoryClient(root)
    client.init()
    _simulate_partial_commit(client, "ref_written")
    result = runner.invoke(app, ["source", "recover", "--root", str(root)])
    assert result.exit_code == 0, result.output
    assert len(list(JournalStore(client.source.source_dir).iter_active())) == 0
