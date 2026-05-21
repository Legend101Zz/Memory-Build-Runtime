"""Timestamp helpers."""

from __future__ import annotations

from datetime import UTC, datetime


def now_iso() -> str:
    """Return a deterministic UTC ISO-8601 string ending in Z."""

    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso(value: str) -> datetime:
    """Parse the timestamp format written by MBR."""

    return datetime.fromisoformat(value.replace("Z", "+00:00"))
