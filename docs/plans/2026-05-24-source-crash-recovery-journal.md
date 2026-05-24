# Source Commit Crash-Recovery Journal Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `SourceRepository.apply_patch` survive a mid-flight crash by writing a per-transaction journal before every destructive step and providing `mbr source recover` to converge in-flight transactions.

**Architecture:** A `SourceTransaction` JSON record lives under `<root>/source/journal/<tx_id>.json`. It is written atomically before validation finishes and re-written atomically after each subsequent stage. On success the record is moved to `source/journal/.completed/` (kept for a short audit trail, never read by recovery). On crash, `recover_transactions` scans the active journal directory, classifies each entry by its last-reached stage, and either rolls back (early stages) or replays the remaining stages (late stages). Branch artifact replacement gains a `branch_base.backup-<tx_id>` swap step so recovery can restore parent-build state.

**Tech Stack:** Python 3.11+, Pydantic, pytest, Typer. No new third-party deps.

**Slice scope:** P0-A from `docs/next-session-production-prompt.md`. Reference: `docs/v2-production-readiness-audit.md` §3.

**Invariants preserved (must not break):**
- Evidence is append-only (this slice touches `source/`, never `evidence/`).
- All durable source mutation still flows through `ArtifactPatch` validation.
- Runtime sessions still never touch source artifacts.
- Project stays harness-agnostic; no Codex/Claude-specific code paths.
- Compiler output is still deterministic.

---

## File Structure

**Created:**
- `src/mbr/source/journal.py` — `SourceTransaction` model, `TransactionStage` literal, `JournalStore` class wrapping the `source/journal/` directory with atomic write/clear/iter helpers.
- `tests/test_source_journal.py` — unit tests for the journal module and integration tests for `apply_patch` + `recover_transactions` under simulated crashes.

**Modified:**
- `src/mbr/source/repository.py` — `apply_patch` writes journal stage transitions; `_replace_branch_artifacts` becomes rollback-safe; `recover_transactions` method added.
- `src/mbr/adapters/cli/app.py` — new `source` Typer group with `recover` command.
- `src/mbr/api/client.py` — `recover_source_transactions` thin pass-through (verify signature when reading the file).
- `docs/v2-implementation-status.md` — move crash-recovery from "Remaining Gaps" to "Done".
- `docs/v2-production-readiness-audit.md` — update §3 ("Source Commits Need Crash-Recovery Hardening"): journal + recovery shipped; remaining gaps reduce to fsync discipline, concurrent-writer stress tests, branch merge/rebase, full CLI rollback workflow.
- `docs/decisions.md` — add `D013: Source Commit Crash-Recovery Journal`.

**Untouched (must stay untouched):**
- `src/mbr/evidence/**` — evidence append-only path.
- `src/mbr/runtime/**`, `src/mbr/ir/**` — derived layers.
- All `mbr.compiler` modules — recovery must call `Compiler.compile` but not modify it.

---

## Design Reference

### Stage sequence

The seven stages map 1:1 onto the destructive steps inside `apply_patch`:

| Stage                     | Reached after…                                                                   |
| ------------------------- | -------------------------------------------------------------------------------- |
| `validated`               | `_validate_and_apply_to_memory` returns successfully                             |
| `source_written`          | `_replace_branch_artifacts` finishes (new artifacts live, backup retained)       |
| `compiled`                | `Compiler.compile(branch_id, new_build)` finishes                                |
| `ref_written`             | `_write_branch_ref` finishes                                                     |
| `commit_logged`           | `append_jsonl(self.commit_log_path, commit)` finishes                            |
| `accepted_patch_written`  | `write_patch(patch.patch_id, "accepted", patch)` finishes                        |
| `committed`               | Journal entry moved into `source/journal/.completed/`                            |

Each transition writes the entry atomically via `atomic_write_json` (which already does `fsync + os.replace`).

### Recovery classification

