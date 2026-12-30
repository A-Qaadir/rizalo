"""Tenant-scoped on-disk layout for cloned repositories.

Layout:  <base>/<tenant_id>/<repository_id>/<commit_sha>/

Every path is derived from DB UUIDs — never from user input — so a
malicious slug cannot escape the tenant root.
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID


class RepositoryStorage:
    def __init__(self, base_dir: str | Path) -> None:
        self._base = Path(base_dir).resolve()
        self._base.mkdir(parents=True, exist_ok=True)

    def tenant_root(self, tenant_id: UUID) -> Path:
        path = self._base / str(tenant_id)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def revision_path(self, tenant_id: UUID, repository_id: UUID, commit_sha: str) -> Path:
        if not commit_sha or len(commit_sha) < 7 or not all(c in "0123456789abcdef" for c in commit_sha):
            raise ValueError(f"invalid commit sha: {commit_sha!r}")
        return self.tenant_root(tenant_id) / str(repository_id) / commit_sha
