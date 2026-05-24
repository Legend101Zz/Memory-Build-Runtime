"""HTTP error envelope and exception -> status mapping."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from mbr.core.errors import (
    AdapterUnavailable,
    ConcurrencyFailure,
    NotFound,
    ValidationFailure,
)


class ErrorBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    message: str
    request_id: str


class ErrorEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    error: ErrorBody


def to_envelope(exc: BaseException, request_id: str) -> tuple[int, ErrorEnvelope]:
    """Map an exception to (status_code, envelope)."""

    if isinstance(exc, ValidationFailure):
        return 400, ErrorEnvelope(error=ErrorBody(code="validation_failure", message=str(exc), request_id=request_id))
    if isinstance(exc, NotFound):
        return 404, ErrorEnvelope(error=ErrorBody(code="not_found", message=str(exc), request_id=request_id))
    if isinstance(exc, FileNotFoundError):
        return 404, ErrorEnvelope(error=ErrorBody(code="not_found", message=str(exc), request_id=request_id))
    if isinstance(exc, ConcurrencyFailure):
        return 409, ErrorEnvelope(error=ErrorBody(code="concurrency_failure", message=str(exc), request_id=request_id))
    if isinstance(exc, AdapterUnavailable):
        return 503, ErrorEnvelope(error=ErrorBody(code="adapter_unavailable", message=str(exc), request_id=request_id))
    return 500, ErrorEnvelope(error=ErrorBody(code="internal_error", message=str(exc) or exc.__class__.__name__, request_id=request_id))


def request_validation_envelope(detail: Any, request_id: str) -> ErrorEnvelope:
    return ErrorEnvelope(
        error=ErrorBody(
            code="request_validation",
            message=str(detail),
            request_id=request_id,
        )
    )
