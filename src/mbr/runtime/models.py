"""Runtime memory models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RuntimeRefKind = Literal["strong", "weak", "scoped", "derived", "provenance", "invalidates", "watcher"]
Generation = Literal["nursery", "young", "mature", "old", "cold", "quarantine"]
SculptorState = Literal["focused", "folded", "hidden", "pinned", "released"]
VerificationStatus = Literal["requested", "checked", "passed", "failed", "expired", "released"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class RuntimeRef(StrictModel):
    kind: RuntimeRefKind
    target_id: str
    reason: str


class RuntimeObject(StrictModel):
    object_id: str
    memory_object_id: str
    activation: float = Field(ge=0.0, le=1.0)
    generation: Generation
    refs: list[RuntimeRef] = Field(default_factory=list)
    pinned_by: list[str] = Field(default_factory=list)
    scope_frame_id: str
    last_used_at: str
    must_verify_before_use: bool = False
    sculptor_state: SculptorState = "focused"


class VerificationQueueItem(StrictModel):
    claim_id: str
    status: VerificationStatus
    requested_at: str
    updated_at: str
    reason: str | None = None
    checked_at: str | None = None
    result: str | None = None


class TaskFrame(StrictModel):
    id: str
    goal: str
    intent: str
    scope_ids: list[str] = Field(default_factory=list)
    opened_at: str


class GoalStack(StrictModel):
    goals: list[str] = Field(default_factory=list)


class RuntimeSession(StrictModel):
    id: str
    agent_id: str
    build_id: str
    task_frame: TaskFrame
    goal_stack: GoalStack
    active: dict[str, RuntimeObject] = Field(default_factory=dict)
    cold: dict[str, RuntimeObject] = Field(default_factory=dict)
    quarantine: dict[str, RuntimeObject] = Field(default_factory=dict)
    hidden: dict[str, str] = Field(default_factory=dict)
    verification_queue: dict[str, VerificationQueueItem] = Field(default_factory=dict)
    budget_tokens: int
    opened_at: str
    last_packet_at: str | None = None


class ClaimSummary(StrictModel):
    claim_id: str
    artifact_id: str
    entity_id: str
    status: str
    confidence: float
    text: str
    predicate: str | None = None
    object: str | None = None
    evidence_ids: list[str]
    asserted_at: str
    valid_from: str | None = None
    valid_until: str | None = None
    superseded_by: str | None = None
    requires_verification: bool = False
    verification_hint: str | None = None
    selection_reason: str


class ProvenanceRecord(StrictModel):
    evidence_id: str
    spans: list[str] = Field(default_factory=list)


class Citation(StrictModel):
    claim_id: str
    evidence_ids: list[str]
    spans: list[str] = Field(default_factory=list)


class OmittedClaim(StrictModel):
    claim_id: str
    reason: str


class ContextPacket(StrictModel):
    build_id: str
    task_session_id: str
    goal: str
    intent: str
    active_constraints: list[str]
    current_claims: list[ClaimSummary]
    historical_context: list[ClaimSummary] = Field(default_factory=list)
    relevant_procedures: list[ClaimSummary] = Field(default_factory=list)
    decisions: list[ClaimSummary] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    verification_required: list[str] = Field(default_factory=list)
    citations: list[Citation]
    omitted_but_reachable: list[OmittedClaim] = Field(default_factory=list)
    rendered_markdown: str
    selection_reasons: dict[str, str] = Field(default_factory=dict)
