"""Entrypoint script smoke tests.

The entrypoint is a tiny shell script, but it's the thing that
decides whether migrations run before serving — a subtle bug here
takes production down. We drive it with a stubbed alembic + uvicorn
so the tests don't need Postgres.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ENTRYPOINT = Path(__file__).resolve().parents[1] / "scripts" / "entrypoint.sh"


def _find_sh() -> str | None:
    """Find a POSIX shell. On Windows we PREFER Git-for-Windows'
    bundled bash — `shutil.which("bash")` on Windows often resolves
    to the WSL-shim bash which can't execute a native script path
    (it returns RPC_S_SYSTEM_HANDLE_TYPE_MISMATCH)."""
    if os.name == "nt":
        for path in (
            r"C:\Program Files\Git\bin\bash.exe",
            r"C:\Program Files (x86)\Git\bin\bash.exe",
            r"C:\Program Files\Git\usr\bin\sh.exe",
        ):
            if os.path.exists(path):
                return path
    for name in ("sh", "bash"):
        found = shutil.which(name)
        if found:
            return found
    return None


SH = _find_sh()
pytestmark = pytest.mark.skipif(SH is None, reason="requires a POSIX shell")


def _stub(dirpath: Path, name: str, body: str) -> None:
    """Drop an executable stub that appends its invocation to a log."""
    p = dirpath / name
    p.write_text(body, encoding="utf-8", newline="\n")
    p.chmod(p.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)


def _run(tmp_path: Path, *args: str, env_overrides: dict | None = None) -> tuple[int, str]:
    """Run the entrypoint with alembic + uvicorn stubbed and a clean PATH."""
    log = tmp_path / "log.txt"
    _stub(tmp_path, "alembic", f'#!/bin/sh\necho "alembic $*" >> "{log}"\n')
    _stub(tmp_path, "uvicorn", f'#!/bin/sh\necho "uvicorn $*" >> "{log}"\n')

    env = {
        "PATH": f"{tmp_path}:/usr/bin:/bin",
    }
    if env_overrides:
        env.update(env_overrides)

    proc = subprocess.run(
        [SH, str(ENTRYPOINT), *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )
    if proc.returncode != 0:
        # Surface what went wrong instead of a bare exit code.
        raise AssertionError(
            f"exit {proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    body = log.read_text(encoding="utf-8") if log.exists() else ""
    return proc.returncode, body


def test_serve_runs_migrations_then_uvicorn(tmp_path) -> None:
    rc, log = _run(tmp_path, "serve")
    assert rc == 0, f"exit {rc}"
    lines = [ln for ln in log.splitlines() if ln.strip()]
    assert lines[0].startswith("alembic upgrade head")
    assert any(ln.startswith("uvicorn app.main:app") for ln in lines)


def test_serve_skips_migrations_when_env_set(tmp_path) -> None:
    rc, log = _run(tmp_path, "serve", env_overrides={"SKIP_MIGRATIONS": "1"})
    assert rc == 0
    lines = [ln for ln in log.splitlines() if ln.strip()]
    # No alembic line; uvicorn still ran.
    assert not any(ln.startswith("alembic") for ln in lines), lines
    assert any(ln.startswith("uvicorn app.main:app") for ln in lines)


def test_migrate_runs_alembic_and_exits(tmp_path) -> None:
    rc, log = _run(tmp_path, "migrate")
    assert rc == 0
    lines = [ln for ln in log.splitlines() if ln.strip()]
    assert len(lines) == 1
    assert lines[0] == "alembic upgrade head"


def test_serve_respects_workers_and_port(tmp_path) -> None:
    rc, log = _run(
        tmp_path, "serve",
        env_overrides={"SKIP_MIGRATIONS": "1", "WORKERS": "4", "PORT": "9000"},
    )
    assert rc == 0
    uvicorn_lines = [ln for ln in log.splitlines() if ln.startswith("uvicorn")]
    assert len(uvicorn_lines) == 1
    assert "--workers 4" in uvicorn_lines[0]
    assert "--port 9000" in uvicorn_lines[0]
    assert "--proxy-headers" in uvicorn_lines[0]


def test_unknown_command_is_execed(tmp_path) -> None:
    """A pass-through for `docker run ... <anything>` style debugging."""
    rc, log = _run(tmp_path, "echo", "hello")
    assert rc == 0
    # `echo hello` writes to stdout, not the alembic/uvicorn stubs.
    assert log == ""
