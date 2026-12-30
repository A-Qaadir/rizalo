"""Phase 6b: redaction + trace_id correlation."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.models.identity import Tenant
from app.models.repository import RepoRevision, Repository
from app.models.runtime import RuntimeSpan
from app.models.testing import TestResult, TestRun
from app.runtime.redaction import redact_attributes, redact_events
from app.testing.correlate import correlate, extract_trace_ids
from app.testing.investigate import HeuristicRanker


# ---- unit: redaction ----


def test_redaction_drops_authorization_header() -> None:
    attrs = {
        "http.method": "GET",
        "http.request.header.authorization": "Bearer sk-live-1234567890abcdef",
        "http.route": "/orders/{id}",
    }
    out = redact_attributes(attrs)
    assert "http.request.header.authorization" not in out
    assert out["http.method"] == "GET"
    assert out["http.route"] == "/orders/{id}"


def test_redaction_scrubs_url_query_and_userinfo() -> None:
    attrs = {
        "http.url": "https://user:hunter2@api.example.com/v1/charge?token=abc123&amount=100",
    }
    out = redact_attributes(attrs)
    assert "hunter2" not in out["http.url"]
    assert "abc123" not in out["http.url"]
    assert "[REDACTED]" in out["http.url"]
    assert "api.example.com/v1/charge" in out["http.url"]


def test_redaction_drops_db_statement_entirely() -> None:
    attrs = {"db.statement": "SELECT * FROM users WHERE password = 'hunter2'"}
    assert redact_attributes(attrs) == {}


def test_redaction_catches_bearer_in_free_text_value() -> None:
    attrs = {"error.message": "upstream said 'Bearer sk-abcdef1234567890' refused"}
    out = redact_attributes(attrs)
    assert "sk-abcdef1234567890" not in out["error.message"]
    assert "[REDACTED]" in out["error.message"]


def test_redaction_truncates_huge_values() -> None:
    attrs = {"span.note": "x" * 5000}
    out = redact_attributes(attrs)
    assert len(out["span.note"]) < 1100


def test_redaction_walks_event_attributes() -> None:
    events = [
        {
            "name": "exception",
            "attributes": {"http.request.header.authorization": "Bearer leak"},
        }
    ]
    out = redact_events(events)
    assert "http.request.header.authorization" not in out[0]["attributes"]


# ---- unit: trace id extraction ----


def test_extract_trace_ids_finds_32_hex_tokens() -> None:
    tb = (
        "Traceback (most recent call last):\n"
        '  File "src/x.py", line 3, in <module>\n'
        "AssertionError: upstream failed (trace_id=0af7651916cd43dd8448eb211c80319c)"
    )
    ids = extract_trace_ids(tb)
    assert ids == ["0af7651916cd43dd8448eb211c80319c"]


def test_extract_trace_ids_ignores_short_hex() -> None:
    assert extract_trace_ids("sha1 abcd1234 something") == []


def test_extract_trace_ids_dedupes_and_lowercases() -> None:
    text = (
        "trace_id=0AF7651916CD43DD8448EB211C80319C and again on "
        "trace_id=0af7651916cd43dd8448eb211c80319c"
    )
    assert extract_trace_ids(text) == ["0af7651916cd43dd8448eb211c80319c"]


def test_extract_trace_ids_ignores_bare_md5_without_marker() -> None:
    # A 32-hex MD5 digest with no trace marker next to it must NOT match
    # (otherwise every md5-heavy test failure triggers a wasted span lookup).
    assert extract_trace_ids("md5=d41d8cd98f00b204e9800998ecf8427e something") == []


# ---- integration: full correlation path ----


@pytest.fixture()
def tenant_repo_run():
    tid = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug=f"t-{tid.hex[:8]}", display_name="corr tenant"))
        s.commit()
    with SessionLocal() as s:
        repo = Repository(
            tenant_id=tid, slug=f"c-{uuid4().hex[:6]}", display_name="corr",
            url="https://example.com/c.git", default_branch="main", status="registered",
        )
        s.add(repo)
        s.commit()
        s.refresh(repo)
        rev = RepoRevision(
            repository=repo, tenant_id=tid, commit_sha="0" * 40, branch="main"
        )
        s.add(rev)
        s.commit()
        s.refresh(rev)
        run = TestRun(
            tenant_id=tid,
            repository_id=repo.id,
            revision_id=rev.id,
            command="pytest",
            status="failed",
            duration_seconds=1.0,
            total=1, passed=0, failed=1, errored=0, skipped=0,
        )
        s.add(run)
        s.commit()
        s.refresh(run)
        rid, repo_id, run_id = tid, repo.id, run.id
    try:
        yield rid, repo_id, run_id
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": tid})


def test_correlation_surfaces_error_span_as_hypothesis(tmp_path: Path, tenant_repo_run) -> None:
    tenant_id, repo_id, run_id = tenant_repo_run
    trace_id = "0af7651916cd43dd8448eb211c80319c"

    with SessionLocal() as s:
        # A real error span the running app emitted.
        s.add(
            RuntimeSpan(
                tenant_id=tenant_id,
                repository_id=repo_id,
                trace_id=trace_id,
                span_id="b7ad6b7169203331",
                parent_span_id=None,
                name="POST /checkout",
                kind="SPAN_KIND_SERVER",
                status_code="ERROR",
                status_message="upstream 500: inventory unavailable",
                start_unix_nano=1,
                end_unix_nano=2,
                service_name="orders-api",
                resource={},
                attributes={},
                events=[],
            )
        )
        # The failing test — its message carries the same trace_id.
        failing = TestResult(
            tenant_id=tenant_id,
            test_run_id=run_id,
            classname="tests.test_checkout",
            name="test_happy_path",
            file="tests/test_checkout.py",
            line=42,
            outcome="failed",
            duration_seconds=0.5,
            message=f"AssertionError: checkout rejected (trace_id={trace_id})",
            traceback=f'File "tests/test_checkout.py", line 42, in test_happy_path',
        )
        s.add(failing)
        s.commit()
        s.refresh(failing)

        spans = correlate(s, failing, tenant_id=tenant_id, repository_id=repo_id)
        assert len(spans) == 1
        assert spans[0].service_name == "orders-api"
        assert spans[0].status_code == "ERROR"

        # Heuristic ranker sees the correlated span and produces a high-
        # confidence runtime-error hypothesis.
        hyps = HeuristicRanker().investigate(
            failing, tmp_path, runtime_spans=spans, revision_sha="deadbeef"
        )
        runtime_hyps = [h for h in hyps if "Runtime error" in h.summary]
        assert len(runtime_hyps) == 1
        h = runtime_hyps[0]
        assert h.confidence >= 0.75
        assert any("runtime:span:" in e.path for e in h.evidence)
        assert any("orders-api" in (e.note or "") for e in h.evidence)


def test_correlation_returns_nothing_when_no_trace_id(tmp_path: Path, tenant_repo_run) -> None:
    tenant_id, repo_id, _ = tenant_repo_run
    with SessionLocal() as s:
        failing = TestResult(
            tenant_id=tenant_id,
            test_run_id=uuid4(),  # not relevant for this check
            classname="tests.x",
            name="t",
            outcome="failed",
            duration_seconds=0.0,
            message="plain assertion",
            traceback="plain traceback no ids here",
        )
        # Not committed — just verify the regex path.
        assert correlate(s, failing, tenant_id=tenant_id, repository_id=repo_id) == []
