"""Repository module tests.

- Unit: URL / slug validation (no DB, no network).
- Integration: full register → clone → list-tree against a real (tiny)
  public Git repository; marked ``net`` and skipped if the host is
  unreachable or git is missing.
- Integration: cross-tenant access returns 404, not 403.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import tempfile
from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.main import create_app
from app.models.identity import Tenant
from app.repositories.service import (
    RepositoryError,
    RepositoryService,
)
from app.repositories.storage import RepositoryStorage

# A tiny, long-lived GitHub repo whose checkout is a handful of files.
# Marked public and with a stable "main" branch; chosen for speed.
_PUBLIC_TINY_REPO = "https://github.com/octocat/Hello-World.git"


def _git_available() -> bool:
    return shutil.which("git") is not None


def _can_reach_github() -> bool:
    try:
        with socket.create_connection(("github.com", 443), timeout=3):
            return True
    except OSError:
        return False


# ---- fixtures ----


@pytest.fixture()
def tmp_storage() -> Iterator[RepositoryStorage]:
    with tempfile.TemporaryDirectory(prefix="rizalo-repo-") as d:
        yield RepositoryStorage(d)


@pytest.fixture()
def tenant_id() -> Iterator[UUID]:
    """Create a fresh tenant row, yield its id, then delete it (cascades)."""
    tid = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug=f"t-{tid.hex[:8]}", display_name="test tenant"))
        s.commit()
    try:
        yield tid
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tid})


# ---- unit tests (no DB, no network) ----


def test_register_rejects_bad_slug(tenant_id: UUID, tmp_storage: RepositoryStorage) -> None:
    with SessionLocal() as s:
        svc = RepositoryService(s, tmp_storage)
        with pytest.raises(RepositoryError, match="slug"):
            svc.register(
                tenant_id=tenant_id,
                slug="Bad Slug!",
                display_name="x",
                url="https://github.com/octocat/Hello-World.git",
            )


def test_register_rejects_non_allowlisted_host(
    tenant_id: UUID, tmp_storage: RepositoryStorage
) -> None:
    with SessionLocal() as s:
        svc = RepositoryService(s, tmp_storage)
        with pytest.raises(RepositoryError, match="host"):
            svc.register(
                tenant_id=tenant_id,
                slug="hello-world",
                display_name="x",
                url="https://example.com/evil.git",
            )


def test_register_rejects_plain_http(
    tenant_id: UUID, tmp_storage: RepositoryStorage
) -> None:
    """Plain http opens a MITM window at clone time; HTTPS only."""
    with SessionLocal() as s:
        svc = RepositoryService(s, tmp_storage)
        with pytest.raises(RepositoryError, match="scheme"):
            svc.register(
                tenant_id=tenant_id,
                slug="hello-world",
                display_name="x",
                url="http://github.com/octocat/Hello-World.git",
            )


def test_register_rejects_credentials_in_url(
    tenant_id: UUID, tmp_storage: RepositoryStorage
) -> None:
    with SessionLocal() as s:
        svc = RepositoryService(s, tmp_storage)
        with pytest.raises(RepositoryError, match="credentials"):
            svc.register(
                tenant_id=tenant_id,
                slug="hello-world",
                display_name="x",
                url="https://user:pass@github.com/octocat/Hello-World.git",
            )


# ---- integration against real git + real github ----


@pytest.mark.skipif(not _git_available(), reason="git not on PATH")
@pytest.mark.skipif(not _can_reach_github(), reason="github.com unreachable from this host")
def test_full_register_clone_and_tree(
    tenant_id: UUID, tmp_storage: RepositoryStorage
) -> None:
    with SessionLocal() as s:
        svc = RepositoryService(s, tmp_storage, clone_timeout_seconds=90)
        repo = svc.register(
            tenant_id=tenant_id,
            slug="hello-world",
            display_name="Hello World",
            url=_PUBLIC_TINY_REPO,
        )
        assert repo.status == "registered"

        result = svc.clone_latest(repo, branch="master")
        assert len(result.commit_sha) == 40
        assert result.path.is_dir()
        assert (result.path / "README").exists() or (result.path / "README.md").exists()

        # Revision recorded, repo status updated.
        s.refresh(repo)
        assert repo.status == "cloned"
        assert len(repo.revisions) == 1

        # Tree listing — contains at least the README, excludes .git.
        entries = svc.list_tree(repo, repo.revisions[0])
        assert any("README" in e for e in entries)
        assert not any(e.startswith(".git") for e in entries)


# ---- integration against FastAPI, tenant isolation ----


@pytest.fixture()
def client() -> Iterator[TestClient]:
    os.environ["REPO_STORAGE_DIR"] = tempfile.mkdtemp(prefix="rizalo-api-")
    # settings is lru_cached — clear so the new env var is picked up.
    from app.config import get_settings

    get_settings.cache_clear()
    # Plain TestClient (no `with`) skips lifespan — avoids the Windows
    # proactor "Event loop is closed" fire during redis.aclose() on teardown.
    yield TestClient(create_app())
    shutil.rmtree(os.environ["REPO_STORAGE_DIR"], ignore_errors=True)
    get_settings.cache_clear()


def _bootstrap_tenant(slug: str) -> UUID:
    tid = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug=slug, display_name=slug))
        s.commit()
    return tid


def _delete_tenant(tid: UUID) -> None:
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": tid})


def test_cross_tenant_access_is_404_not_403(client: TestClient) -> None:
    alice = _bootstrap_tenant(f"alice-{uuid4().hex[:6]}")
    bob = _bootstrap_tenant(f"bob-{uuid4().hex[:6]}")
    try:
        r = client.post(
            "/repositories",
            json={
                "slug": "shared-slug",
                "display_name": "alice's repo",
                "url": "https://github.com/octocat/Hello-World.git",
            },
            headers={"X-Dev-Tenant": str(alice)},
        )
        assert r.status_code == 201, r.text
        repo_id = r.json()["id"]

        # Bob tries to read Alice's repo by its id.
        r = client.get(
            f"/repositories/{repo_id}/tree",
            headers={"X-Dev-Tenant": str(bob)},
        )
        assert r.status_code == 404, r.text
        body = r.json()
        assert body["error"]["code"] == "http_404"
    finally:
        _delete_tenant(alice)
        _delete_tenant(bob)


def test_register_endpoint_validates_url(client: TestClient) -> None:
    tid = _bootstrap_tenant(f"val-{uuid4().hex[:6]}")
    try:
        r = client.post(
            "/repositories",
            json={
                "slug": "bad-host",
                "display_name": "x",
                "url": "https://example.com/not-allowlisted.git",
            },
            headers={"X-Dev-Tenant": str(tid)},
        )
        assert r.status_code == 400, r.text
        assert "host" in r.json()["error"]["message"]
    finally:
        _delete_tenant(tid)
