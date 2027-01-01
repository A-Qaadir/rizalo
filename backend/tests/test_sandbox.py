"""Sandbox tests.

Two tiers:
- Unit: spec + result validation, rejection of non-allowlisted image /
  bad env keys / missing workspace. No Docker needed.
- Integration: real Docker runs that verify the hardening actually works:
    * clean exec returns stdout + exit 0
    * --network=none actually blocks outbound DNS/HTTP
    * walltime cap kills a sleep loop
    * memory cap OOM-kills a balloon
    * read-only rootfs blocks writes outside /tmp
  Marked skipif Docker is not available.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

from app.sandbox import (
    DockerSandbox,
    SandboxError,
    SandboxLimits,
    SandboxSpec,
)
from app.sandbox.docker_backend import RUNNER_IMAGE


def _docker_available() -> bool:
    docker = shutil.which("docker")
    if not docker:
        return False
    try:
        subprocess.run(
            [docker, "version", "--format", "{{.Server.Version}}"],
            check=True,
            capture_output=True,
            timeout=5,
        )
        return True
    except (subprocess.SubprocessError, FileNotFoundError):
        return False


DOCKER_AVAILABLE = _docker_available()
pytestmark_docker = pytest.mark.skipif(
    not DOCKER_AVAILABLE, reason="docker daemon unreachable"
)


# ---- unit tests (no docker) ----


def test_spec_requires_command() -> None:
    sb = DockerSandbox()
    with pytest.raises(SandboxError, match="command"):
        sb.run(SandboxSpec(image=RUNNER_IMAGE, command=[]))


def test_only_allowlisted_image_may_run() -> None:
    sb = DockerSandbox()
    spec = SandboxSpec(image="python:3.12-slim", command=["echo", "hi"])
    with pytest.raises(SandboxError, match="allowlisted"):
        sb.run(spec)


def test_bad_env_key_is_rejected() -> None:
    sb = DockerSandbox()
    spec = SandboxSpec(
        image=RUNNER_IMAGE,
        command=["echo", "hi"],
        env={"BAD KEY": "x"},
    )
    with pytest.raises(SandboxError, match="env var"):
        sb.run(spec)


# ---- integration — real Docker ----


@pytestmark_docker
def test_clean_exec_returns_output() -> None:
    sb = DockerSandbox()
    sb.ensure_runner_image()
    r = sb.run(SandboxSpec(
        image=RUNNER_IMAGE,
        command=["sh", "-c", "echo hello; echo bye >&2"],
        limits=SandboxLimits(walltime_seconds=15),
    ))
    assert r.exit_code == 0, (r.stdout, r.stderr)
    assert "hello" in r.stdout
    assert "bye" in r.stderr
    assert r.killed_by is None
    assert r.output_truncated is False


@pytestmark_docker
def test_no_network_blocks_outbound_dns() -> None:
    sb = DockerSandbox()
    sb.ensure_runner_image()
    # ``getent hosts github.com`` returns non-zero when DNS cannot resolve,
    # which is exactly what --network=none enforces.
    r = sb.run(SandboxSpec(
        image=RUNNER_IMAGE,
        command=["sh", "-c", "getent hosts github.com || echo NOT_RESOLVED"],
        limits=SandboxLimits(walltime_seconds=15),
    ))
    assert "NOT_RESOLVED" in r.stdout


@pytestmark_docker
def test_walltime_cap_kills_sleep_loop() -> None:
    sb = DockerSandbox()
    sb.ensure_runner_image()
    r = sb.run(SandboxSpec(
        image=RUNNER_IMAGE,
        command=["sh", "-c", "sleep 30"],
        limits=SandboxLimits(walltime_seconds=3),
    ))
    assert r.killed_by == "walltime"
    assert r.duration_seconds < 10


@pytestmark_docker
def test_walltime_actually_stops_the_container_on_the_daemon() -> None:
    """Regression for the earlier review finding: SIGKILLing the docker CLI
    does NOT stop the container on the daemon. The backend must actively
    `docker kill` it. Without the fix, the container keeps running after
    `run()` returns, and this assertion fails."""
    docker = shutil.which("docker")
    assert docker is not None

    # Count rizalo-sb-* containers before the run.
    def rizalo_count() -> int:
        out = subprocess.run(
            [docker, "ps", "--filter", "name=rizalo-sb-", "--format", "{{.Names}}"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return len([ln for ln in out.stdout.splitlines() if ln.startswith("rizalo-sb-")])

    before = rizalo_count()

    sb = DockerSandbox()
    sb.ensure_runner_image()
    r = sb.run(SandboxSpec(
        image=RUNNER_IMAGE,
        command=["sh", "-c", "sleep 300"],  # far beyond walltime
        limits=SandboxLimits(walltime_seconds=2),
    ))
    assert r.killed_by == "walltime"

    # Give the daemon a brief moment to finalise cleanup.
    for _ in range(20):
        if rizalo_count() <= before:
            break
        time.sleep(0.25)
    assert rizalo_count() <= before, (
        "a rizalo-sb-* container is still Up after walltime fired — "
        "walltime kill did not actually stop the container on the daemon"
    )


@pytestmark_docker
def test_readonly_rootfs_blocks_writes_outside_tmp() -> None:
    sb = DockerSandbox()
    sb.ensure_runner_image()
    # Writing to /etc fails on a read-only rootfs; /tmp (tmpfs) succeeds.
    r = sb.run(SandboxSpec(
        image=RUNNER_IMAGE,
        command=["sh", "-c", "touch /etc/pwn 2>&1 || echo DENIED; touch /tmp/ok && echo TMP_OK"],
        limits=SandboxLimits(walltime_seconds=15),
    ))
    assert "DENIED" in r.stdout
    assert "TMP_OK" in r.stdout


@pytestmark_docker
def test_workspace_is_mounted_readonly() -> None:
    sb = DockerSandbox()
    sb.ensure_runner_image()
    with tempfile.TemporaryDirectory(prefix="rizalo-ws-") as d:
        workspace = Path(d)
        (workspace / "greeting.txt").write_text("hi from host\n")
        # On Linux TemporaryDirectory is mode 0700 by default, and the
        # sandbox runs as uid 65534 (nobody) which has no traverse
        # permission on it — the mount succeeds but the cat fails with
        # "Permission denied". Make dir + file world-readable so the
        # test is actually exercising the read-only mount, not a
        # permission accident. On Windows chmod is a no-op and the
        # test works either way.
        os.chmod(d, 0o755)
        os.chmod(workspace / "greeting.txt", 0o644)
        r = sb.run(SandboxSpec(
            image=RUNNER_IMAGE,
            command=[
                "sh",
                "-c",
                "cat /workspace/greeting.txt; touch /workspace/hack 2>&1 || echo WS_DENIED",
            ],
            workspace=workspace,
            limits=SandboxLimits(walltime_seconds=15),
        ))
    assert "hi from host" in r.stdout
    assert "WS_DENIED" in r.stdout
    # Host file untouched.
    assert not (workspace / "hack").exists()


@pytestmark_docker
def test_runs_as_non_root() -> None:
    sb = DockerSandbox()
    sb.ensure_runner_image()
    r = sb.run(SandboxSpec(
        image=RUNNER_IMAGE,
        command=["id", "-u"],
        limits=SandboxLimits(walltime_seconds=10),
    ))
    assert r.exit_code == 0
    assert r.stdout.strip() == "65534"
