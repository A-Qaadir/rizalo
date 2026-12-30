"""Phase 7b \u2014 GitHub Action entrypoint.

The entrypoint has three concerns we can test without a real GitHub
Actions runner or network:

1. It posts a well-formed request to the backend.
2. It renders a sensible Markdown summary.
3. Its `fail-on` policy maps decisions to exit codes correctly.

We import the entrypoint module directly off its .github path and
drive the HTTP layer with a monkey-patched urlopen.
"""

from __future__ import annotations

import io
import json
import sys
import types
from pathlib import Path
from urllib.error import HTTPError

import pytest

_ENTRY_PATH = Path(__file__).resolve().parents[2] / ".github" / "actions" / "rizalo-guardian" / "entrypoint.py"


@pytest.fixture()
def entrypoint(tmp_path: Path, monkeypatch) -> types.ModuleType:
    """Load entrypoint.py as a module without needing the action's
    directory on sys.path permanently."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("rizalo_action_entrypoint", _ENTRY_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---- unit: fail-on gate ----


def test_gate_block_only_fails_on_block(entrypoint) -> None:
    assert entrypoint._gate("block", "block") == entrypoint._EXIT_GATE
    assert entrypoint._gate("warn", "block") == entrypoint._EXIT_OK
    assert entrypoint._gate("pass", "block") == entrypoint._EXIT_OK


def test_gate_warn_fails_on_block_and_warn(entrypoint) -> None:
    assert entrypoint._gate("block", "warn") == entrypoint._EXIT_GATE
    assert entrypoint._gate("warn", "warn") == entrypoint._EXIT_GATE
    assert entrypoint._gate("pass", "warn") == entrypoint._EXIT_OK


def test_gate_never_passes_everything(entrypoint) -> None:
    assert entrypoint._gate("block", "never") == entrypoint._EXIT_OK
    assert entrypoint._gate("warn", "never") == entrypoint._EXIT_OK
    assert entrypoint._gate("pass", "never") == entrypoint._EXIT_OK


# ---- unit: Markdown summary ----


def test_render_summary_includes_decision_and_rationale(entrypoint) -> None:
    md = entrypoint._render_summary(
        {
            "decision": "block",
            "risk_score": 84.0,
            "risk_band": "severe",
            "rationale": "Blocked: severe risk",
            "evidence": {"arena_id": "abc-123", "winner_verdict": "fixed"},
        },
        commit_sha="deadbeefcafe0123" + "0" * 24,
    )
    assert "BLOCK" in md
    assert "deadbeefcafe" in md
    assert "severe" in md
    assert "84.0" in md
    assert "Blocked: severe risk" in md
    assert "abc-123" in md


def test_render_summary_omits_risk_line_on_abstain(entrypoint) -> None:
    md = entrypoint._render_summary(
        {
            "decision": "warn",
            "risk_score": None,
            "risk_band": None,
            "rationale": "Warning: Radar abstained",
            "evidence": {"arena_id": "xyz", "winner_verdict": "fixed"},
        },
        commit_sha="a" * 40,
    )
    assert "Risk:" not in md
    assert "Warning: Radar abstained" in md


# ---- integration: _post_decision with patched urlopen ----


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self): return self
    def __exit__(self, *_a): return False


def test_post_decision_sends_right_payload_and_headers(entrypoint, monkeypatch) -> None:
    seen: dict = {}

    def fake_urlopen(req, timeout=None):
        seen["url"] = req.full_url
        seen["method"] = req.get_method()
        seen["headers"] = dict(req.header_items())
        seen["body"] = req.data.decode("utf-8")
        return _FakeResponse({"decision": "pass", "rationale": "ok", "evidence": {}})

    monkeypatch.setattr(entrypoint.urllib.request, "urlopen", fake_urlopen)
    out = entrypoint._post_decision(
        url="https://rizalo.example.com/",
        tenant="tenant-uuid",
        repository_id="repo-uuid",
        arena_run_id="arena-uuid",
        release_ref="refs/heads/main",
        commit_sha="a" * 40,
    )
    assert out["decision"] == "pass"
    assert seen["method"] == "POST"
    assert seen["url"].endswith("/repositories/repo-uuid/release-decisions")
    # Header-item casing in CPython is as-passed; look it up case-insensitively.
    headers_ci = {k.lower(): v for k, v in seen["headers"].items()}
    assert headers_ci["x-dev-tenant"] == "tenant-uuid"
    assert headers_ci["content-type"] == "application/json"
    body = json.loads(seen["body"])
    assert body == {
        "release_ref": "refs/heads/main",
        "commit_sha": "a" * 40,
        "arena_run_id": "arena-uuid",
    }


def test_post_decision_exits_on_backend_http_error(entrypoint, monkeypatch) -> None:
    def fake_urlopen(req, timeout=None):
        # 4xx is non-retryable — must exit immediately.
        raise HTTPError(req.full_url, 422, "bad", {}, io.BytesIO(b'{"detail":"x"}'))

    monkeypatch.setattr(entrypoint.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(entrypoint.time, "sleep", lambda *_a, **_k: None)
    with pytest.raises(SystemExit) as exc:
        entrypoint._post_decision(
            url="https://rizalo.example.com",
            tenant="t",
            repository_id="r",
            arena_run_id="a",
            release_ref="refs/heads/main",
            commit_sha="a" * 40,
        )
    assert exc.value.code == entrypoint._EXIT_BACKEND


def test_post_decision_retries_on_5xx_then_succeeds(entrypoint, monkeypatch) -> None:
    calls = {"n": 0}

    def fake_urlopen(req, timeout=None):
        calls["n"] += 1
        if calls["n"] < 3:
            raise HTTPError(req.full_url, 503, "retry", {}, io.BytesIO(b'{"d":"later"}'))
        return _FakeResponse({"decision": "pass", "rationale": "ok", "evidence": {}})

    monkeypatch.setattr(entrypoint.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(entrypoint.time, "sleep", lambda *_a, **_k: None)
    out = entrypoint._post_decision(
        url="https://rizalo.example.com",
        tenant="t",
        repository_id="r",
        arena_run_id="a",
        release_ref="refs/heads/main",
        commit_sha="a" * 40,
    )
    assert out["decision"] == "pass"
    assert calls["n"] == 3  # two 503s + one success


def test_scrub_redacts_bearer_and_auth_headers(entrypoint) -> None:
    text = (
        "boom: Authorization: Bearer abcd1234efgh5678\n"
        "and X-Dev-Tenant: 12345678-9abc-def0-1234-56789abcdef0 too"
    )
    out = entrypoint._scrub(text)
    assert "abcd1234efgh5678" not in out
    assert "12345678-9abc-def0" not in out
    assert "[REDACTED]" in out


# ---- integration: _write_output + _write_summary are multiline-safe ----


def test_write_output_handles_multiline_rationale(entrypoint, tmp_path: Path, monkeypatch) -> None:
    gho = tmp_path / "gho"
    monkeypatch.setenv("GITHUB_OUTPUT", str(gho))
    entrypoint._write_output("rationale", "line one\nline two\nline three")
    txt = gho.read_text()
    # Lines land between the random delimiter, not concatenated.
    assert "line one\nline two\nline three\n" in txt
    # The delimiter line appears twice: open + close.
    assert txt.count("rizalo_") >= 2


def test_write_summary_appends_markdown(entrypoint, tmp_path: Path, monkeypatch) -> None:
    gss = tmp_path / "gss"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(gss))
    entrypoint._write_summary("## Hello")
    entrypoint._write_summary("## World")
    assert gss.read_text() == "## Hello\n## World\n"
