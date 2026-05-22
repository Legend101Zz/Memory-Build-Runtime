"""Compatibility patch applier wrapper."""

from __future__ import annotations

from mbr.source.models import ArtifactPatch, Commit
from mbr.source.repository import SourceRepository


class PatchApplier:
    def __init__(self, store: SourceRepository) -> None:
        self.store = store

    def apply_patch(self, patch: ArtifactPatch, render: bool = True) -> Commit:
        return self.store.apply_patch(patch)
