"""Verification helpers for high-risk runtime use."""

from __future__ import annotations

from mbr.runtime.models import ClaimSummary


def needs_source_verification(claim: ClaimSummary, query: str = "") -> bool:
    if claim.requires_verification:
        return True
    text = f"{claim.text} {claim.entity_id} {query}".lower()
    return any(marker in text for marker in ["file:", "src/", ".py", ".ts", "function", "delete", "migrate", "deploy"])
