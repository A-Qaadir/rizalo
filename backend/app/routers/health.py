"""Health and readiness endpoints.

- ``/healthz`` is cheap and always returns 200 if the process is alive.
- ``/readyz`` actually probes Postgres and Redis — it returns 503 if
  either is unreachable, which is what an orchestrator should gate on.
"""

from __future__ import annotations

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.db import engine
from app.redis_client import redis

router = APIRouter(tags=["platform"])


@router.get("/healthz", summary="Liveness")
async def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "rizalo-api"}


@router.get("/readyz", summary="Readiness")
async def readyz() -> JSONResponse:
    checks: dict[str, str] = {}
    code = status.HTTP_200_OK

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception as exc:
        checks["postgres"] = f"error: {type(exc).__name__}"
        code = status.HTTP_503_SERVICE_UNAVAILABLE

    try:
        pong = await redis.ping()
        checks["redis"] = "ok" if pong else "error: no-pong"
        if not pong:
            code = status.HTTP_503_SERVICE_UNAVAILABLE
    except Exception as exc:
        checks["redis"] = f"error: {type(exc).__name__}"
        code = status.HTTP_503_SERVICE_UNAVAILABLE

    return JSONResponse(
        status_code=code,
        content={
            "status": "ready" if code == 200 else "not_ready",
            "checks": checks,
        },
    )
