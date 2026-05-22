"""Activation graph construction."""

from __future__ import annotations

from mbr.core.ids import new_id
from mbr.core.time import now_iso
from mbr.ir.repository import IRRepository
from mbr.runtime.models import Generation, RuntimeObject, RuntimeRef


class ActivationGraphBuilder:
    def __init__(self, ir: IRRepository) -> None:
        self.ir = ir

    def activate(self, *, session_id: str, intent: str, depth: int, build: str) -> tuple[list[str], dict[str, RuntimeObject]]:
        roots = self.ir.resolve_entity(intent, build=build)
        claims = self.ir.claims_for_neighborhood(roots, depth=depth, build=build)
        objects: dict[str, RuntimeObject] = {}
        for claim in claims:
            generation = "quarantine" if claim.status in {"quarantine", "conflicted"} else _generation_for(claim.status)
            refs = [RuntimeRef(kind="provenance", target_id=evidence_id, reason="claim citation") for evidence_id in claim.evidence_ids]
            if claim.superseded_by:
                refs.append(RuntimeRef(kind="invalidates", target_id=claim.superseded_by, reason="supersede chain"))
            objects[claim.claim_id] = RuntimeObject(
                object_id=new_id("rt"),
                memory_object_id=claim.claim_id,
                activation=_activation_score(claim, roots),
                generation=generation,
                refs=refs,
                pinned_by=[],
                scope_frame_id=session_id,
                last_used_at=now_iso(),
                must_verify_before_use=claim.requires_verification or _looks_like_code_claim(claim.text, claim.entity_id),
            )
        return roots, objects


def _generation_for(status: str) -> Generation:
    if status == "current":
        return "mature"
    if status in {"historical", "stale"}:
        return "cold"
    return "young"


def _activation_score(claim, roots: list[str]) -> float:
    score = claim.confidence
    if claim.entity_id in roots or claim.claim_id in roots:
        score += 0.2
    if claim.status == "current":
        score += 0.1
    if claim.requires_verification:
        score -= 0.1
    return max(0.0, min(1.0, score))


def _looks_like_code_claim(text: str, entity_id: str) -> bool:
    lowered = f"{text} {entity_id}".lower()
    markers = ["file:", "src/", ".py", ".ts", "function", "class", "method", "signature", "line "]
    return any(marker in lowered for marker in markers)
