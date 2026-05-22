"""IR rebuild entry point."""

from __future__ import annotations

from pathlib import Path

from mbr.ir.repository import IRRepository


def rebuild_ir(root: str | Path, build: str | None = None) -> Path:
    return IRRepository(root).rebuild(build)
