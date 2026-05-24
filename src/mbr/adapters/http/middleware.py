"""Request-ID and bearer-token middleware for the HTTP adapter."""

from __future__ import annotations

import hmac
import os
from contextvars import ContextVar

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from mbr.adapters.http.errors import ErrorBody, ErrorEnvelope, to_envelope
from mbr.core.ids import new_id

request_id_var: ContextVar[str] = ContextVar("request_id_var", default="req_unset")

HEALTH_PATHS: frozenset[str] = frozenset({"/health"})


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-Id") or new_id("req")
        token = request_id_var.set(request_id)
        try:
            response = await call_next(request)
        except Exception as exc:
            status_code, envelope = to_envelope(exc, request_id)
            response = JSONResponse(status_code=status_code, content=envelope.model_dump(mode="json"))
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-Id"] = request_id
        return response


class BearerTokenMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, allow_insecure: bool = False) -> None:
        super().__init__(app)
        self.allow_insecure = allow_insecure

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path in HEALTH_PATHS:
            return await call_next(request)
        expected = os.environ.get("MBR_HTTP_TOKEN", "")
        if not expected:
            if self.allow_insecure:
                return await call_next(request)
            return self._reject("MBR_HTTP_TOKEN not configured on the server")
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return self._reject("Missing Bearer token")
        presented = header.removeprefix("Bearer ").strip()
        if not hmac.compare_digest(presented, expected):
            return self._reject("Bearer token does not match MBR_HTTP_TOKEN")
        return await call_next(request)

    def _reject(self, message: str) -> JSONResponse:
        envelope = ErrorEnvelope(error=ErrorBody(code="unauthorized", message=message, request_id=request_id_var.get()))
        return JSONResponse(status_code=401, content=envelope.model_dump(mode="json"))