| Last stage on disk        | Classification     | Recovery action                                                                                            |
| ------------------------- | ------------------ | ---------------------------------------------------------------------------------------------------------- |
| `validated`               | rollbackable       | Delete any orphan `*.tmp-write_*` branch dirs; delete journal entry. No on-disk state changed yet.         |
| `source_written`          | rollbackable       | Restore `branch_base` from `branch_base.backup-<tx_id>` (atomic rename); delete journal entry.             |
| `compiled`                | replayable         | Write branch ref → append commit → write accepted patch → mark committed.                                  |
| `ref_written`             | replayable         | Append commit → write accepted patch → mark committed.                                                     |
| `commit_logged`           | replayable         | Write accepted patch (idempotent overwrite) → mark committed.                                              |
| `accepted_patch_written`  | replayable         | Move journal to `.completed/` (terminal).                                                                  |
| Missing/corrupt JSON      | requires_human     | Report path + parse error; do not modify.                                                                  |
| Stage value unknown       | requires_human     | Report path + stage value; do not modify.                                                                  |

Replay is safe because: commit IDs are recorded in the journal (not regenerated), accepted patch path is content-addressed by `patch_id`, and `append_jsonl` is the only commit log write. To make `append_jsonl(commit_log)` idempotent on replay, recovery first scans the log for the recorded `commit_id` and skips the append if present.

### Backup-rename for `_replace_branch_artifacts`

Current sequence (unsafe across crash):
```
write tmp dir → rmtree(branch_base) → os.replace(tmp, branch_base)
```

New sequence:
```
write tmp dir
if branch_base exists: os.rename(branch_base, branch_base.with_name(branch_base.name + f".backup-{tx_id}"))
os.replace(tmp, branch_base)
# backup is removed only after the journal records `committed` (or recovery decides to keep it)
```

The backup path is recorded in the journal so rollback knows what to restore. On commit-success path, the journal-cleanup step removes the backup before moving the entry to `.completed/`.

---

## Task 1: Add `SourceTransaction` model and `JournalStore`

**Files:**
- Create: `src/mbr/source/journal.py`
- Test: `tests/test_source_journal.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_source_journal.py`:

```python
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
    assert loaded[0].tx_id == tx.tx_id
    assert loaded[0].stage == "validated"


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_source_journal.py -v`
Expected: ModuleNotFoundError on `mbr.source.journal`.

- [ ] **Step 3: Implement the module**

Create `src/mbr/source/journal.py`:

```python
"""Source transaction journal for crash recovery."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

from mbr.core.ids import slugify
from mbr.core.jsonio import atomic_write_json, read_json

TransactionStage = Literal[
    "validated",
    "source_written",
    "compiled",
    "ref_written",
    "commit_logged",
    "accepted_patch_written",
]

STAGE_ORDER: tuple[TransactionStage, ...] = get_args(TransactionStage)


class SourceTransaction(BaseModel):
    """A single in-flight source commit transaction."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    tx_id: str
    patch_id: str
    branch_id: str
    parent_build_id: str
    next_build_id: str
    parent_commit_id: str | None
    commit_id: str
    branch_base_path: str
    branch_ref_path: str
    branch_base_backup_path: str
    tmp_branch_paths: list[str] = Field(default_factory=list)
    stage: TransactionStage
    created_at: str
    last_updated_at: str

    def advance(self, stage: TransactionStage, now_iso: str) -> "SourceTransaction":
        if stage not in STAGE_ORDER:
            raise ValueError(f"Unknown transaction stage: {stage}")
        return self.model_copy(update={"stage": stage, "last_updated_at": now_iso})


class JournalStore:
    """File-system layout for `<root>/source/journal/`."""

    def __init__(self, source_root: Path) -> None:
        self.root = Path(source_root) / "journal"
        self.completed_root = self.root / ".completed"

    def _path_for(self, tx_id: str) -> Path:
        return self.root / f"{slugify(tx_id)}.json"

    def write(self, tx: SourceTransaction) -> Path:
        path = self._path_for(tx.tx_id)
        atomic_write_json(path, tx)
        return path

    def iter_active(self) -> Iterator[SourceTransaction]:
        if not self.root.exists():
            return
        for path in sorted(self.root.glob("*.json")):
            # Skip the .completed subdir (glob does not descend, but be explicit).
            yield SourceTransaction.model_validate(read_json(path))

    def complete(self, tx_id: str) -> None:
        path = self._path_for(tx_id)
        if not path.exists():
            return
        self.completed_root.mkdir(parents=True, exist_ok=True)
        path.replace(self.completed_root / path.name)

    def discard(self, tx_id: str) -> None:
        path = self._path_for(tx_id)
        if path.exists():
            path.unlink()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_source_journal.py -v`
Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add src/mbr/source/journal.py tests/test_source_journal.py
git commit -m "source: SourceTransaction journal module"
```

---

## Task 2: Rollback-safe branch artifact replacement

**Files:**
- Modify: `src/mbr/source/repository.py` (`_replace_branch_artifacts` method, currently around lines 366–378)
- Test: `tests/test_source_journal.py` (append new test)

The current implementation does `shutil.rmtree(branch_base); os.replace(tmp, branch_base)`. If a crash happens between rmtree and replace, the branch is gone. We replace this with a backup-rename so the recovery code (Task 5) has something to restore.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_source_journal.py`:

