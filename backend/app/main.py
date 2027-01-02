"""FastAPI app factory for the RIZALO modular monolith."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import get_settings
from app.errors import install_error_handlers
from app.logging import configure_logging, get_logger
from app.middleware import CorrelationIdMiddleware
from app.observability.middleware import MetricsMiddleware
from app.redis_client import redis
from app.routers import (
    ai_settings,
    auth,
    health,
    memory,
    observability,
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
    try:
        yield
    finally:
        await redis.aclose()
        logger.info("api_stopped")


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
    return app


app = create_app()
