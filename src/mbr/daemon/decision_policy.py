"""Deterministic decision policy for proposer tests."""

from __future__ import annotations

from typing import Literal

from mbr.runtime.models import ClaimSummary

Decision = Literal["novelty", "reinforcement", "supersede", "scoped_change", "noise"]


def classify_event(content: str, existing_claims: list[ClaimSummary], scoped: bool = False) -> Decision:
    lowered = content.strip().lower()
    if lowered in {"ok", "okay", "sounds good", "thanks", "thank you"}:
        return "noise"
    if scoped and existing_claims:
        return "scoped_change"
    if "switched to" in lowered or "now prefers" in lowered:
        return "supersede"
    for claim in existing_claims:
        if claim.object and claim.object.lower() in lowered:
            return "reinforcement"
    return "novelty"
