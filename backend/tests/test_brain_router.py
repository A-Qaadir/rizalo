"""Phase 11b — brain router integration tests.

Uses the SERVICE LAYER directly against a temp workspace we set up
ourselves, rather than hitting the network in the router test. The
real clone path is covered by test_brain_clone.py.
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID, uuid4
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.brain.clone import ClonedWorkspace
from app.db import SessionLocal, engine
from app.main import app
from app.models.brain import BrainScan, CodeSymbol
from app.models.identity import Tenant
from app.models.repository import RepoRevision, Repository


@pytest.fixture()
def tenant_and_repo():
    t = uuid4()
    r = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=t, slug=f"b-{t.hex[:6]}", display_name="B"))
        s.commit()
    with SessionLocal() as s:
        s.add(Repository(
            id=r, tenant_id=t,
            slug=f"r-{uuid4().hex[:6]}",
            display_name="brain test repo",
            url="https://example.com/fake.git",  # never actually cloned
            default_branch="main",
            status="registered",
        ))
        s.commit()
    try:
        yield {"tid": t, "rid": r}
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": t})


def _auth(tid: UUID) -> dict:
    return {"X-Dev-Tenant": str(tid)}


@pytest.fixture()
def fake_workspace(tmp_path: Path):
    """Build a tiny workspace that the extractor will yield real
    symbols from. Patch `cloned_workspace` so the service uses this
    dir instead of actually cloning."""
    ws = tmp_path / "repo"
    ws.mkdir()
    (ws / "app").mkdir()
    (ws / "app" / "__init__.py").write_text("", encoding="utf-8")
    (ws / "app" / "auth.py").write_text(
        '"""Auth module."""\n'
        "\n"
        "from typing import Optional\n"
        "\n"
        "class LoginService:\n"
        '    """Handles login."""\n'
        "    def authenticate(self, u: str, p: str) -> bool:\n"
        "        return False\n"
        "\n"
        "def hash_password(p: str) -> str:\n"
        '    """SHA-256 of the password."""\n'
        "    return p\n",
        encoding="utf-8",
    )
    yield ws


@pytest.fixture()
def patched_clone(fake_workspace: Path):
    from contextlib import contextmanager

    @contextmanager
    def _fake_clone(*, url, branch, commit_sha, parent_dir, **_):
        yield ClonedWorkspace(
            path=fake_workspace,
            commit_sha=commit_sha or "a" * 40,
            branch=branch or "main",
        )

    with patch("app.brain.service.cloned_workspace", _fake_clone):
        yield


# ---- scan + read-back ----


def test_scan_then_list_symbols(tenant_and_repo, patched_clone) -> None:
    client = TestClient(app)
    ids = tenant_and_repo
    sha = "deadbeefcafe" * 3 + "beef"  # 40 hex chars

    r = client.post(
        f"/repositories/{ids['rid']}/revisions/{sha}/brain/scan",
        headers=_auth(ids["tid"]),
    )
    assert r.status_code == 200, r.text
    scan = r.json()
    assert scan["status"] == "ok"
    assert scan["symbol_count"] >= 4  # class, method, function, import, module
    scan_id = scan["id"]

    # Read back symbols.
    r = client.get(
        f"/repositories/{ids['rid']}/brain/scans/{scan_id}/symbols",
        headers=_auth(ids["tid"]),
    )
    assert r.status_code == 200
    names = {s["qualified_name"] for s in r.json()["symbols"]}
    assert "app.auth.LoginService" in names
    assert "app.auth.LoginService.authenticate" in names
    assert "app.auth.hash_password" in names
    assert "typing.Optional" in names


def test_scan_is_idempotent(tenant_and_repo, patched_clone) -> None:
    """Re-scanning the same revision returns the existing scan, NOT
    a new one."""
    client = TestClient(app)
    ids = tenant_and_repo
    sha = "1" * 40

    r1 = client.post(
        f"/repositories/{ids['rid']}/revisions/{sha}/brain/scan",
        headers=_auth(ids["tid"]),
    )
    r2 = client.post(
        f"/repositories/{ids['rid']}/revisions/{sha}/brain/scan",
        headers=_auth(ids["tid"]),
    )
    assert r1.json()["id"] == r2.json()["id"]
    # Database-level check: exactly one scan + one set of symbols.
    with SessionLocal() as s:
        scans = list(
            s.execute(
                text("SELECT id FROM brain_scans WHERE repository_id = :r"),
                {"r": ids["rid"]},
            )
        )
    assert len(scans) == 1


def test_latest_scan_endpoint_returns_counts_by_kind(
    tenant_and_repo, patched_clone,
) -> None:
    client = TestClient(app)
    ids = tenant_and_repo
    sha = "2" * 40
    client.post(
        f"/repositories/{ids['rid']}/revisions/{sha}/brain/scan",
        headers=_auth(ids["tid"]),
    )
    r = client.get(
        f"/repositories/{ids['rid']}/brain/scans/latest",
        headers=_auth(ids["tid"]),
    )
    assert r.status_code == 200
    body = r.json()
    assert body is not None
    assert body["scan"]["status"] == "ok"
    kinds = body["counts_by_kind"]
    assert kinds.get("class", 0) >= 1
    assert kinds.get("method", 0) >= 1
    assert kinds.get("function", 0) >= 1
    assert kinds.get("import", 0) >= 1


def test_latest_scan_is_null_when_no_scan_yet(tenant_and_repo) -> None:
    client = TestClient(app)
    ids = tenant_and_repo
    r = client.get(
        f"/repositories/{ids['rid']}/brain/scans/latest",
        headers=_auth(ids["tid"]),
    )
    assert r.status_code == 200
    assert r.json() is None


def test_cross_tenant_scan_returns_404(tenant_and_repo, patched_clone) -> None:
    client = TestClient(app)
    ids = tenant_and_repo
    other = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=other, slug=f"o-{other.hex[:6]}", display_name="o"))
        s.commit()
    try:
        r = client.post(
            f"/repositories/{ids['rid']}/revisions/{'3' * 40}/brain/scan",
            headers=_auth(other),
        )
        assert r.status_code == 404
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": other})


def test_scan_records_error_row_on_url_rejected(tenant_and_repo) -> None:
    """Happy-case fixture uses a fake https://example.com/fake.git which
    validates OK but would fail to actually clone. Here we patch
    the service to simulate a URLRejected from a bad URL and verify
    the row is persisted with status=error (NOT a 500)."""
    client = TestClient(app)
    ids = tenant_and_repo

    from app.brain.clone import URLRejected
    from contextlib import contextmanager

    @contextmanager
    def _reject(*_a, **_k):
        raise URLRejected("test: URL was rejected")
        yield  # pragma: no cover

    with patch("app.brain.service.cloned_workspace", _reject):
        r = client.post(
            f"/repositories/{ids['rid']}/revisions/{'4' * 40}/brain/scan",
            headers=_auth(ids["tid"]),
        )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "error"
    assert "rejected" in (body["error"] or "").lower()
    assert body["symbol_count"] == 0