```python
import shutil

from mbr.core.ids import new_id, build_id
from mbr.core.time import now_iso
from mbr.source.models import ARTIFACT_KIND_DIRS, Artifact, ArtifactDraft
from mbr.source.repository import SourceRepository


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
```

- [ ] **Step 2: Run tests to verify failure**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_source_journal.py::test_replace_branch_artifacts_creates_backup_when_branch_exists -v`
Expected: TypeError — `_replace_branch_artifacts` does not accept `tx_id`.

- [ ] **Step 3: Update `_replace_branch_artifacts`**

In `src/mbr/source/repository.py`, replace the method body:

```python
    def _replace_branch_artifacts(self, branch_id: str, artifacts: Any, *, tx_id: str | None = None) -> Path | None:
        """Atomically swap branch artifacts; return backup path (or None if no backup needed)."""

        branch_base = self._branch_artifacts_dir(branch_id)
        suffix = tx_id or new_id("write")
        tmp = branch_base.with_name(f"{branch_base.name}.tmp-{suffix}")
        backup = branch_base.with_name(f"{branch_base.name}.backup-{suffix}")
        if tmp.exists():
            shutil.rmtree(tmp)
        for dirname in ARTIFACT_KIND_DIRS.values():
            (tmp / dirname).mkdir(parents=True, exist_ok=True)
        for artifact in sorted(artifacts, key=lambda item: (item.kind, item.artifact_id)):
            path = tmp / ARTIFACT_KIND_DIRS[artifact.kind] / f"{slugify(artifact.artifact_id)}.json"
            write_json(path, artifact)
        if branch_base.exists():
            if backup.exists():
                shutil.rmtree(backup)
            os.rename(branch_base, backup)
            os.replace(tmp, branch_base)
            return backup
        os.replace(tmp, branch_base)
        return None
```

- [ ] **Step 4: Update the two existing callers**

In `apply_patch` (around line 142), change:
```python
self._replace_branch_artifacts(patch.branch_id, artifacts.values())
```
to use the soon-to-be-created `tx_id` (Task 4 wires this through; for now temporarily call with no kwarg so existing tests keep passing):

Leave the call site alone in this task — `_replace_branch_artifacts` keeps backwards compatibility because `tx_id` is keyword-only with a default. The `checkout_build` caller (around line 183) similarly does not pass `tx_id`. The backup created during a normal (non-journaled) call is removed by Task 4's success path; for Task 2 alone, the backup persists. That is fine — Task 2 ships only with the helper tests and a new tests:

Add a regression test ensuring the existing `apply_patch` path still produces a usable branch (a backup directory may exist temporarily — verify behavior, not absence):

```python
def test_apply_patch_still_succeeds_with_backup_rename(tmp_path: Path) -> None:
    # Exercises the existing apply_patch end-to-end. The new backup behavior
    # should not break a normal commit even before Task 4 cleans the backup up.
    from tests.test_mbr_v2 import _create_user_patch  # reuse existing fixture helper
    from mbr.api.client import MemoryClient
    from mbr.evidence.models import EventInput

    client = MemoryClient(tmp_path / "memory")
    client.init()
    event = client.submit_event(
        EventInput(kind="user_msg", content="hello", source_pointer="test:t1")
    )
    commit = client.apply_patch(_create_user_patch(client, event.id, event.observed_at))
    assert commit.build_id == build_id(2)
```

- [ ] **Step 5: Run the full source test suite**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_source_journal.py tests/test_mbr_v2.py -v`
Expected: all pre-existing tests still pass; new tests pass. Some `.backup-*` dirs may appear under `tmp_path` — that is expected until Task 4 cleans them up.

- [ ] **Step 6: Commit**

```bash
git add src/mbr/source/repository.py tests/test_source_journal.py
git commit -m "source: rollback-safe backup-rename in branch artifact swap"
```

