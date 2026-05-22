"""Deterministic candidate extraction used by fake proposer tests."""

from __future__ import annotations

from dataclasses import dataclass

from mbr.evidence.models import EvidenceEvent


@dataclass(frozen=True, slots=True)
class CandidateClaim:
    predicate: str
    object: str
    text: str


class Extractor:
    def extract(self, event: EvidenceEvent) -> list[CandidateClaim]:
        text = event.content.strip()
        lower = text.lower()
        if "prefers " in lower:
            obj = text.split("prefers ", 1)[1].strip().rstrip(".")
            return [CandidateClaim(predicate="preference", object=obj, text=f"User prefers {obj}.")]
        if "switched to " in lower:
            obj = text.split("switched to ", 1)[1].strip().rstrip(".")
            return [CandidateClaim(predicate="preference", object=obj, text=f"User preference changed to {obj}.")]
        if "decision" in lower:
            return [CandidateClaim(predicate="decision", object=text, text=text)]
        if "procedure" in lower or "runbook" in lower:
            return [CandidateClaim(predicate="procedure", object=text, text=text)]
        return [CandidateClaim(predicate="observation", object=text, text=text)]
