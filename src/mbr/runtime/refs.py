"""Runtime reference helpers."""

from __future__ import annotations

from mbr.runtime.models import RuntimeRef


def provenance_refs(evidence_ids: list[str]) -> list[RuntimeRef]:
    return [RuntimeRef(kind="provenance", target_id=event_id, reason="supports selected claim") for event_id in evidence_ids]
