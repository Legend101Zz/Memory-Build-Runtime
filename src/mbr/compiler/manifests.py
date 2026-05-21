"""Compiler manifest models."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ManifestArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    artifact_id: str
    kind: str
    title: str
    path: str
    claim_count: int


class BuildManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    build_id: str
    branch_id: str
    compiler_version: str
    generated_at: str
    artifact_count: int
    artifacts: list[ManifestArtifact] = Field(default_factory=list)
    reports: list[str] = Field(default_factory=list)
