"""Phase 7a \u2014 Sandbox hardening verification.

Each ADR-0002 invariant is encoded as a test that RUNS inside the
sandbox and observes whether the restriction holds. The point is
documentary too: these tests fail loudly the day a misguided change
loosens a security flag.

Docker-gated: skipped when the daemon is unreachable.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from app.sandbox import DockerSandbox
from app.sandbox.base import SandboxLimits, SandboxSpec


def _docker_available() -> bool:
    docker = shutil.which("docker")
    if not docker:
        return False
    try:
        subprocess.run(
            [docker, "version", "--format", "{{.Server.Version}}"],
            check=True, capture_output=True, timeout=5,
        )
        return True
    except (subprocess.SubprocessError, FileNotFoundError):
        return False


pytestmark = pytest.mark.skipif(
    not _docker_available(), reason="docker unreachable"
)


@pytest.fixture(scope="module")
def sandbox() -> DockerSandbox:
    sb = DockerSandbox()
    sb.ensure_runner_image()
    return sb


def _run(sb: DockerSandbox, argv: list[str], *, walltime: int = 10, workspace: Path | None = None):
    return sb.run(SandboxSpec(
        image=sb._image,
        command=argv,
        workspace=workspace,
        limits=SandboxLimits(walltime_seconds=walltime, memory_mb=128),
        kind="hardening_probe",
    ))


# ---- invariant: no network ----


def test_hardening_blocks_outbound_network(sandbox) -> None:
    """--network=none: a DNS lookup or raw-IP probe must fail inside."""
    r = _run(sandbox, ["sh", "-c", "wget -q --timeout=3 --tries=1 https://1.1.1.1 -O /tmp/x; echo EXIT=$?"])
    assert "EXIT=0" not in r.stdout, "wget succeeded inside --network=none"


# ---- invariant: read-only rootfs ----


def test_hardening_rootfs_is_read_only(sandbox) -> None:
    """--read-only: writing to / fails; /tmp (tmpfs) succeeds."""
    r = _run(sandbox, ["sh", "-c", "touch /root_marker 2>&1; echo ROOT_EXIT=$?"])
    assert "ROOT_EXIT=0" not in r.stdout, "touch succeeded on read-only rootfs"

    r = _run(sandbox, ["sh", "-c", "touch /tmp/scratch && echo TMP_OK"])
    assert "TMP_OK" in r.stdout, f"tmpfs /tmp not writable: {r.stdout}"


# ---- invariant: dropped privileges ----


def test_hardening_runs_as_nobody(sandbox) -> None:
    """--user 65534:65534 means the process sees uid=65534."""
    r = _run(sandbox, ["id", "-u"])
    assert r.stdout.strip() == "65534", f"unexpected uid: {r.stdout!r}"


# ---- invariant: memory cap ----


def test_hardening_memory_cap_kills_hog(sandbox) -> None:
    """--memory 128m: python trying to allocate ~256MB is OOM-killed."""
    # Allocate 256MB in 1MB chunks; the kernel should OOM-kill long
    # before the loop finishes.
    script = (
        "python -c 'a=[];"
        "import sys;"
        "[a.append(bytearray(1<<20)) for _ in range(256)];"
        "print(\"ALLOC_DONE\")'"
    )
    r = _run(sandbox, ["sh", "-c", script], walltime=15)
    assert "ALLOC_DONE" not in r.stdout, "memory cap failed to kill 256MB allocation"


# ---- invariant: walltime ----


def test_hardening_walltime_kills_sleeper(sandbox) -> None:
    """A sleep well past the walltime budget gets docker-killed."""
    r = _run(sandbox, ["sh", "-c", "sleep 15; echo SURVIVED"], walltime=2)
    assert r.killed_by == "walltime", f"expected walltime kill, got killed_by={r.killed_by}, exit={r.exit_code}"
    assert "SURVIVED" not in r.stdout


# ---- invariant: workspace is read-only ----


def test_hardening_workspace_mount_is_read_only(sandbox, tmp_path: Path) -> None:
    """A mounted workspace sits on a RO bind; writes inside must fail."""
    (tmp_path / "existing.txt").write_text("hello\n")
    r = _run(
        sandbox,
        ["sh", "-c", "echo w > /workspace/attempted_write 2>&1; echo WS_EXIT=$?"],
        workspace=tmp_path,
    )
    assert "WS_EXIT=0" not in r.stdout
    # And the host file stays as it was.
    assert (tmp_path / "existing.txt").read_text() == "hello\n"
    assert not (tmp_path / "attempted_write").exists()


# ---- invariant: no new privileges ----


def test_hardening_blocks_suid_escalation(sandbox) -> None:
    """--security-opt=no-new-privileges + no capabilities means setuid
    binaries cannot be used to become root. We can't ship a setuid
    binary in the hardened image (it strips caps), but we can at least
    confirm the current process has no effective caps."""
    # The image is python-alpine; capsh isn't there. Fall back to a
    # proof-by-syscall: setuid(0) from a non-root user fails with
    # EPERM, and with no_new_privileges the kernel never grants it.
    r = _run(
        sandbox,
        [
            "python", "-c",
            "import ctypes; "
            "libc = ctypes.CDLL(None); "
            "rc = libc.setuid(0); "
            "print('SETUID_RC=%d' % rc)",
        ],
    )
    # setuid(0) from uid 65534 must return -1 (EPERM); either way,
    # we must NOT see SETUID_RC=0 which would mean we became root.
    assert "SETUID_RC=0" not in r.stdout, "setuid(0) succeeded \u2014 no_new_privileges broken"
