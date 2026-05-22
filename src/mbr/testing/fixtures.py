"""Test fixture helpers for MBR."""

from __future__ import annotations

from pathlib import Path

from mbr.api.client import MemoryClient
from mbr.core.ids import new_id
from mbr.core.time import now_iso
from mbr.evidence.models import EventInput
from mbr.source.models import ArtifactDraft, ArtifactPatch, Claim, CreateArtifactOp


def initialized_client(root: Path) -> MemoryClient:
    client = MemoryClient(root)
    client.init()
    return client


def create_artifact_patch(
    client: MemoryClient,
    *,
    event_content: str,
    artifact_id: str,
    kind: str = "entity",
    entity_ref: str = "user:default",
    claim_id: str = "claim_fixture",
    claim_text: str | None = None,
    predicate: str | None = None,
    object_value: str | None = None,
) -> ArtifactPatch:
    event = client.submit_event(EventInput(kind="user_msg", content=event_content, source_pointer="fixture:event"))
    return ArtifactPatch(
        patch_id=new_id("patch"),
        parent_build_id=client.source.current_build_id(),
        target_artifact_id=artifact_id,
        evidence_ids=[event.id],
        rationale="fixture artifact",
        proposed_by="fixture",
        proposed_at=now_iso(),
        ops=[
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id=artifact_id,
                    kind=kind,  # type: ignore[arg-type]
                    title=artifact_id.replace("-", " ").title(),
                    entity_refs=[entity_ref],
                    last_modified=now_iso(),
                    claims=[
                        Claim(
                            id=claim_id,
                            status="current",
                            confidence=0.9,
                            text=claim_text or event_content,
                            predicate=predicate,
                            object=object_value,
                            evidence=[event.id],
                            section="fixture",
                            asserted_at=now_iso(),
                            valid_from=event.observed_at,
                        )
                    ],
                ),
            )
        ],
    )
