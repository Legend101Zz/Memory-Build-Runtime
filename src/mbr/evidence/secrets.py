"""Secret scanning and redaction before evidence append."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SecretPolicyAction = Literal["reject", "redact", "quarantine"]


class SecretFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    replacement: str


class SecretScanResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    original_content: str
    content: str
    findings: list[SecretFinding] = Field(default_factory=list)
    action: SecretPolicyAction = "redact"

    @property
    def changed(self) -> bool:
        return self.content != self.original_content


SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("openai_api_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), "[REDACTED_OPENAI_API_KEY]"),
    ("openrouter_api_key", re.compile(r"\bsk-or-[A-Za-z0-9_-]{16,}\b"), "[REDACTED_OPENROUTER_API_KEY]"),
    ("generic_bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{24,}\b"), "Bearer [REDACTED_TOKEN]"),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_ACCESS_KEY]"),
)


def scan_and_redact(content: str, action: SecretPolicyAction = "redact") -> SecretScanResult:
    """Detect obvious secrets and apply the configured local evidence policy."""

    findings: list[SecretFinding] = []
    replacements: list[tuple[int, int, str, str]] = []
    for kind, pattern, replacement in SECRET_PATTERNS:
        for match in pattern.finditer(content):
            findings.append(SecretFinding(kind=kind, start=match.start(), end=match.end(), replacement=replacement))
            replacements.append((match.start(), match.end(), replacement, kind))
    if not findings:
        return SecretScanResult(original_content=content, content=content, action=action)
    if action == "reject":
        return SecretScanResult(original_content=content, content=content, findings=findings, action=action)
    redacted = content
    for start, end, replacement, _kind in sorted(replacements, reverse=True):
        redacted = f"{redacted[:start]}{replacement}{redacted[end:]}"
    return SecretScanResult(original_content=content, content=redacted, findings=findings, action=action)