---

## Task 3: Integrate journal into `apply_patch`

**Files:**
- Modify: `src/mbr/source/repository.py` (`apply_patch`)
- Test: `tests/test_source_journal.py` (append)

- [ ] **Step 1: Write the failing test**

Append to `tests/test_source_journal.py`:

```python
def test_apply_patch_clears_journal_on_success(tmp_path: Path) -> None:
    from tests.test_mbr_v2 import _create_user_patch
    from mbr.api.client import MemoryClient
    from mbr.evidence.models import EventInput
    from mbr.source.journal import JournalStore

    client = MemoryClient(tmp_path / "memory")
    client.init()
    event = client.submit_event(
        EventInput(kind="user_msg", content="hello", source_pointer="test:t1")
    )
    client.apply_patch(_create_user_patch(client, event.id, event.observed_at))
    store = JournalStore(client.source.source_dir)
    assert list(store.iter_active()) == []
    # Completed entry should exist under .completed/ for audit.
    completed = list((store.completed_root).glob("*.json"))
    assert len(completed) == 1


def test_apply_patch_removes_backup_on_success(tmp_path: Path) -> None:
    from tests.test_mbr_v2 import _create_user_patch
    from mbr.api.client import MemoryClient
    from mbr.evidence.models import EventInput

    client = MemoryClient(tmp_path / "memory")
    client.init()
    event = client.submit_event(
        EventInput(kind="user_msg", content="hello", source_pointer="test:t1")
    )
    client.apply_patch(_create_user_patch(client, event.id, event.observed_at))
    branch_dir = client.source._branch_artifacts_dir("main")
    backups = list(branch_dir.parent.glob(f"{branch_dir.name}.backup-*"))
    assert backups == []
```

- [ ] **Step 2: Run test to verify failure**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_source_journal.py::test_apply_patch_clears_journal_on_success -v`
Expected: completed dir does not exist — no entry created.

- [ ] **Step 3: Wire journal into `apply_patch`**

Add imports at the top of `src/mbr/source/repository.py`:

```python
import shutil  # already present
from mbr.source.journal import JournalStore, SourceTransaction
```

Replace `apply_patch` (currently lines 129–168) with:

```python
    def apply_patch(self, patch: ArtifactPatch) -> Commit:
        with writer_lock(self.root):
            self.write_patch(patch.patch_id, "proposed", patch)
            results: list[ValidatorResult] = []
            try:
                artifacts, noise_events = self._validate_and_apply_to_memory(patch, results)
            except Exception:
                self.write_patch(patch.patch_id, "rejected", patch)
                raise

            new_build = self.next_build_id(patch.branch_id)
            for artifact in artifacts.values():
                artifact.build_id = new_build

            tx_id = new_id("tx")
            commit_id = new_id("commit")
            parent_commit_id = self.branch_ref(patch.branch_id).head_commit_id
            branch_base = self._branch_artifacts_dir(patch.branch_id)
            backup_path = branch_base.with_name(f"{branch_base.name}.backup-{tx_id}")
            ref_path = self._branch_ref_path(patch.branch_id)
            now = now_iso()
            store = JournalStore(self.source_dir)
            tx = SourceTransaction(
                tx_id=tx_id,
                patch_id=patch.patch_id,
                branch_id=patch.branch_id,
                parent_build_id=self.current_build_id(patch.branch_id),
                next_build_id=new_build,
                parent_commit_id=parent_commit_id,
                commit_id=commit_id,
                branch_base_path=str(branch_base),
                branch_ref_path=str(ref_path),
                branch_base_backup_path=str(backup_path),
                tmp_branch_paths=[],
                stage="validated",
                created_at=now,
                last_updated_at=now,
            )
            store.write(tx)

            self._replace_branch_artifacts(patch.branch_id, artifacts.values(), tx_id=tx_id)
            tx = tx.advance("source_written", now_iso())
            store.write(tx)

            Compiler(self.root, self.compiler_version).compile(branch_id=patch.branch_id, build=new_build)
            tx = tx.advance("compiled", now_iso())
            store.write(tx)

            commit = Commit(
                id=commit_id,
                patch_id=patch.patch_id,
                parent_commit_id=parent_commit_id,
                branch_id=patch.branch_id,
                build_id=new_build,
                committed_at=now_iso(),
                validator_results=results,
                diff_summary=self.diff_summary(patch),
                daemon_model=patch.proposed_by,
                compiler_version=self.compiler_version,
            )
            self._write_branch_ref(
                BranchRef(
                    branch_id=patch.branch_id,
                    head_commit_id=commit.id,
                    build_id=new_build,
                    updated_at=commit.committed_at,
                )
            )
            tx = tx.advance("ref_written", now_iso())
            store.write(tx)

            append_jsonl(self.commit_log_path, commit)
            tx = tx.advance("commit_logged", now_iso())
            store.write(tx)

            for event_id, reason in noise_events:
                append_jsonl(self.source_dir / "noise.jsonl", {"event_id": event_id, "reason": reason, "commit_id": commit.id})

            self.write_patch(patch.patch_id, "accepted", patch)
            tx = tx.advance("accepted_patch_written", now_iso())
            store.write(tx)

            # Success: remove backup directory and move journal entry to .completed/.
            if backup_path.exists():
                shutil.rmtree(backup_path)
            store.complete(tx_id)
            return commit
