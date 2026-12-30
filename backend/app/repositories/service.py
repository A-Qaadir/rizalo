"""Repository registration + cloning.

Clones are performed by shelling out to ``git`` with hardened flags:
no credential prompts, a bounded timeout, and never into a path that
contains user input beyond DB UUIDs.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.repository import Repository, RepoRevision
from app.repositories.storage import RepositoryStorage

logger = structlog.get_logger(__name__)

# Phase 5 accepts only public read-only HTTPS URLs on the Phase-5
# allowed hosts. Plain http is rejected: every allowlisted forge is
# HTTPS-only, and http would open a MITM / DNS-rebinding window at
# clone time for no gain. SSH urls arrive with the Local Agent in Phase 6.
_ALLOWED_SCHEMES = {"https"}
_ALLOWED_HOSTS = {"github.com", "gitlab.com", "bitbucket.org", "codeberg.org"}
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9\-_]{0,62}[a-z0-9]$")


class RepositoryError(ValueError):
    """User-facing validation failure (maps to 400)."""


class CloneError(RuntimeError):
    """Clone attempt failed (maps to 502 — upstream problem)."""


@dataclass(frozen=True)
class CloneResult:
    revision_id: UUID
    commit_sha: str
    branch: str
    path: Path


class RepositoryService:
    def __init__(
        self,
        session: Session,
        storage: RepositoryStorage,
        *,
        clone_timeout_seconds: int = 120,
    ) -> None:
        self._session = session
        self._storage = storage
        self._timeout = clone_timeout_seconds

    # ---- registration ----

    def register(
        self,
        *,
        tenant_id: UUID,
        slug: str,
        display_name: str,
        url: str,
    ) -> Repository:
        _validate_slug(slug)
        _validate_url(url)
        existing = self._session.scalar(
            select(Repository).where(
                Repository.tenant_id == tenant_id,
                Repository.slug == slug,
            )
        )
        if existing is not None:
            raise RepositoryError(f"a repository with slug {slug!r} already exists")

        repo = Repository(
            tenant_id=tenant_id,
            slug=slug,
            display_name=display_name,
            url=url,
            status="registered",
        )
        self._session.add(repo)
        self._session.commit()
        self._session.refresh(repo)
        logger.info(
            "repository_registered",
            tenant_id=str(tenant_id),
            repository_id=str(repo.id),
            slug=slug,
        )
        return repo

    def list_for_tenant(self, tenant_id: UUID) -> list[Repository]:
        return list(
            self._session.scalars(
                select(Repository).where(Repository.tenant_id == tenant_id).order_by(Repository.created_at)
            )
        )

    def get_for_tenant(self, tenant_id: UUID, repository_id: UUID) -> Repository | None:
        return self._session.scalar(
            select(Repository).where(
                Repository.id == repository_id,
                Repository.tenant_id == tenant_id,
            )
        )

    # ---- cloning ----

    def clone_latest(self, repository: Repository, *, branch: str | None = None) -> CloneResult:
        """Clone ``repository`` at HEAD of ``branch`` (default: repo default or 'main').

        The clone goes into a temp directory first, then is moved into
        the final <tenant>/<repo>/<sha>/ path. That way a half-finished
        clone never exists at a path the system later trusts.
        """
        requested_branch = branch or repository.default_branch or "main"
        tenant_dir = self._storage.tenant_root(repository.tenant_id)
        workdir = tenant_dir / str(repository.id)
        workdir.mkdir(parents=True, exist_ok=True)
        tmpdir = workdir / f".cloning-{os.urandom(6).hex()}"

        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["GIT_ASKPASS"] = "echo"
        env.pop("GIT_CONFIG", None)

        cmd = [
            "git",
            "clone",
            "--depth",
            "1",
            "--single-branch",
            "--branch",
            requested_branch,
            repository.url,
            str(tmpdir),
        ]
        logger.info(
            "repository_clone_start",
            repository_id=str(repository.id),
            url=repository.url,
            branch=requested_branch,
        )
        try:
            subprocess.run(
                cmd,
                env=env,
                check=True,
                capture_output=True,
                text=True,
                timeout=self._timeout,
            )
            sha = _read_head_sha(tmpdir)
            final_path = self._storage.revision_path(
                repository.tenant_id, repository.id, sha
            )
            if final_path.exists():
                shutil.rmtree(tmpdir)
            else:
                final_path.parent.mkdir(parents=True, exist_ok=True)
                tmpdir.rename(final_path)
        except subprocess.TimeoutExpired as exc:
            shutil.rmtree(tmpdir, ignore_errors=True)
            raise CloneError(f"clone timed out after {self._timeout}s") from exc
        except subprocess.CalledProcessError as exc:
            shutil.rmtree(tmpdir, ignore_errors=True)
            raise CloneError(
                f"git clone failed ({exc.returncode}): {exc.stderr[:400] if exc.stderr else ''}"
            ) from exc
        except FileNotFoundError as exc:
            shutil.rmtree(tmpdir, ignore_errors=True)
            raise CloneError("git is not installed on PATH") from exc

        revision = RepoRevision(
            repository_id=repository.id,
            tenant_id=repository.tenant_id,
            commit_sha=sha,
            branch=requested_branch,
        )
        self._session.add(revision)
        repository.default_branch = repository.default_branch or requested_branch
        repository.status = "cloned"
        self._session.commit()
        self._session.refresh(revision)

        logger.info(
            "repository_clone_ok",
            repository_id=str(repository.id),
            commit_sha=sha,
            branch=requested_branch,
        )
        return CloneResult(
            revision_id=revision.id,
            commit_sha=sha,
            branch=requested_branch,
            path=final_path,
        )

    # ---- tree reading ----

    def list_tree(
        self,
        repository: Repository,
        revision: RepoRevision,
        *,
        max_entries: int = 500,
    ) -> list[str]:
        root = self._storage.revision_path(
            repository.tenant_id, repository.id, revision.commit_sha
        )
        if not root.exists():
            raise FileNotFoundError(f"revision not on disk: {revision.commit_sha}")
        entries: list[str] = []
        for p in sorted(root.rglob("*")):
            if "/.git/" in p.as_posix() or p.name == ".git":
                continue
            rel = p.relative_to(root).as_posix()
            suffix = "/" if p.is_dir() else ""
            entries.append(rel + suffix)
            if len(entries) >= max_entries:
                break
        return entries


# ---- helpers ----


def _validate_slug(slug: str) -> None:
    if not _SLUG_RE.match(slug):
        raise RepositoryError(
            "slug must be 2-64 chars: lowercase alnum, hyphen, underscore; "
            "start and end alnum"
        )


def _validate_url(url: str) -> None:
    try:
        parsed = urlparse(url)
    except ValueError as exc:
        raise RepositoryError(f"malformed url: {exc}") from exc
    if parsed.scheme not in _ALLOWED_SCHEMES:
        raise RepositoryError(
            f"scheme {parsed.scheme!r} not allowed; use one of {sorted(_ALLOWED_SCHEMES)}"
        )
    host = (parsed.hostname or "").lower()
    if host not in _ALLOWED_HOSTS:
        raise RepositoryError(
            f"host {host!r} not in Phase 5 allowlist: {sorted(_ALLOWED_HOSTS)}"
        )
    if parsed.username or parsed.password:
        raise RepositoryError("credentials in URL are not allowed")


def _read_head_sha(repo_dir: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    sha = result.stdout.strip()
    if len(sha) != 40 or not all(c in "0123456789abcdef" for c in sha):
        raise CloneError(f"unexpected HEAD sha: {sha!r}")
    return sha
