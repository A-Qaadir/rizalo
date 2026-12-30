"""Correlation-id middleware.

Every inbound request is tagged with a ULID-like id, surfaced back to
the client in ``X-Correlation-Id`` and bound into the structlog
contextvars so every log line for that request carries it.
"""

from __future__ import annotations

import uuid

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

HEADER = "X-Correlation-Id"


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        cid = request.headers.get(HEADER) or uuid.uuid4().hex
        request.state.correlation_id = cid
        structlog.contextvars.bind_contextvars(correlation_id=cid)
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.unbind_contextvars("correlation_id")
        response.headers[HEADER] = cid
        return response
