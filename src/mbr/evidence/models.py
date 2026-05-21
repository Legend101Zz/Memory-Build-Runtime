"""Append-only evidence models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

EventKind = Literal[
    "user_msg",
    "agent_msg",
    "tool_call",
    "tool_result",
    "file_diff",
    "test_result",
    "document",
    "command_output",
    "transcript",
]

BlobKind = Literal["file", "diff", "command_output", "transcript", "document", "screenshot", "other"]
RedactionReason = Literal["secret_scan", "manual_retention", "manual_redaction"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class Scope(StrictModel):
    user_id: str | None = None
    project_id: str | None = None
    task_id: str | None = None
    branch_id: str | None = None
    team_id: str | None = None

    def key(self) -> tuple[str | None, str | None, str | None, str | None, str | None]:
        return (self.user_id, self.project_id, self.task_id, self.branch_id, self.team_id)

    def is_global(self) -> bool:
        return all(value is None for value in self.key())


class SourceSpan(StrictModel):
    id: str
    event_id: str
    source_pointer: str
    label: str | None = None
    start_line: int | None = Field(default=None, ge=1)
    end_line: int | None = Field(default=None, ge=1)
    start_byte: int | None = Field(default=None, ge=0)
    end_byte: int | None = Field(default=None, ge=0)
    content_hash: str | None = None

    @field_validator("end_line")
    @classmethod
    def line_range_is_ordered(cls, value: int | None, info) -> int | None:
        start = info.data.get("start_line")
        if value is not None and start is not None and value < start:
            raise ValueError("end_line must be greater than or equal to start_line")
        return value

    @field_validator("end_byte")
    @classmethod
    def byte_range_is_ordered(cls, value: int | None, info) -> int | None:
        start = info.data.get("start_byte")
        if value is not None and start is not None and value < start:
            raise ValueError("end_byte must be greater than or equal to start_byte")
        return value


class EventInput(StrictModel):
    kind: EventKind
    content: str
    source_pointer: str
    observed_at: str | None = None
    scope: Scope = Field(default_factory=Scope)
    spans: list[SourceSpan] = Field(default_factory=list)
    metadata: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class EvidenceEvent(StrictModel):
    id: str
    kind: EventKind
    observed_at: str
    content: str
    content_hash: str
    source_pointer: str
    scope: Scope = Field(default_factory=Scope)
    span_ids: list[str] = Field(default_factory=list)
    duplicate_of: str | None = None
    metadata: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class BlobRecord(StrictModel):
    id: str
    event_id: str
    kind: BlobKind
    path: str
    content_hash: str
    size_bytes: int = Field(ge=0)
    source_pointer: str
    created_at: str


class RetentionPolicy(StrictModel):
    policy: Literal["append_only_v2"] = "append_only_v2"
    evidence_deletion: str = "deferred explicit retention or redaction policy only"
    redaction: str = "secret scanner redacts before append; later manual redaction is recorded append-only"
    secret_policy: Literal["reject", "redact", "quarantine"] = "redact"


class RedactionRecord(StrictModel):
    id: str
    event_id: str | None = None
    original_content_hash: str | None = None
    redacted_content_hash: str | None = None
    reason: RedactionReason
    policy: str
    finding_kinds: list[str] = Field(default_factory=list)
    created_at: str
    note: str | None = None
