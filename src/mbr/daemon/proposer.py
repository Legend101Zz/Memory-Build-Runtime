"""Patch proposer provider boundary."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from mbr.core.errors import AdapterUnavailable, ProviderConfigurationError, ProviderResponseError, ProviderTransportError, ValidationFailure
from mbr.core.ids import new_id, slugify
from mbr.core.jsonio import append_jsonl, atomic_write_json
from mbr.core.time import now_iso
from mbr.daemon.config import SUPPORTED_BACKENDS, DaemonConfig
from mbr.daemon.decision_policy import classify_event
from mbr.daemon.extractor import Extractor
from mbr.daemon.linker import Linker
from mbr.daemon.prompts import PATCH_PROPOSER_SYSTEM
from mbr.daemon.router import EventRouter
from mbr.evidence.models import EvidenceEvent
from mbr.runtime.models import ClaimSummary
from mbr.source.models import (
    ArtifactDraft,
    ArtifactOp,
    ArtifactPatch,
    Claim,
    ClaimStatus,
    CreateArtifactOp,
    RejectAsNoiseOp,
    SupersedeClaimOp,
    UpdateClaimOp,
)

JsonObject = dict[str, Any]


class ProviderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str
    headers: dict[str, str] = Field(default_factory=dict)
    payload: JsonObject
    timeout_seconds: float
    provider_name: str


Transport = Callable[[ProviderRequest], JsonObject]
PatchValidator = Callable[[ArtifactPatch], list[Any]]


class PatchProposer(Protocol):
    def propose(
        self,
        event: EvidenceEvent,
        current_build_id: str,
        existing_claims: list[ClaimSummary],
        feedback: list[JsonObject] | None = None,
    ) -> ArtifactPatch:
        """Return a validated local ArtifactPatch model, not raw text."""


class FakePatchProposer:
    """Deterministic proposer used by tests and local dogfood."""

    def __init__(self) -> None:
        self.router = EventRouter()
        self.extractor = Extractor()
        self.linker = Linker()

    def propose(
        self,
        event: EvidenceEvent,
        current_build_id: str,
        existing_claims: list[ClaimSummary],
        feedback: list[JsonObject] | None = None,
    ) -> ArtifactPatch:
        scoped = not event.scope.is_global()
        decision = classify_event(event.content, existing_claims, scoped=scoped)
        ops: list[ArtifactOp]
        if decision == "noise":
            ops = [RejectAsNoiseOp(kind="reject_as_noise", event_id=event.id, reason="low information acknowledgement")]
            target = "NOISE"
        elif decision == "reinforcement":
            existing = existing_claims[0]
            confidence = min(1.0, existing.confidence + 0.05)
            ops = [
                UpdateClaimOp(
                    kind="update_claim",
                    artifact_id=existing.artifact_id,
                    claim_id=existing.claim_id,
                    updates={"confidence": confidence, "metadata": {"reinforced_by": event.id}},
                )
            ]
            target = existing.artifact_id
        elif decision == "supersede" and existing_claims:
            old = existing_claims[0]
            new_claim = self._claim_for_event(event, "current")
            ops = [
                SupersedeClaimOp(
                    kind="supersede_claim",
                    artifact_id=old.artifact_id,
                    old_claim_id=old.claim_id,
                    new_claim=new_claim,
                )
            ]
            target = old.artifact_id
        elif decision == "scoped_change":
            scoped_claim = self._claim_for_event(event, "current")
            entity_id = self.linker.entity_for_event(event)
            target = self.linker.artifact_for_entity(entity_id)
            ops = [
                CreateArtifactOp(
                    kind="create_artifact",
                    artifact=ArtifactDraft(
                        artifact_id=target,
                        kind="project" if event.scope.project_id else "task",
                        title=target.replace("-", " ").title(),
                        entity_refs=[entity_id],
                        last_modified=now_iso(),
                        claims=[scoped_claim],
                    ),
                )
            ]
        else:
            status: ClaimStatus = "current" if "prefers" in event.content.lower() else "tentative"
            novel_claim = self._claim_for_event(event, status)
            entity_id = self.linker.entity_for_event(event)
            target = self.linker.artifact_for_entity(entity_id)
            ops = [
                CreateArtifactOp(
                    kind="create_artifact",
                    artifact=ArtifactDraft(
                        artifact_id=target,
                        kind="entity",
                        title=target.replace("-", " ").title(),
                        entity_refs=[entity_id],
                        last_modified=now_iso(),
                        claims=[novel_claim],
                    ),
                )
            ]
        return ArtifactPatch(
            patch_id=new_id("patch"),
            parent_build_id=current_build_id,
            target_artifact_id=target,
            ops=ops,
            evidence_ids=[event.id],
            rationale=f"fake deterministic decision policy: {decision}",
            proposed_by="fake-proposer",
            proposed_at=now_iso(),
        )

    def _claim_for_event(self, event: EvidenceEvent, status: ClaimStatus) -> Claim:
        candidate = self.extractor.extract(event)[0]
        text = candidate.text
        requires_verification = event.kind in {"file_diff", "test_result", "command_output"}
        return Claim(
            id=new_id("claim"),
            status=status,
            confidence=0.82 if status == "current" else 0.55,
            text=text,
            predicate=candidate.predicate,
            object=candidate.object,
            evidence=[event.id],
            section="observations",
            asserted_at=now_iso(),
            valid_from=event.observed_at,
            scope=event.scope,
            requires_verification=requires_verification,
            verification_hint="derived from code or tool evidence" if requires_verification else None,
        )


class OpenAICompatibleProposer:
    """Patch proposer for OpenAI-compatible chat-completions endpoints."""

    def __init__(
        self,
        *,
        model: str = "gpt-4.1-mini",
        base_url: str = "https://api.openai.com/v1",
        api_key: str | None = None,
        timeout_seconds: float = 30.0,
        response_format: str = "json_object",
        provider_name: str = "openai-compatible",
        extra_headers: dict[str, str] | None = None,
        transport: Transport | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.response_format = response_format
        self.provider_name = provider_name
        self.extra_headers = extra_headers or {}
        self._transport = transport

    def propose(
        self,
        event: EvidenceEvent,
        current_build_id: str,
        existing_claims: list[ClaimSummary],
        feedback: list[JsonObject] | None = None,
    ) -> ArtifactPatch:
        response = self._post_json(self._request_payload(event, current_build_id, existing_claims, feedback or []))
        content = _extract_message_content(response)
        patch = _parse_patch(content)
        if patch.parent_build_id != current_build_id:
            raise ValidationFailure(f"Provider returned patch for {patch.parent_build_id}, expected {current_build_id}")
        if event.id not in patch.evidence_ids:
            raise ValidationFailure(f"Provider patch did not cite triggering evidence event {event.id}")
        return patch

    def _request_payload(
        self,
        event: EvidenceEvent,
        current_build_id: str,
        existing_claims: list[ClaimSummary],
        feedback: list[JsonObject],
    ) -> JsonObject:
        task = {
            "instructions": [
                "Return exactly one ArtifactPatch JSON object.",
                "Use the supplied current_build_id as parent_build_id.",
                "Every durable claim and link must cite the triggering event id as evidence.",
                "Use reject_as_noise when the event contains no durable memory.",
                "Do not include markdown, prose, code fences, or unsupported fields.",
            ],
            "current_build_id": current_build_id,
            "event": event.model_dump(mode="json"),
            "existing_claims": [claim.model_dump(mode="json") for claim in existing_claims],
            "artifact_patch_schema": ArtifactPatch.model_json_schema(),
            "previous_validation_errors": feedback,
        }
        payload: JsonObject = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": PATCH_PROPOSER_SYSTEM},
                {"role": "user", "content": json.dumps(task, sort_keys=True)},
            ],
            "temperature": 0,
        }
        if self.response_format == "json_schema":
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "artifact_patch",
                    "strict": True,
                    "schema": ArtifactPatch.model_json_schema(),
                },
            }
        elif self.response_format == "json_object":
            payload["response_format"] = {"type": "json_object"}
        return payload

    def _post_json(self, payload: JsonObject) -> JsonObject:
        endpoint = f"{self.base_url}/chat/completions"
        headers = self._headers()
        request_info = ProviderRequest(
            url=endpoint,
            headers=headers,
            payload=payload,
            timeout_seconds=self.timeout_seconds,
            provider_name=self.provider_name,
        )
        if self._transport is not None:
            return self._transport(request_info)
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise ProviderTransportError(f"{self.provider_name} proposer request failed: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise ProviderResponseError(f"{self.provider_name} proposer returned invalid JSON") from exc

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", **self.extra_headers}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers


class OpenAIStructuredOutputProposer(OpenAICompatibleProposer):
    """OpenAI structured-output proposer using the chat completions JSON schema mode."""

    def __init__(
        self,
        *,
        model: str = "gpt-4.1-mini",
        api_key: str | None = None,
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 30.0,
        transport: Transport | None = None,
    ) -> None:
        if not api_key and transport is None:
            raise ProviderConfigurationError("Set OPENAI_API_KEY or MBR_DAEMON_API_KEY before using the OpenAI proposer")
        super().__init__(
            model=model,
            base_url=base_url,
            api_key=api_key,
            timeout_seconds=timeout_seconds,
            response_format="json_schema",
            provider_name="openai",
            transport=transport,
        )


class OpenRouterProposer(OpenAICompatibleProposer):
    """OpenRouter proposer with first-class env config and optional attribution headers."""

    def __init__(
        self,
        *,
        model: str = "gpt-4.1-mini",
        api_key: str | None = None,
        base_url: str = "https://openrouter.ai/api/v1",
        timeout_seconds: float = 30.0,
        response_format: str = "json_object",
        site_url: str | None = None,
        app_title: str | None = None,
        transport: Transport | None = None,
    ) -> None:
        if not api_key and transport is None:
            raise ProviderConfigurationError("Set OPENROUTER_API_KEY before using the OpenRouter proposer")
        headers: dict[str, str] = {}
        if site_url:
            headers["HTTP-Referer"] = site_url
        if app_title:
            headers["X-Title"] = app_title
        super().__init__(
            model=model,
            base_url=base_url,
            api_key=api_key,
            timeout_seconds=timeout_seconds,
            response_format=response_format,
            provider_name="openrouter",
            extra_headers=headers,
            transport=transport,
        )


class LocalOpenAICompatibleProposer(OpenAICompatibleProposer):
    """Local model proposer for OpenAI-compatible servers such as Ollama or llama.cpp."""

    def __init__(
        self,
        *,
        model: str = "qwen2.5-coder:7b",
        base_url: str = "http://localhost:11434/v1",
        api_key: str | None = None,
        timeout_seconds: float = 30.0,
        response_format: str = "none",
        transport: Transport | None = None,
    ) -> None:
        super().__init__(
            model=model,
            base_url=base_url,
            api_key=api_key,
            timeout_seconds=timeout_seconds,
            response_format=response_format,
            provider_name="local-openai-compatible",
            transport=transport,
        )


class AnthropicToolUseProposer:
    """Anthropic/generic tool-output boundary; optional live implementation."""

    def propose(
        self,
        event: EvidenceEvent,
        current_build_id: str,
        existing_claims: list[ClaimSummary],
        feedback: list[JsonObject] | None = None,
    ) -> ArtifactPatch:
        raise AdapterUnavailable("Anthropic tool-use proposer is not implemented yet; use fake, openai, openrouter, openai-compatible, or local backends")


def build_proposer(config: DaemonConfig | None = None) -> PatchProposer:
    """Build a proposer from daemon config without coupling core code to a provider."""

    config = config or DaemonConfig.from_env()
    missing = config.missing_requirements()
    if missing and config.backend != "fake":
        raise ProviderConfigurationError(f"Missing daemon provider configuration: {', '.join(missing)}")
    if config.backend == "fake":
        return FakePatchProposer()
    if config.backend == "openai":
        return OpenAIStructuredOutputProposer(
            model=config.model,
            api_key=config.api_key,
            base_url=config.base_url,
            timeout_seconds=config.timeout_seconds,
        )
    if config.backend == "openrouter":
        return OpenRouterProposer(
            model=config.model,
            api_key=config.api_key,
            base_url=config.base_url,
            timeout_seconds=config.timeout_seconds,
            response_format=config.response_format,
            site_url=config.site_url,
            app_title=config.app_title,
        )
    if config.backend == "openai-compatible":
        return OpenAICompatibleProposer(
            model=config.model,
            api_key=config.api_key,
            base_url=config.base_url,
            timeout_seconds=config.timeout_seconds,
            response_format=config.response_format,
        )
    if config.backend == "local":
        return LocalOpenAICompatibleProposer(
            model=config.model,
            api_key=config.api_key,
            base_url=config.base_url,
            timeout_seconds=config.timeout_seconds,
            response_format=config.response_format,
        )
    raise AdapterUnavailable(f"Unsupported daemon backend: {config.backend}")


def propose_with_validation(
    *,
    proposer: PatchProposer,
    event: EvidenceEvent,
    current_build_id: str,
    existing_claims: list[ClaimSummary],
    validate_patch: PatchValidator,
    root: str | Path,
    max_retries: int = 2,
) -> ArtifactPatch:
    """Propose a patch, dry-run validate it, and feed validation errors back once bounded."""

    feedback: list[JsonObject] = []
    failures: list[JsonObject] = []
    attempts = max(1, max_retries + 1)
    for attempt in range(1, attempts + 1):
        try:
            patch = proposer.propose(event, current_build_id, existing_claims, feedback=feedback)
            validate_patch(patch)
            return patch
        except (ValidationFailure, ValidationError, ProviderResponseError, ProviderTransportError, ProviderConfigurationError) as exc:
            error = {
                "attempt": attempt,
                "error_type": exc.__class__.__name__,
                "message": str(exc),
            }
            failures.append(error)
            feedback = [
                {
                    "attempt": attempt,
                    "error_type": error["error_type"],
                    "message": error["message"],
                    "repair_instructions": [
                        "Return a complete ArtifactPatch JSON object only.",
                        "Use the current parent_build_id.",
                        "Cite the triggering evidence id in patch.evidence_ids and every durable claim/link.",
                        "Use only supported ArtifactOps and existing artifact/claim ids for update operations.",
                    ],
                }
            ]
    _persist_failed_proposal(root, event.id, current_build_id, proposer.__class__.__name__, failures)
    last = failures[-1]
    raise ValidationFailure(f"provider proposal failed after {attempts} attempts: {last['error_type']}: {last['message']}")


def supported_backend_matrix() -> dict[str, dict[str, str]]:
    return SUPPORTED_BACKENDS


def _persist_failed_proposal(
    root: str | Path,
    event_id: str,
    current_build_id: str,
    proposer_name: str,
    failures: list[JsonObject],
) -> None:
    root_path = Path(root)
    failed_id = new_id("failed_proposal")
    record = {
        "id": failed_id,
        "event_id": event_id,
        "current_build_id": current_build_id,
        "proposer": proposer_name,
        "failed_at": now_iso(),
        "failures": failures,
    }
    append_jsonl(root_path / "daemon" / "failed-proposals.jsonl", record)
    atomic_write_json(root_path / "daemon" / "failed-proposals" / f"{slugify(failed_id)}.json", record)


def _extract_message_content(response: JsonObject) -> str:
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices:
        raise AdapterUnavailable("Provider response did not include choices")
    first = choices[0]
    if not isinstance(first, dict):
        raise AdapterUnavailable("Provider choice was not an object")
    message = first.get("message")
    if not isinstance(message, dict):
        raise AdapterUnavailable("Provider choice did not include message")
    tool_calls = message.get("tool_calls")
    if isinstance(tool_calls, list) and tool_calls:
        function = tool_calls[0].get("function") if isinstance(tool_calls[0], dict) else None
        arguments = function.get("arguments") if isinstance(function, dict) else None
        if isinstance(arguments, str):
            return arguments
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [part.get("text", "") for part in content if isinstance(part, dict)]
        text = "".join(part for part in parts if isinstance(part, str)).strip()
        if text:
            return text
    raise AdapterUnavailable("Provider response did not include JSON content")


def _parse_patch(content: str) -> ArtifactPatch:
    raw = _strip_code_fence(content.strip())
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValidationFailure(f"Provider did not return valid ArtifactPatch JSON: {exc}") from exc
    if isinstance(payload, dict) and "patch" in payload and isinstance(payload["patch"], dict):
        payload = payload["patch"]
    try:
        return ArtifactPatch.model_validate(payload)
    except ValidationError as exc:
        raise ValidationFailure(f"Provider ArtifactPatch failed local validation: {exc}") from exc


def _strip_code_fence(content: str) -> str:
    if not content.startswith("```"):
        return content
    lines = content.splitlines()
    if len(lines) >= 3 and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()
    return content
