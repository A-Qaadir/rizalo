"""Pytest fixtures — real Postgres + Redis, per Definition of Done #7.

The tests assume the docker-compose stack is up (see `docker compose up db redis`).
If DATABASE_URL/REDIS_URL are not set they default to the compose-local DSNs.
"""

from __future__ import annotations

import os

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://rizalo:rizalo@localhost:5432/rizalo",
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("ENVIRONMENT", "local")

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(create_app())
