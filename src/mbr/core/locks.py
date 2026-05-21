"""Small cross-process writer lock using the platform file lock."""

from __future__ import annotations

import fcntl
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TextIO


@contextmanager
def writer_lock(root: Path, name: str = "writer.lock") -> Iterator[None]:
    """Hold an exclusive lock for source/evidence mutations."""

    root.mkdir(parents=True, exist_ok=True)
    lock_path = root / name
    with lock_path.open("a+", encoding="utf-8") as handle:
        _lock(handle)
        try:
            yield
        finally:
            _unlock(handle)


def _lock(handle: TextIO) -> None:
    fcntl.flock(handle.fileno(), fcntl.LOCK_EX)


def _unlock(handle: TextIO) -> None:
    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
