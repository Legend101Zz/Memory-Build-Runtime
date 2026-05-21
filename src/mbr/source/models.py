"""Canonical artifact, patch, branch, and commit models."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator

from mbr.evidence.models import Scope

ArtifactKind = Literal["entity", "task", "decision", "procedure", "project", "contradiction"]
ClaimStatus = Literal["current", "historical", "tentative", "conflicted", "quarantine", "stale"]
LinkRelation = Literal[
    "supports",
    "derived_from",
    "extends",
    "supersedes",
    "contradicts",
    "depends_on",
    "invalidates",
    "mentions",
    "describes",
    "affects",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class Claim(StrictModel):
    id: str
    status: ClaimStatus
    confidence: float = Field(ge=0.0, le=1.0)
    text: str
    predicate: str | None = None
    object: str | None = None
    evidence: list[str]
    section: str
    asserted_at: str
    valid_from: str | None = None
    valid_until: str | None = None
    superseded_by: str | None = None
    scope: Scope = Field(default_factory=Scope)
    requires_verification: bool = False
    verification_hint: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("evidence")
    @classmethod
    def evidence_required(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("claims must cite at least one evidence id")
        return value


class Link(StrictModel):
    id: str
    to: str
    relation: LinkRelation
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[str]
    asserted_at: str
    valid_from: str | None = None
    valid_until: str | None = None

    @field_validator("evidence")
    @classmethod
    def evidence_required(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("links must cite at least one evidence id")
        return value


class ArtifactDraft(StrictModel):
    artifact_id: str
    kind: ArtifactKind
    title: str
    entity_refs: list[str]
    last_modified: str
    supersedes: list[str] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    links: list[Link] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class Artifact(ArtifactDraft):
    build_id: str


class CreateArtifactOp(StrictModel):
    kind: Literal["create_artifact"]
    artifact: ArtifactDraft


class AddClaimOp(StrictModel):
    kind: Literal["add_claim"]
    artifact_id: str
    claim: Claim


class UpdateClaimOp(StrictModel):
    kind: Literal["update_claim"]
    artifact_id: str
    claim_id: str
    updates: dict[str, Any]


class SupersedeClaimOp(StrictModel):
    kind: Literal["supersede_claim"]
    artifact_id: str
    old_claim_id: str
    new_claim: Claim


class MarkStaleOp(StrictModel):
    kind: Literal["mark_stale"]
    artifact_id: str
    claim_id: str
    reason: str


class QuarantineOp(StrictModel):
    kind: Literal["quarantine"]
    artifact_id: str
    claim_id: str
    reason: str


class AddLinkOp(StrictModel):
    kind: Literal["add_link"]
    artifact_id: str
    link: Link


class RemoveLinkOp(StrictModel):
    kind: Literal["remove_link"]
    artifact_id: str
    link_id: str


class RejectAsNoiseOp(StrictModel):
    kind: Literal["reject_as_noise"]
    event_id: str
    reason: str


ArtifactOp = Annotated[
    CreateArtifactOp | AddClaimOp | UpdateClaimOp | SupersedeClaimOp | MarkStaleOp | QuarantineOp | AddLinkOp | RemoveLinkOp | RejectAsNoiseOp,
    Field(discriminator="kind"),
]
ArtifactOpAdapter: TypeAdapter[ArtifactOp] = TypeAdapter(ArtifactOp)


class ArtifactPatch(StrictModel):
    patch_id: str
    parent_build_id: str
    target_artifact_id: str
    ops: list[ArtifactOp]
    evidence_ids: list[str]
    rationale: str
    proposed_by: str
    proposed_at: str
    branch_id: str = "main"

    @field_validator("ops")
    @classmethod
    def ops_required(cls, value: list[ArtifactOp]) -> list[ArtifactOp]:
        if not value:
            raise ValueError("patch must include at least one op")
        return value


class ValidatorResult(StrictModel):
    check: str
    passed: bool
    detail: str | None = None


class Commit(StrictModel):
    id: str
    patch_id: str
    parent_commit_id: str | None
    branch_id: str
    build_id: str
    committed_at: str
    validator_results: list[ValidatorResult]
    diff_summary: str
    daemon_model: str | None = None
    compiler_version: str = "mbr-v2"


class BranchRef(StrictModel):
    branch_id: str
    head_commit_id: str | None = None
    build_id: str
    updated_at: str


ARTIFACT_KIND_DIRS: dict[str, str] = {
    "entity": "entities",
    "task": "tasks",
    "decision": "decisions",
    "procedure": "procedures",
    "project": "projects",
    "contradiction": "contradictions",
}
