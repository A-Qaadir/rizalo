"""One-shot dev seed: creates a fake TestRun + failing TestResult +
Investigation with two hypotheses against the dev tenant's first
registered repo. Run once so the UI (/dashboard/projects/{id}) has
something to show before the real clone-and-run pipeline lands.

Usage (from a dev env with the backend DB up):

    python backend/scripts/seed_example_investigation.py

Safe to run repeatedly — creates fresh rows each time, never
duplicates or mutates existing ones.

PRODUCTION: do not run. This exists because Phase 11c ships the UI
before Phase 11e ships the real pipeline, and a UI with nothing in it
is a UI the user can't evaluate. `ENVIRONMENT` is checked and any
value other than `local` refuses to seed.
"""

from __future__ import annotations

import os
import sys
from uuid import UUID, uuid4

from sqlalchemy import select

# Allow running as `python backend/scripts/seed_example_investigation.py`
# by putting backend/ on sys.path.
_BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _BACKEND)


DEV_TENANT_ID = UUID("00000000-0000-0000-0000-000000000001")


def main() -> int:
    env = os.environ.get("ENVIRONMENT", "").strip().lower()
    if env != "local":
        print(
            f"ENVIRONMENT={env!r} — refusing to seed. This script is local-only.",
            file=sys.stderr,
        )
        return 2

    import app.models  # noqa: F401 — register every ORM module
    from app.db import SessionLocal
    from app.models.repository import RepoRevision, Repository
    from app.models.testing import Hypothesis, Investigation, TestResult, TestRun

    with SessionLocal() as s:
        repo = s.execute(
            select(Repository)
            .where(Repository.tenant_id == DEV_TENANT_ID)
            .order_by(Repository.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if repo is None:
            print(
                "No repository found for the dev tenant. Register one first "
                "via the UI or:\n"
                "  curl -X POST http://localhost:8000/repositories "
                '-H "X-Dev-Tenant: 00000000-0000-0000-0000-000000000001" '
                "-H \"Content-Type: application/json\" "
                "-d '{\"slug\":\"sample\",\"display_name\":\"Sample\",\"url\":\"https://example.com/x.git\"}'",
                file=sys.stderr,
            )
            return 1
        print(f"Seeding against repo: {repo.display_name} ({repo.slug})")

        rev = RepoRevision(
            repository_id=repo.id,
            tenant_id=DEV_TENANT_ID,
            commit_sha=uuid4().hex + uuid4().hex[:8],  # 40 hex chars
            branch=repo.default_branch or "main",
        )
        s.add(rev)
        s.commit()
        s.refresh(rev)

        run = TestRun(
            tenant_id=DEV_TENANT_ID,
            repository_id=repo.id,
            revision_id=rev.id,
            command="pytest -q",
            status="failed",
            duration_seconds=3.2,
            total=12,
            passed=11,
            failed=1,
            errored=0,
            skipped=0,
        )
        s.add(run)
        s.commit()
        s.refresh(run)

        tr = TestResult(
            tenant_id=DEV_TENANT_ID,
            test_run_id=run.id,
            classname="tests.test_auth",
            name="test_login_rejects_empty_password",
            file="tests/test_auth.py",
            line=42,
            outcome="failed",
            duration_seconds=0.018,
            message=(
                "AssertionError: expected ValueError, got None\n"
                "assert None is not None"
            ),
            traceback=(
                "Traceback (most recent call last):\n"
                "  File \"tests/test_auth.py\", line 42, in "
                "test_login_rejects_empty_password\n"
                "    assert result is not None\n"
                "AssertionError\n"
            ),
        )
        s.add(tr)
        s.commit()
        s.refresh(tr)

        inv = Investigation(
            tenant_id=DEV_TENANT_ID,
            test_run_id=run.id,
            test_result_id=tr.id,
            status="ok",
            source="heuristic",
        )
        s.add(inv)
        s.commit()
        s.refresh(inv)

        s.add_all([
            Hypothesis(
                tenant_id=DEV_TENANT_ID,
                investigation_id=inv.id,
                rank=0,
                summary=(
                    "The login validator returns None when given an empty "
                    "password instead of raising ValueError"
                ),
                rationale=(
                    "The test expects a ValueError. The traceback points at "
                    "the assertion on line 42; the caller (app/auth/login.py:"
                    "17) has no guard clause for empty strings, so the "
                    "password-length check early-returns None."
                ),
                confidence=0.78,
                evidence=[
                    {"path": "app/auth/login.py", "line": 17,
                     "note": "missing guard: if not password: raise ValueError"},
                    {"path": "tests/test_auth.py", "line": 42,
                     "note": "assertion site"},
                ],
            ),
            Hypothesis(
                tenant_id=DEV_TENANT_ID,
                investigation_id=inv.id,
                rank=1,
                summary=(
                    "An upstream validator changed its exception type, "
                    "breaking the contract the login code relied on"
                ),
                rationale=(
                    "Pydantic v2 changed how validators propagate errors. If "
                    "login.py wraps a pydantic model, it may now swallow the "
                    "exception. Less likely than #0 given the traceback "
                    "shape, but worth checking if the first hypothesis "
                    "doesn't pan out."
                ),
                confidence=0.18,
                evidence=[],
            ),
        ])
        s.commit()

        print(f"\nSeeded investigation: {inv.id}")
        print(f"View at: http://localhost:3000/dashboard/investigations/{inv.id}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
