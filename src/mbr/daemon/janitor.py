"""Janitor checks for stale and conflicting source state."""

from __future__ import annotations

from collections import defaultdict

from mbr.source.models import Artifact, Claim


class Janitor:
    def find_conflicting_current_claims(self, artifacts: list[Artifact]) -> list[tuple[Claim, Claim]]:
        by_key: dict[tuple[str, str | None], list[Claim]] = defaultdict(list)
        for artifact in artifacts:
            entity = artifact.entity_refs[0] if artifact.entity_refs else artifact.artifact_id
            for claim in artifact.claims:
                if claim.status == "current" and claim.predicate:
                    by_key[(entity, claim.predicate)].append(claim)
        conflicts: list[tuple[Claim, Claim]] = []
        for claims in by_key.values():
            for idx, left in enumerate(claims):
                for right in claims[idx + 1 :]:
                    if left.object != right.object and left.scope.key() == right.scope.key():
                        conflicts.append((left, right))
        return conflicts
