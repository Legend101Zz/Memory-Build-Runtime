"""Runtime generation transition helpers."""

from __future__ import annotations


def promote_generation(current: str, verified: bool = False, reused: bool = False) -> str:
    if current == "quarantine":
        return "quarantine"
    if verified:
        return "mature"
    if reused and current == "nursery":
        return "young"
    if reused and current == "young":
        return "mature"
    return current
