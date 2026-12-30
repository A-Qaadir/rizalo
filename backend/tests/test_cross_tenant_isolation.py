"""Phase 8b \u2014 enumerative cross-tenant isolation.

CLAUDE.md \u00a75 says multi-tenant isolation covers projects,
credentials, memory, jobs, logs, and audit records. This test is the
executable version of that contract: for every tenanted endpoint
that takes a repository_id in the path, create a row belonging to
tenant A and try to reach it from tenant B.

Required behaviour (also a convention, not just a nice-to-have):
  * cross-tenant GET \u2192 404  (NEVER 403 \u2014 403 confirms the id
                             exists, which leaks whether a given
                             uuid belongs to someone)
  * cross-tenant POST / PUT / DELETE \u2192 404 for the same reason
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.main import app
from app.models.identity import Tenant
from app.models.repository import Repository


def _auth(tid: UUID) -> dict:
    return {"X-Dev-Tenant": str(tid)}


@pytest.fixture()
def two_tenants_with_repos():
    """Two tenants, each with one Repository owned by them."""
    ta, tb = uuid4(), uuid4()
    ra, rb = uuid4(), uuid4()
    with SessionLocal() as s:
        s.add_all([
            Tenant(id=ta, slug=f"ta-{ta.hex[:6]}", display_name="A"),
            Tenant(id=tb, slug=f"tb-{tb.hex[:6]}", display_name="B"),
        ])
        s.commit()
    with SessionLocal() as s:
        s.add_all([
            Repository(
                id=ra, tenant_id=ta, slug=f"r-{uuid4().hex[:6]}",
                display_name="A's repo", url="https://example.com/a.git",
                default_branch="main", status="registered",
            ),
            Repository(
                id=rb, tenant_id=tb, slug=f"r-{uuid4().hex[:6]}",
                display_name="B's repo", url="https://example.com/b.git",
                default_branch="main", status="registered",
            ),
        ])
        s.commit()
    try:
        yield {"ta": ta, "tb": tb, "ra": ra, "rb": rb}
    finally:
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM tenants WHERE id IN (:a, :b)"),
                {"a": ta, "b": tb},
            )


# ----- the actual enumeration -------------------------------------------


# (method, path_template, body_or_none, default_expected_status_when_own)
# path_template is .format()'d with the test's rid.
CROSS_TENANT_CASES = [
    # repository tree view
    ("GET",  "/repositories/{rid}/tree", None, (200, 400, 404)),
    # ingest keys: both list and mint
    ("GET",  "/repositories/{rid}/ingest-keys", None, (200,)),
    ("POST", "/repositories/{rid}/ingest-keys", {"label": "x"}, (201,)),
    # spans view
    ("GET",  "/repositories/{rid}/spans", None, (200,)),
    # memory search
    ("GET",  "/repositories/{rid}/memory", None, (200,)),
    # release decisions: list
    ("GET",  "/repositories/{rid}/release-decisions", None, (200,)),
]


@pytest.mark.parametrize("method,path_tpl,body,own_ok_statuses", CROSS_TENANT_CASES)
def test_cross_tenant_access_returns_404(
    two_tenants_with_repos, method, path_tpl, body, own_ok_statuses,
) -> None:
    """A tenanted endpoint called with tenant B's auth against tenant
    A's row must return 404 \u2014 identical to the response for a
    repository that does not exist. A 403 would leak existence."""
    ids = two_tenants_with_repos
    client = TestClient(app)
    path_against_a = path_tpl.format(rid=ids["ra"])

    # Sanity: A can reach A's own row (any success-ish status).
    own = client.request(method, path_against_a, headers=_auth(ids["ta"]), json=body)
    assert own.status_code in own_ok_statuses, (
        f"own-tenant {method} {path_against_a} returned {own.status_code}, "
        f"expected one of {own_ok_statuses}: {own.text[:200]}"
    )

    # Cross-tenant: B asks for A's row.
    cross = client.request(method, path_against_a, headers=_auth(ids["tb"]), json=body)
    assert cross.status_code == 404, (
        f"CROSS-TENANT LEAK: {method} {path_against_a} as tenant B "
        f"returned {cross.status_code}, must be 404 (never 403). "
        f"Response: {cross.text[:300]}"
    )


def test_cross_tenant_matches_nonexistent_shape(two_tenants_with_repos) -> None:
    """The 404 for a cross-tenant id and the 404 for a totally
    non-existent id must be indistinguishable. If the bodies differ,
    an attacker learns which uuids are real."""
    ids = two_tenants_with_repos
    client = TestClient(app)
    ghost = uuid4()

    cross = client.get(
        f"/repositories/{ids['ra']}/tree", headers=_auth(ids["tb"]),
    )
    nowhere = client.get(
        f"/repositories/{ghost}/tree", headers=_auth(ids["tb"]),
    )
    assert cross.status_code == 404
    assert nowhere.status_code == 404
    # Bodies may differ in correlation_id but the error.code/message
    # should match: that's what an attacker would compare.
    cross_body = cross.json()["error"]
    nowhere_body = nowhere.json()["error"]
    assert cross_body["code"] == nowhere_body["code"]
    assert cross_body["message"] == nowhere_body["message"]
