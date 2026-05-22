"""Daemon provider configuration."""

from __future__ import annotations

import os
from typing import Any, Literal, Self, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator

DaemonBackend = Literal["fake", "openai", "openrouter", "openai-compatible", "local"]
ResponseFormatMode = Literal["none", "json_object", "json_schema"]

SUPPORTED_BACKENDS: dict[str, dict[str, str]] = {
    "fake": {
        "description": "Deterministic offline proposer for tests and dogfood.",
        "api_key_env": "none",
        "default_base_url": "none",
    },
    "openai": {
        "description": "Hosted OpenAI chat completions with JSON schema structured output.",
        "api_key_env": "MBR_DAEMON_API_KEY or OPENAI_API_KEY",
        "default_base_url": "https://api.openai.com/v1",
    },
    "openrouter": {
        "description": "OpenRouter OpenAI-compatible chat completions with optional attribution headers.",
        "api_key_env": "OPENROUTER_API_KEY",
        "default_base_url": "https://openrouter.ai/api/v1",
    },
    "openai-compatible": {
        "description": "Generic hosted OpenAI-compatible /chat/completions endpoint.",
        "api_key_env": "MBR_DAEMON_API_KEY",
        "default_base_url": "required via MBR_DAEMON_BASE_URL",
    },
    "local": {
        "description": "Local OpenAI-compatible server, defaulting to Ollama.",
        "api_key_env": "optional MBR_DAEMON_API_KEY",
        "default_base_url": "http://localhost:11434/v1",
    },
}


class DaemonConfig(BaseModel):
    """Configuration for turning evidence into ArtifactPatch proposals."""

    model_config = ConfigDict(extra="forbid")

    backend: DaemonBackend = "fake"
    model: str = "gpt-4.1-mini"
    base_url: str = "https://api.openai.com/v1"
    api_key: str | None = None
    timeout_seconds: float = Field(default=30.0, gt=0.0)
    response_format: ResponseFormatMode = "json_schema"
    site_url: str | None = None
    app_title: str | None = None

    @field_validator("base_url")
    @classmethod
    def strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @classmethod
    def from_env(
        cls,
        *,
        backend: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout_seconds: float | None = None,
        response_format: str | None = None,
    ) -> Self:
        selected_backend = cast(DaemonBackend, backend if backend is not None else os.getenv("MBR_DAEMON_BACKEND", "fake"))
        selected_model = model or os.getenv("MBR_DAEMON_MODEL") or _default_model(selected_backend)
        selected_base_url = base_url or os.getenv("MBR_DAEMON_BASE_URL") or _default_base_url(selected_backend)
        selected_api_key = api_key or _default_api_key(selected_backend)
        selected_timeout = timeout_seconds or _float_env("MBR_DAEMON_TIMEOUT_SECONDS", 30.0)
        selected_response_format = cast(
            ResponseFormatMode,
            response_format or os.getenv("MBR_DAEMON_RESPONSE_FORMAT") or _default_response_format(selected_backend),
        )
        return cls(
            backend=selected_backend,
            model=selected_model,
            base_url=selected_base_url,
            api_key=selected_api_key,
            timeout_seconds=selected_timeout,
            response_format=selected_response_format,
            site_url=os.getenv("MBR_DAEMON_SITE_URL"),
            app_title=os.getenv("MBR_DAEMON_APP_TITLE"),
        )

    def redacted(self) -> dict[str, Any]:
        data = self.model_dump(mode="json")
        data["api_key"] = "***" if self.api_key else None
        return data

    def missing_requirements(self) -> list[str]:
        missing: list[str] = []
        if self.backend == "openai" and not self.api_key:
            missing.append("OPENAI_API_KEY or MBR_DAEMON_API_KEY")
        if self.backend == "openrouter" and not self.api_key:
            missing.append("OPENROUTER_API_KEY")
        if self.backend == "openai-compatible" and not self.api_key:
            missing.append("MBR_DAEMON_API_KEY")
        if self.backend in {"openai-compatible", "local"} and not self.base_url:
            missing.append("MBR_DAEMON_BASE_URL")
        return missing


def _default_base_url(backend: str) -> str:
    if backend == "openrouter":
        return "https://openrouter.ai/api/v1"
    if backend == "openai-compatible":
        return ""
    if backend == "local":
        return "http://localhost:11434/v1"
    return "https://api.openai.com/v1"


def _default_model(backend: str) -> str:
    if backend == "local":
        return "qwen2.5-coder:7b"
    return "gpt-4.1-mini"


def _default_response_format(backend: str) -> ResponseFormatMode:
    if backend == "openai":
        return "json_schema"
    if backend in {"openai-compatible", "openrouter"}:
        return "json_object"
    return "none"


def _default_api_key(backend: str) -> str | None:
    if backend == "openrouter":
        return os.getenv("OPENROUTER_API_KEY")
    if backend == "openai":
        return os.getenv("MBR_DAEMON_API_KEY") or os.getenv("OPENAI_API_KEY")
    if backend == "openai-compatible":
        return os.getenv("MBR_DAEMON_API_KEY")
    return os.getenv("MBR_DAEMON_API_KEY")


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if not raw:
        return default
    return float(raw)
