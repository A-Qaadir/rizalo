"""Uniform JSON error envelope — matches docs/api/conventions.md.

Any exception that escapes a route handler gets wrapped so clients
never see the raw traceback shape.
"""

from __future__ import annotations

import uuid

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = structlog.get_logger(__name__)


def envelope(
    code: str,
    message: str,
    status: int,
    *,
    correlation_id: str,
    extra_headers: dict[str, str] | None = None,
) -> JSONResponse:
    headers = {"X-Correlation-Id": correlation_id}
    if extra_headers:
        # Caller-supplied headers (Retry-After, X-RateLimit-*, etc.)
        # take precedence over nothing — the envelope only sets
        # X-Correlation-Id, so merge keeps both.
        headers.update(extra_headers)
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code,
                "message": message,
                "correlation_id": correlation_id,
            }
        },
        headers=headers,
    )


def _cid(request: Request) -> str:
    return (
        getattr(request.state, "correlation_id", None)
        or request.headers.get("X-Correlation-Id")
        or uuid.uuid4().hex
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        return envelope(
            code=f"http_{exc.status_code}",
            message=str(exc.detail),
            status=exc.status_code,
            correlation_id=_cid(request),
            # Preserve response headers the route attached to the
            # exception (Retry-After, X-RateLimit-*, WWW-Authenticate,
            # etc.) — the envelope otherwise would drop them.
            extra_headers=dict(exc.headers) if exc.headers else None,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        return envelope(
            code="validation_error",
            message="Request failed validation.",
            status=422,
            correlation_id=_cid(request),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        cid = _cid(request)
        logger.exception("unhandled_exception", correlation_id=cid)
        return envelope(
            code="internal_error",
            message="An unexpected error occurred.",
            status=500,
            correlation_id=cid,
        )
