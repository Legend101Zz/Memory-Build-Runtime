"""FTS helpers."""

from __future__ import annotations


def escape_fts_token(value: str) -> str:
    return value.replace('"', "")