```

Note: `commit.id` is now generated up-front (`commit_id`) so recovery can match an already-appended log line against the journal entry. Existing tests that check the commit format only assert prefix `commit_*`, which `new_id("commit")` already produces.

- [ ] **Step 4: Run tests to verify they pass**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_source_journal.py tests/test_mbr_v2.py -v`
Expected: all pass. The journal directory contains only `.completed/` entries after a successful commit. No leftover `.backup-*` directories.

- [ ] **Step 5: Commit**

```bash
git add src/mbr/source/repository.py tests/test_source_journal.py
git commit -m "source: write SourceTransaction journal during apply_patch"
```

---

## Task 4: Implement `recover_transactions`

**Files:**
- Modify: `src/mbr/source/repository.py` (add method)
- Test: `tests/test_source_journal.py` (append)

The classification table in the Design Reference drives the implementation.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_source_journal.py`:

```python
import json
from mbr.source.journal import JournalStore, SourceTransaction


def _simulate_partial_commit(client, stage: str) -> SourceTransaction:
    """Run apply_patch up to `stage`, then crash before the next stage."""
    from tests.test_mbr_v2 import _create_user_patch
    from mbr.evidence.models import EventInput

    event = client.submit_event(
        EventInput(kind="user_msg", content="hello", source_pointer="test:t1")
    )
    patch = _create_user_patch(client, event.id, event.observed_at)
    # Drive apply_patch but truncate by raising once the desired stage record exists.
    store = JournalStore(client.source.source_dir)
    seen_stage = {"value": None}
    real_write = store.write

    def write_and_maybe_raise(tx: SourceTransaction):
        path = real_write(tx)
        seen_stage["value"] = tx.stage
        if tx.stage == stage:
            raise RuntimeError(f"simulated crash after {stage}")
        return path

    # Monkeypatch via direct attribute; recovery uses a fresh store.
    import mbr.source.repository as repo_mod
    original = repo_mod.JournalStore

    class CrashingStore(JournalStore):
        def write(self, tx):  # type: ignore[override]
            return write_and_maybe_raise(tx)

    repo_mod.JournalStore = CrashingStore  # type: ignore[assignment]
    try:
        with pytest.raises(RuntimeError):
            client.apply_patch(patch)
    finally:
        repo_mod.JournalStore = original  # type: ignore[assignment]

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
    # No artifacts from the failed patch remain in the branch tree.
    artifacts = client.source.list_artifacts("main")
    assert all(art.build_id == parent_build for art in artifacts)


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
    assert any(p.stem == entry.patch_id.replace("_", "-") or p.name.endswith(".json") for p in accepted_dir.glob("*.json"))
    # Journal cleared.
    assert list(JournalStore(client.source.source_dir).iter_active()) == []


def test_recovery_is_idempotent(tmp_path: Path) -> None:
    from mbr.api.client import MemoryClient

    client = MemoryClient(tmp_path / "memory")
    client.init()
    _simulate_partial_commit(client, "compiled")
    client.source.recover_transactions()
    second = client.source.recover_transactions()
    assert second["rollbackable"] == 0
    assert second["replayable"] == 0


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
```

- [ ] **Step 2: Run tests to verify failure**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_source_journal.py -v -k recovery`
Expected: AttributeError on `recover_transactions`.

