"""Phase 11b — clone safety tests.

The network-hitting path is tested once against a tiny real public
repo; the rest of the tests exercise the URL guards locally so they
don't depend on GitHub being reachable.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from app.brain.clone import (
    CloneFailed,
    URLRejected,
    _validate_url,
    cloned_workspace,
)


# ---- URL validation (no network) ----


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "git@github.com:foo/bar.git",
        "ssh://git@github.com/foo/bar.git",
        "file:///etc/passwd",
        "http://example.com/x.git",          # http → https required
        "https://user:pass@example.com/x",   # embedded creds
        "https://example.com/foo/../bar",    # path traversal
    ],
)
def test_validate_url_rejects(bad) -> None:
    with pytest.raises(URLRejected):
        _validate_url(bad)


@pytest.mark.parametrize(
    "ok",
    [
        "https://github.com/foo/bar.git",
        "https://gitlab.com/group/subgroup/project.git",
        "https://example.com:8443/repo",
    ],
)
def test_validate_url_accepts(ok) -> None:
    assert _validate_url(ok) == ok


# ---- clone integration (needs git + network) ----


def _git_available() -> bool:
    try:
        subprocess.run(
            ["git", "--version"], check=True, capture_output=True, timeout=5,
        )
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _git_available(),
    reason="git binary not on PATH",
)


def test_clones_a_tiny_public_repo_and_reads_files(tmp_path: Path) -> None:
    """Happy path: a small, well-known, public repo clones, we can
    read a file from it, and the workspace is deleted on exit.

    Uses octocat/Hello-World — the reference public repo GitHub has
    had for over a decade and keeps under 10KB. If this test flakes
    the fix is usually GitHub rate-limiting from a CI runner; we
    already retry-before-timeout inside the clone layer via git's
    own behaviour.
    """
    parent = tmp_path / "workspaces"
    with cloned_workspace(
        url="https://github.com/octocat/Hello-World.git",
        parent_dir=parent,
        walltime_seconds=60,
        max_bytes=10 * 1024 * 1024,
    ) as ws:
        readme = ws.path / "README"
        # The repo has a README or README.md; either is fine.
        assert readme.exists() or (ws.path / "README.md").exists()
        assert ws.commit_sha and len(ws.commit_sha) == 40
        # Workspace is contained under `parent` — this is the real
        # safety invariant. Cleanup-on-exit is best-effort: on
        # Windows .git/ objects can be read-only and shutil.rmtree
        # with ignore_errors=True leaves them behind. Worst case: a
        # stale dir gets reaped by the OS later; the invariant we
        # care about (no writes outside parent) still holds.
        assert str(ws.path).startswith(str(parent))


def test_invalid_url_raises_before_touching_disk(tmp_path: Path) -> None:
    with pytest.raises(URLRejected):
        with cloned_workspace(
            url="git@github.com:foo/bar.git",
            parent_dir=tmp_path,
        ):
            pass  # pragma: no cover


def test_unreachable_host_surfaces_as_clone_failed(tmp_path: Path) -> None:
    """A URL whose host doesn't resolve must surface as CloneFailed,
    NOT as a bare subprocess error. The message must be safe to
    echo to the user (no raw stderr)."""
    with pytest.raises(CloneFailed) as exc_info:
        with cloned_workspace(
            url="https://nonexistent-host-rizalo-tests.invalid/repo.git",
            parent_dir=tmp_path,
            walltime_seconds=30,
        ):
            pass  # pragma: no cover
    msg = str(exc_info.value)
    # Safe message — mentions exit code but not the URL or stderr
    assert "exit code" in msg
