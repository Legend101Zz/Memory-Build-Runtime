"""Source transaction journal for crash recovery."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Literal, get_args

from pydantic import Field

from mbr.core.ids import slugify
from mbr.core.jsonio import atomic_write_json, read_json
from mbr.source.models import StrictModel

TransactionStage = Literal[
    "validated",
    "source_written",
    "compiled",
    "ref_written",
    "commit_logged",
    "accepted_patch_written",
]

STAGE_ORDER: tuple[TransactionStage, ...] = get_args(TransactionStage)


class SourceTransaction(StrictModel):
    """A single in-flight source commit transaction."""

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
        if STAGE_ORDER.index(stage) <= STAGE_ORDER.index(self.stage):
            raise ValueError(
                f"Cannot advance from {self.stage!r} to {stage!r}: stages are forward-only"
            )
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