- [ ] **Step 3: Implement `recover_transactions`**

Add to `src/mbr/source/repository.py` (after `checkout_build`):

```python
    def recover_transactions(self, dry_run: bool = False) -> dict[str, Any]:
        """Scan source/journal/ for in-flight transactions; rollback or replay each.

        Returns a counts dict: {replayable, rollbackable, requires_human, completed, dry_run}.
        """

        store = JournalStore(self.source_dir)
        report: dict[str, Any] = {
            "replayable": 0,
            "rollbackable": 0,
            "requires_human": 0,
            "completed": 0,
            "dry_run": dry_run,
            "entries": [],
        }
        if not store.root.exists():
            return report

        # Collect entries (including corrupt ones) without holding handles open.
        active_files = sorted(store.root.glob("*.json"))
        for path in active_files:
            try:
                tx = SourceTransaction.model_validate(read_json(path))
            except Exception as exc:
                report["requires_human"] += 1
                report["entries"].append({"path": str(path), "classification": "requires_human", "reason": str(exc)})
                continue
            classification = _classify_transaction(tx)
            report["entries"].append({"tx_id": tx.tx_id, "stage": tx.stage, "classification": classification})
            if classification == "requires_human":
                report["requires_human"] += 1
                continue
            if dry_run:
                if classification == "replayable":
                    report["replayable"] += 1
                else:
                    report["rollbackable"] += 1
                continue
            with writer_lock(self.root):
                if classification == "rollbackable":
                    self._rollback_transaction(tx, store)
                    report["rollbackable"] += 1
                else:
                    self._replay_transaction(tx, store)
                    report["replayable"] += 1
        return report

    def _rollback_transaction(self, tx: SourceTransaction, store: JournalStore) -> None:
        branch_base = Path(tx.branch_base_path)
        backup = Path(tx.branch_base_backup_path)
        # Remove orphan tmp dirs from this tx.
        for tmp_dir in branch_base.parent.glob(f"{branch_base.name}.tmp-{tx.tx_id}"):
            shutil.rmtree(tmp_dir, ignore_errors=True)
        if tx.stage == "source_written" and backup.exists():
            # Branch base currently holds the failed-commit artifacts; swap it for the backup.
            if branch_base.exists():
                aborted = branch_base.with_name(f"{branch_base.name}.aborted-{tx.tx_id}")
                if aborted.exists():
                    shutil.rmtree(aborted)
                os.rename(branch_base, aborted)
                shutil.rmtree(aborted, ignore_errors=True)
            os.rename(backup, branch_base)
        store.discard(tx.tx_id)

    def _replay_transaction(self, tx: SourceTransaction, store: JournalStore) -> None:
        # Recovery never rebuilds the patch; it finishes the remaining write stages.
        commit = self._reconstruct_commit_for(tx)
        ref = BranchRef(
            branch_id=tx.branch_id,
            head_commit_id=commit.id,
            build_id=tx.next_build_id,
            updated_at=commit.committed_at,
        )
        stage_index = STAGE_ORDER.index(tx.stage)  # imported below
        if stage_index < STAGE_ORDER.index("ref_written"):
            # `compiled` is the only stage in this range that lands here.
            self._write_branch_ref(ref)
        if stage_index < STAGE_ORDER.index("commit_logged"):
            self._append_commit_if_missing(commit)
        if stage_index < STAGE_ORDER.index("accepted_patch_written"):
            self._copy_proposed_to_accepted(tx.patch_id)
        # Clean up backup created during apply_patch.
        backup = Path(tx.branch_base_backup_path)
        if backup.exists():
            shutil.rmtree(backup)
        store.complete(tx.tx_id)

    def _reconstruct_commit_for(self, tx: SourceTransaction) -> Commit:
        """Read the original commit from the log if already appended, else synthesize from tx."""

        for entry in iter_jsonl(self.commit_log_path):
            if entry.get("id") == tx.commit_id:
                return Commit.model_validate(entry)
        # Synthesize a minimal commit using the proposed patch as the source of truth.
        proposed_path = self.patches_dir / "proposed" / f"{slugify(tx.patch_id)}.json"
        patch = ArtifactPatch.model_validate(read_json(proposed_path))
        return Commit(
            id=tx.commit_id,
            patch_id=tx.patch_id,
            parent_commit_id=tx.parent_commit_id,
            branch_id=tx.branch_id,
            build_id=tx.next_build_id,
            committed_at=tx.last_updated_at,
            validator_results=[ValidatorResult(check="recovered", passed=True, detail=f"replayed from journal {tx.tx_id}")],
            diff_summary=self.diff_summary(patch),
            daemon_model=patch.proposed_by,
            compiler_version=self.compiler_version,
        )

    def _append_commit_if_missing(self, commit: Commit) -> None:
        for entry in iter_jsonl(self.commit_log_path):
            if entry.get("id") == commit.id:
                return
        append_jsonl(self.commit_log_path, commit)

    def _copy_proposed_to_accepted(self, patch_id: str) -> None:
        proposed_path = self.patches_dir / "proposed" / f"{slugify(patch_id)}.json"
        if not proposed_path.exists():
            return
        accepted_path = self.patches_dir / "accepted" / f"{slugify(patch_id)}.json"
        atomic_write_json(accepted_path, read_json(proposed_path))
```

