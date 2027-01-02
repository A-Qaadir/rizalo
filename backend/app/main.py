"""FastAPI app factory for the RIZALO modular monolith."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

import app.models  # noqa: F401 — eagerly register every ORM module
from app.config import get_settings
from app.errors import install_error_handlers
from app.logging import configure_logging, get_logger
from app.middleware import CorrelationIdMiddleware
from app.observability.middleware import MetricsMiddleware
from app.redis_client import redis
from app.routers import (
    ai_settings,
    auth,
    brain,
    health,
    investigations,
    memory,
    observability,
    pipeline,
    release,
    repositories,
    runtime,
    test_proposals,
)

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging()
    settings = get_settings()
    logger.info(
        "api_starting",
        environment=settings.environment,
        autonomy_ceiling=settings.autonomy_ceiling,
    )
    # Dev-only tenant seed: when ENVIRONMENT=local, ensure the dev
    # tenant referenced by the X-Dev-Tenant default (and its mirror in
    # frontend/.env.local.example) exists. Production NEVER touches
    # this — tenants are created by an operator flow (OIDC-gated in
    # ADR-0013 land).
    if settings.environment == "local":
        _ensure_dev_tenant()
    try:
        yield
    finally:
        await redis.aclose()
        logger.info("api_stopped")


def _ensure_dev_tenant() -> None:
    """Idempotent. Creates the default dev tenant + populates its
    AI budget if the rows don't already exist. Never raises on
    conflict — makes a fresh local DB usable without a separate
    'seed' script, which in turn means 'git pull && docker compose
    up && uvicorn' is the complete first-run experience."""
    from uuid import UUID

    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from app.db import SessionLocal
    from app.models.identity import Tenant

    dev_tenant_id = UUID("00000000-0000-0000-0000-000000000001")
    with SessionLocal() as s:
        stmt = pg_insert(Tenant).values(
            id=dev_tenant_id,
            slug="dev",
            display_name="Local Dev Tenant",
        ).on_conflict_do_nothing(index_elements=["id"])
        s.execute(stmt)
        s.commit()
    logger.info("dev_tenant_seeded", tenant_id=str(dev_tenant_id))


def create_app() -> FastAPI:
    app = FastAPI(
        title="RIZALO API",
        version="0.0.1",
        description="Self-Testing and Self-Healing Software Intelligence Platform.",
        lifespan=lifespan,
    )
    app.add_middleware(CorrelationIdMiddleware)
    app.add_middleware(MetricsMiddleware)
    install_error_handlers(app)

    app.include_router(health.router)
    app.include_router(repositories.router)
    app.include_router(runtime.router)
    app.include_router(memory.router)
    app.include_router(release.router)
    app.include_router(auth.router)
    app.include_router(observability.router)
    app.include_router(test_proposals.router)
    app.include_router(ai_settings.router)
    app.include_router(investigations.router)
    app.include_router(brain.router)
    app.include_router(pipeline.router)
    return app


app = create_app()
