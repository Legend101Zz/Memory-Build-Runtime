"""Compatibility storage wrapper for older MVP imports."""

from __future__ import annotations

from pathlib import Path

from mbr.core.jsonio import append_jsonl, iter_jsonl, read_json, write_json
from mbr.evidence.models import EventInput
from mbr.source.repository import SourceRepository


class MemoryStore(SourceRepository):
    def __init__(self, root: str | Path = ".memory") -> None:
        super().__init__(root)

    def append_event(self, event_input: EventInput):
        return self.evidence.append_event(event_input)

    def load_events(self):
        return self.evidence.load_events()

    def get_event(self, event_id: str):
        return self.evidence.load_events()[event_id]


__all__ = ["MemoryStore", "append_jsonl", "iter_jsonl", "read_json", "write_json"]
