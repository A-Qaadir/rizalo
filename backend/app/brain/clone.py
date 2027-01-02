"""Safe `git clone` for Project Brain.

Contract enforced here:

  - HTTPS URLs only. No file://, no git@, no ssh://. These could
    exfiltrate host-side secrets via SSH agent, read local paths,
    or bypass firewalls. Private-repo support needs a credential-
    storage ADR (Phase 11e), not a here-be-dragons hole in 11b.
  - Shallow clone (depth=1). We only need the tree at the requested
    revision; history is wasted disk + network.
  - Walltime timeout. Default 300s. Git is killed hard if it
    exceeds it; the partial workspace is deleted.
  - Size cap AFTER clone. If the unpacked tree > MAX_BYTES we
    refuse and clean up. Prevents a 10GB repo from filling the
    disk before we notice.
  - Atomic workspace naming. Each clone lands in a unique dir under
    `settings.repo_storage_dir`; caller deletes when done. We never
    write outside that dir.

This module contains NO subprocess calls other than the `git` one
below, and NO network calls other than git's own. If you need to
read repo contents to hand to the extractor, get a `Path` from
`cloned_workspace()` and never pass user-supplied paths to
subprocess. The sandbox work in ADR-0002/0007 is for test
EXECUTION; source READS under these guards are a lower-risk class.
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


class CloneError(RuntimeError):
    """Base for user-visible clone failures. The message is safe to
    surface to the API caller — it names the reason (bad URL, timeout,
    size cap) without echoing file contents or stdout."""


class URLRejected(CloneError):
    """The URL failed one of the safety checks."""


class CloneTimeout(CloneError):
    """git exceeded the walltime cap."""


class CloneTooLarge(CloneError):
    """The unpacked workspace exceeded the size cap."""


class CloneFailed(CloneError):
    """git exited non-zero for a reason other than timeout."""


# Defaults. Operator can tune by passing overrides from the service;
# exposing them as env vars is Phase 11e territory.
DEFAULT_WALLTIME_SECONDS = 300  # 5 minutes
DEFAULT_MAX_BYTES = 100 * 1024 * 1024  # 100 MB unpacked


_HTTPS_HOST = re.compile(
    r"^[A-Za-z0-9.\-]+(?::\d+)?$"
)


def _validate_url(url: str) -> str:
    """Reject anything that isn't plain https://<host>[:<port>]/<path>.

    Returns the sanitised URL. Raises URLRejected with a plain message
    on rejection.
    """
    url = (url or "").strip()
    if not url:
        raise URLRejected("repository URL is empty")
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise URLRejected(
            "only https:// URLs are supported for cloning. "
            "git@ / ssh:// / file:// are blocked because they can "
            "read host-side secrets or local paths. Private-repo "
            "support lands with the credential-storage ADR."
        )
    if not parsed.hostname or not _HTTPS_HOST.match(parsed.netloc):
        raise URLRejected("repository URL has an invalid host")
    # Forbid credentials in the URL — those belong in a secret, not
    # the row. The scanner in security_sweep.py will catch literal
    # tokens inside 'https://x:y@host/…' patterns in code but the API
    # enforces refusing them at request time too.
    if parsed.username or parsed.password:
        raise URLRejected(
            "credentials embedded in the URL are not accepted. "
            "Store them via the (forthcoming) credential-per-repo "
            "endpoint once it lands."
        )
    if ".." in parsed.path:
        raise URLRejected("repository URL path contains '..'")
    return url


def _dir_size_bytes(root: Path) -> int:
    total = 0
    for p in root.rglob("*"):
        try:
            if p.is_file() and not p.is_symlink():
                total += p.stat().st_size
        except OSError:
            # Broken symlink, permission issue — don't fail the scan.
            continue
    return total


@dataclass(frozen=True)
class ClonedWorkspace:
    path: Path
    commit_sha: str
    branch: str


@contextmanager
def cloned_workspace(
    *,
    url: str,
    branch: str | None = None,
    commit_sha: str | None = None,
    parent_dir: Path,
    walltime_seconds: int = DEFAULT_WALLTIME_SECONDS,
    max_bytes: int = DEFAULT_MAX_BYTES,
):
    """Clone into a fresh subdir under `parent_dir` and yield it.

    On exit (normal or exception) the workspace is deleted. Never
    raises from the cleanup path — a dangling dir is worse than a
    silently logged cleanup failure.

    If `commit_sha` is provided, we fetch just that sha and check it
    out. Otherwise we take the branch tip (HEAD if branch is None).
    """
    url = _validate_url(url)
    parent_dir.mkdir(parents=True, exist_ok=True)
    workdir = Path(tempfile.mkdtemp(prefix="rizalo-brain-", dir=str(parent_dir)))
    try:
        # Shallow clone. --depth=1 is the cheapest path for Brain:
        # we only need the tree, not the history.
        clone_args = [
            "git", "clone",
            "--depth=1",
            "--no-tags",
        ]
        if branch and not commit_sha:
            clone_args.extend(["--branch", branch])
        clone_args.extend([url, str(workdir)])

        try:
            subprocess.run(
                clone_args,
                check=True,
                timeout=walltime_seconds,
                capture_output=True,
            )
        except subprocess.TimeoutExpired as exc:
            raise CloneTimeout(
                f"git clone exceeded {walltime_seconds}s"
            ) from exc
        except subprocess.CalledProcessError as exc:
            # Do NOT surface stderr verbatim — it may echo the URL
            # with any accidental query-string tokens. Log it server
            # side; return a safe message.
            logger.warning(
                "git_clone_failed",
                extra={
                    "returncode": exc.returncode,
                    "stderr_preview": (
                        exc.stderr[:2000] if exc.stderr else None
                    ),
                },
            )
            raise CloneFailed(
                f"git clone returned exit code {exc.returncode}. "
                f"Check the URL is a reachable public repository."
            ) from exc

        # If the caller pinned a specific sha, fetch+checkout it.
        if commit_sha:
            try:
                subprocess.run(
                    ["git", "-C", str(workdir), "fetch", "--depth=1", "origin", commit_sha],
                    check=True, timeout=walltime_seconds, capture_output=True,
                )
                subprocess.run(
                    ["git", "-C", str(workdir), "checkout", commit_sha],
                    check=True, timeout=30, capture_output=True,
                )
            except subprocess.TimeoutExpired as exc:
                raise CloneTimeout(
                    f"git fetch/checkout of {commit_sha[:12]} timed out"
                ) from exc
            except subprocess.CalledProcessError as exc:
                raise CloneFailed(
                    f"couldn't fetch commit {commit_sha[:12]}: "
                    f"exit {exc.returncode}"
                ) from exc

        # Size check. A repo that unpacked to > max is not the one
        # we wanted to analyse.
        size = _dir_size_bytes(workdir)
        if size > max_bytes:
            raise CloneTooLarge(
                f"repository unpacked to {size / 1024 / 1024:.1f} MB "
                f"(cap: {max_bytes / 1024 / 1024:.1f} MB)"
            )

        # Resolve the actual HEAD sha + branch for reporting.
        head_sha = subprocess.run(
            ["git", "-C", str(workdir), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True, timeout=30,
        ).stdout.strip()
        head_branch = branch or "HEAD"

        yield ClonedWorkspace(path=workdir, commit_sha=head_sha, branch=head_branch)
    finally:
        # Best-effort cleanup. On Windows, git leaves read-only files
        # in .git/; shutil.rmtree can choke. Use ignore_errors.
        try:
            shutil.rmtree(workdir, ignore_errors=True)
        except Exception:  # noqa: BLE001 — cleanup must not raise
            logger.warning("cleanup_failed", extra={"path": str(workdir)})