Add a module-level import (top of file, after existing `from mbr.source.models import …`):

```python
from mbr.source.journal import JournalStore, SourceTransaction, STAGE_ORDER
```

Add a module-level helper at the bottom (alongside `_artifact_from_draft`):

```python
def _classify_transaction(tx: SourceTransaction) -> str:
    stage = tx.stage
    if stage in ("validated",) :
        return "rollbackable"
    if stage in ("source_written",):
        return "rollbackable"
    if stage in ("compiled", "ref_written", "commit_logged", "accepted_patch_written"):
        return "replayable"
    return "requires_human"
```

- [ ] **Step 4: Run tests**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_source_journal.py -v`
Expected: all tests pass.

Then run the full suite to confirm no regression:

Run: `PATH="$PWD/.venv/bin:$PATH" pytest -v`
Expected: all pre-existing tests still pass.

- [ ] **Step 5: Commit**

```bash
git add src/mbr/source/repository.py tests/test_source_journal.py
git commit -m "source: recover_transactions classifies and converges in-flight commits"
```

---

## Task 5: Add `mbr source recover` CLI

**Files:**
- Modify: `src/mbr/adapters/cli/app.py`
- Modify: `src/mbr/api/client.py` — confirm an `MemoryClient.source` attribute exists; add `recover_source_transactions` pass-through if not.
- Test: append to `tests/test_source_journal.py`

- [ ] **Step 1: Confirm client surface**

Read `src/mbr/api/client.py` once and confirm `MemoryClient.source` is a `SourceRepository`. If a thin `recover_source_transactions(dry_run: bool = False)` does not exist, add it as:

```python
    def recover_source_transactions(self, dry_run: bool = False) -> dict[str, Any]:
        return self.source.recover_transactions(dry_run=dry_run)
```

- [ ] **Step 2: Write the failing CLI test**

Append to `tests/test_source_journal.py`:

```python
from typer.testing import CliRunner

from mbr.adapters.cli.app import app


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
```

- [ ] **Step 3: Run tests to verify failure**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_source_journal.py::test_cli_source_recover_dry_run -v`
Expected: Typer reports "No such command 'source'".

- [ ] **Step 4: Add the CLI command**

In `src/mbr/adapters/cli/app.py`, after the existing `session_app` definition:

```python
source_app = typer.Typer(help="Source repository commands")
app.add_typer(source_app, name="source")


@source_app.command("recover")
def source_recover(
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would happen without modifying state"),
    root: Path = typer.Option(Path(".memory")),
) -> None:
    report = MemoryClient(root).recover_source_transactions(dry_run=dry_run)
    console.print(json.dumps(report, indent=2, sort_keys=True))
```

- [ ] **Step 5: Run tests**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_source_journal.py -v`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add src/mbr/adapters/cli/app.py src/mbr/api/client.py tests/test_source_journal.py
git commit -m "cli: mbr source recover [--dry-run]"
```

---

## Task 6: Update docs

**Files:**
- Modify: `docs/v2-implementation-status.md`
- Modify: `docs/v2-production-readiness-audit.md`
- Modify: `docs/decisions.md`

- [ ] **Step 1: Update `docs/v2-implementation-status.md`**

