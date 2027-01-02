"""Phase 11e — clone-run-investigate pipeline tests.

The clone layer and sandbox are both mocked: running the real
pytest-in-docker end-to-end is a slower integration test already
covered by test_brain_clone.py (clone) and test_sandbox_hardening.py
(sandbox). This file proves the ORCHESTRATION — clone → runner →
investigate → persist — and the router contract.
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.brain.clone import ClonedWorkspace, URLRejected
from app.db import SessionLocal, engine
from app.main import app
from app.models.identity import Tenant
from app.models.repository import RepoRevision, Repository
from app.models.testing import Investigation, TestResult, TestRun


@pytest.fixture()
def tenant_and_repo():
    t = uuid4()
    r = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=t, slug=f"pl-{t.hex[:6]}", display_name="P"))
        s.commit()
    with SessionLocal() as s:
        s.add(Repository(
            id=r, tenant_id=t,
            slug=f"r-{uuid4().hex[:6]}",
            display_name="pipeline repo",
            url="https://example.com/fake.git",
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


@contextmanager
def _ok_clone(tmp_path: Path, sha: str):
    """Yields a workspace at tmp_path; used by the pipeline's
    cloned_workspace() call via patch."""
    yield ClonedWorkspace(path=tmp_path, commit_sha=sha, branch="main")


def _fake_run_pytest_one_failure(run_id_holder: list[UUID]):
    """Returns a callable that matches TestRunService.run_pytest's
    signature. Creates a TestRun with 1 failing + 1 passing result
    and returns the run id."""
    def _fake(*, repository, revision, workspace_path, test_path, walltime_seconds):
        with SessionLocal() as s:
            run = TestRun(
                tenant_id=repository.tenant_id,
                repository_id=repository.id,
                revision_id=revision.id,
                command="pytest tests",
                status="failed",
                duration_seconds=0.5,
                total=2, passed=1, failed=1, errored=0, skipped=0,
            )
            s.add(run); s.commit(); s.refresh(run)
            s.add(TestResult(
                tenant_id=repository.tenant_id,
                test_run_id=run.id,
                classname="tests.test_auth",
                name="test_ok",
                file="tests/test_auth.py", line=10,
                outcome="passed", duration_seconds=0.1,
            ))
            s.add(TestResult(
                tenant_id=repository.tenant_id,
                test_run_id=run.id,
                classname="tests.test_auth",
                name="test_login_rejects_empty",
                file="tests/test_auth.py", line=42,
                outcome="failed", duration_seconds=0.2,
                message="AssertionError: expected ValueError",
                traceback=(
                    "Traceback (most recent call last):\n"
                    "  File \"tests/test_auth.py\", line 42, in "
                    "test_login_rejects_empty\n"
                    "    assert result is not None\n"
                    "  File \"app/auth/login.py\", line 17, in login\n"
                    "    return None\n"
                    "AssertionError\n"
                ),
            ))
            s.commit()
            run_id_holder.append(run.id)
            return run.id
    return _fake


# ---- pipeline service orchestration -------------------------------


def test_pipeline_creates_investigation_for_each_failure(
    tenant_and_repo, tmp_path: Path,
) -> None:
    """Happy orchestration: clone mocked, runner mocked with one
    failing test; the pipeline should create one Investigation with
    at least one Hypothesis."""
    client = TestClient(app)
    ids = tenant_and_repo
    sha = "a" * 40

    run_id_holder: list[UUID] = []

    with patch(
        "app.pipeline.run_and_investigate.cloned_workspace",
        lambda **kw: _ok_clone(tmp_path, sha),
    ), patch(
        "app.pipeline.run_and_investigate.TestRunService",
    ) as mock_service_cls:
        mock_service = mock_service_cls.return_value
        mock_service.run_pytest = _fake_run_pytest_one_failure(run_id_holder)

        r = client.post(
            f"/repositories/{ids['rid']}/revisions/{sha}/test-runs",
            headers=_auth(ids["tid"]),
            json={"test_path": "tests"},
        )

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 2
    assert body["passed"] == 1
    assert body["failed"] == 1
    assert len(body["investigation_ids"]) == 1

    # Investigation + at least one hypothesis persisted.
    inv_id = UUID(body["investigation_ids"][0])
    with SessionLocal() as s:
        inv = s.get(Investigation, inv_id)
        assert inv is not None
        assert inv.source == "heuristic"
        assert len(inv.hypotheses) >= 1
        top = inv.hypotheses[0]
        assert top.summary  # not empty


def test_pipeline_no_investigation_for_all_passing(
    tenant_and_repo, tmp_path: Path,
) -> None:
    """If pytest returns all-green, NO investigations are created."""
    client = TestClient(app)
    ids = tenant_and_repo
    sha = "b" * 40

    def _all_passing(*, repository, revision, workspace_path, test_path, walltime_seconds):
        with SessionLocal() as s:
            run = TestRun(
                tenant_id=repository.tenant_id,
                repository_id=repository.id,
                revision_id=revision.id,
                command="pytest tests",
                status="ok",
                duration_seconds=0.3,
                total=3, passed=3, failed=0, errored=0, skipped=0,
            )
            s.add(run); s.commit(); s.refresh(run)
            return run.id

    with patch(
        "app.pipeline.run_and_investigate.cloned_workspace",
        lambda **kw: _ok_clone(tmp_path, sha),
    ), patch(
        "app.pipeline.run_and_investigate.TestRunService",
    ) as mock_service_cls:
        mock_service_cls.return_value.run_pytest = _all_passing
        r = client.post(
            f"/repositories/{ids['rid']}/revisions/{sha}/test-runs",
            headers=_auth(ids["tid"]),
            json={"test_path": "tests"},
        )
    assert r.status_code == 200
    body = r.json()
    assert body["failed"] == 0
    assert body["investigation_ids"] == []


def test_pipeline_idempotent_per_test_result(
    tenant_and_repo, tmp_path: Path,
) -> None:
    """A second call on the same failing TestResult does NOT create a
    second investigation. (In practice test runs create fresh TestResult
    rows per run, so this guards the service-layer safety net.)"""
    client = TestClient(app)
    ids = tenant_and_repo
    sha = "c" * 40

    # Call twice; mock returns the SAME TestRun both times
    run_id_holder: list[UUID] = []
    fake_runner = _fake_run_pytest_one_failure(run_id_holder)
    _first_run_id: UUID | None = None

    def _reuse_run(*, repository, revision, workspace_path, test_path, walltime_seconds):
        nonlocal _first_run_id
        if _first_run_id is None:
            _first_run_id = fake_runner(
                repository=repository, revision=revision,
                workspace_path=workspace_path,
                test_path=test_path, walltime_seconds=walltime_seconds,
            )
        return _first_run_id

    with patch(
        "app.pipeline.run_and_investigate.cloned_workspace",
        lambda **kw: _ok_clone(tmp_path, sha),
    ), patch(
        "app.pipeline.run_and_investigate.TestRunService",
    ) as mock_service_cls:
        mock_service_cls.return_value.run_pytest = _reuse_run
        r1 = client.post(
            f"/repositories/{ids['rid']}/revisions/{sha}/test-runs",
            headers=_auth(ids["tid"]),
            json={"test_path": "tests"},
        )
        r2 = client.post(
            f"/repositories/{ids['rid']}/revisions/{sha}/test-runs",
            headers=_auth(ids["tid"]),
            json={"test_path": "tests"},
        )
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["investigation_ids"] == r2.json()["investigation_ids"]


def test_pipeline_surfaces_clone_rejection_as_400(
    tenant_and_repo, tmp_path: Path,
) -> None:
    """URLRejected (and other CloneErrors) surface as 400 with the
    safe message — no TestRun row created."""
    client = TestClient(app)
    ids = tenant_and_repo
    sha = "d" * 40

    @contextmanager
    def _rejected(**_kw):
        raise URLRejected("test: URL was rejected")
        yield  # pragma: no cover

    with patch(
        "app.pipeline.run_and_investigate.cloned_workspace",
        lambda **kw: _rejected(),
    ):
        r = client.post(
            f"/repositories/{ids['rid']}/revisions/{sha}/test-runs",
            headers=_auth(ids["tid"]),
            json={"test_path": "tests"},
        )
    assert r.status_code == 400
    assert "rejected" in r.json()["error"]["message"].lower()

    # No TestRun was created.
    with SessionLocal() as s:
        runs = list(s.execute(
            text("SELECT id FROM test_runs WHERE repository_id = :r"),
            {"r": ids["rid"]},
        ))
    assert len(runs) == 0


def test_pipeline_cross_tenant_returns_404(tenant_and_repo) -> None:
    """Standard cross-tenant 404 convention. The clone is never
    reached — the repo lookup 404s first."""
    client = TestClient(app)
    ids = tenant_and_repo
    other = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=other, slug=f"o-{other.hex[:6]}", display_name="o"))
        s.commit()
    try:
        r = client.post(
            f"/repositories/{ids['rid']}/revisions/{'e' * 40}/test-runs",
            headers=_auth(other),
            json={"test_path": "tests"},
        )
        assert r.status_code == 404
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": other})


def test_pipeline_rejects_unsafe_test_path(tenant_and_repo) -> None:
    """Schema-level guard: test_path must match the narrow charset."""
    client = TestClient(app)
    ids = tenant_and_repo
    r = client.post(
        f"/repositories/{ids['rid']}/revisions/{'f' * 40}/test-runs",
        headers=_auth(ids["tid"]),
        json={"test_path": "tests; rm -rf /"},
    )
    assert r.status_code == 422
