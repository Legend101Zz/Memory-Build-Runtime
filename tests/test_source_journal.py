"""Tests for the source transaction journal."""

from __future__ import annotations

from pathlib import Path

import pytest

from mbr.source.journal import JournalStore, SourceTransaction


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
