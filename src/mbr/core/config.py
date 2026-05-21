"""Runtime and repository configuration models."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class MBRSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root: Path = Path(".memory")
    default_branch: str = "main"
    compiler_version: str = "mbr-v2"
    default_budget_tokens: int = Field(default=4000, ge=100)
    max_activation_depth: int = Field(default=2, ge=0, le=5)