In the `## Done` list, add:
```markdown
- source commit crash-recovery journal at `source/journal/<tx_id>.json` with stage transitions (`validated → source_written → compiled → ref_written → commit_logged → accepted_patch_written → committed`); `mbr source recover [--dry-run]` rolls back early stages or replays late stages; rollback-safe `_replace_branch_artifacts` via backup-rename
```

In the `## Remaining Gaps` section, replace the "source transaction recovery is local-filesystem safe …" bullet with:
```markdown
- crash-recovery journal and `mbr source recover` ship; fsync discipline tuning, concurrent-writer stress tests, branch merge/rebase semantics, and full diff/rollback/explain CLI remain future work
```

- [ ] **Step 2: Update `docs/v2-production-readiness-audit.md`**

Replace §3's "Not production-ready yet" block with a "Closed in this hardening pass" line that lists the journal, recovery command, and backup-rename, plus a slim "Not production-ready yet" remainder (fsync, multi-writer stress, branch merge/rebase, full CLI rollback workflow). Remove the "Next implementation slice:" subsection — it is now done.

In the `### P0` priority list, remove item 2 ("Add crash-recovery journal or recovery command for source commits").

- [ ] **Step 3: Add `D013` to `docs/decisions.md`**

Append:
```markdown
## D013: Source Commit Crash-Recovery Journal

Each call to `SourceRepository.apply_patch` writes a `SourceTransaction` JSON record under `source/journal/<tx_id>.json` and rewrites it atomically before each subsequent destructive step. On success the record is moved into `source/journal/.completed/` for audit. On crash, `mbr source recover` (and `SourceRepository.recover_transactions`) classifies each active entry as rollbackable (early stages — undo via a backup-rename of `source/branches/<branch>/artifacts.backup-<tx_id>`) or replayable (late stages — finish the remaining ref/commit/accepted-patch writes idempotently). Corrupt or unknown entries are classified `requires_human` and left untouched.

Tradeoff: each successful commit now writes the journal six extra times (one per stage) and creates+removes a backup directory. That cost buys a system where a `kill -9` between any two stages converges deterministically on the next `mbr source recover`. The journal is *only* a recovery aid — it is never authoritative for source state.
```

- [ ] **Step 4: Verify docs check passes**

Run: `PATH="$PWD/.venv/bin:$PATH" make docs-check`
Expected: pass.

- [ ] **Step 5: Commit**

```bash
git add docs/v2-implementation-status.md docs/v2-production-readiness-audit.md docs/decisions.md
git commit -m "docs: D013 source crash-recovery journal; status and audit updated"
```

---

## Task 7: Full validation

- [ ] **Step 1: Run the full validation matrix**

```bash
PATH="$PWD/.venv/bin:$PATH" make test
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make typecheck
PATH="$PWD/.venv/bin:$PATH" make docs-check
PATH="$PWD/.venv/bin:$PATH" make architecture-sim
```

Expected: all pass. `make architecture-sim` regenerates `docs/architecture-review/simulation-results.json` (gitignored). Only update `docs/architecture-review/simulation-findings.md` if the journal write cost materially changed a recorded number.

- [ ] **Step 2: Verifier subagent (if running in subagent-driven mode)**

Dispatch a fresh verifier subagent with model `sonnet` to run the full matrix and report the literal command output. Trust the output, not any summary.

- [ ] **Step 3: Final commit if any test/doc fixups were needed**

```bash
git status
# only commit if there are real fixups; do not create empty commits
```

---

## Self-Review Notes

- **Spec coverage:** Every bullet from `docs/next-session-production-prompt.md` P0-A and `docs/v2-production-readiness-audit.md` §3 "Next implementation slice" is covered by Tasks 1–6.
- **Invariants:** Evidence layer untouched (Tasks 1–5). Source mutation still flows through `ArtifactPatch` (Task 4 recovery reads the proposed-patch JSON when reconstructing a commit, it never bypasses validation for *new* patches). Compiler is called but not modified.
- **Decomposition:** Each task is independently testable. Tasks 2 and 3 share `src/mbr/source/repository.py` and must be sequential. Task 5 depends on Task 4. Task 6 docs can be drafted in parallel with Task 7 verification.
- **Type consistency:** `SourceTransaction.advance` returns a new instance (Pydantic `model_copy`); all call sites assign the result back. `recover_transactions` returns `dict[str, Any]` consistently. `_replace_branch_artifacts` keeps backwards compatibility via keyword-only `tx_id` default.
