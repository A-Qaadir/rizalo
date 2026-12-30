"""Rootless-Docker sandbox backend.

Hardening (per ADR-0002 / docs/security/sandbox-design.md):

- ``--network=none``          no outbound traffic from inside the container.
- ``--read-only``             container rootfs is read-only. A writable
                              tmpfs at /tmp gives room for scratch.
- ``--cap-drop=ALL``          no Linux capabilities.
- ``--security-opt=no-new-privileges``  setuid binaries cannot gain
                              privileges inside.
- ``--user 65534:65534``      nobody:nogroup; no root inside.
- ``--pids-limit``            fork-bomb cap.
- ``--memory``/``--memory-swap``  hard RAM cap (kernel OOM-kills on breach).
- ``--cpus``                  CPU cap enforced by the kernel scheduler.
- ``--tmpfs /tmp:...``        writable scratch bounded by `memory_mb/2`.
- Workspace mounted as read-only at /workspace.
- No ``--privileged``, no socket mounts, no bind to /var/run/docker.sock.

The runner never pulls images at run time; the Phase-5 image is built
once via ``ensure_runner_image()`` and reused.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import structlog

from app.sandbox.base import (
    SandboxBackend,
    SandboxError,
    SandboxResult,
    SandboxSpec,
)

logger = structlog.get_logger(__name__)

RUNNER_IMAGE = "rizalo/runner:py312-pytest1"

_DOCKERFILE = """
FROM python:3.12-alpine
# pytest is installed BUILD-TIME so the sandbox can run tests without network.
RUN pip install --no-cache-dir pytest==8.4.1
RUN addgroup -g 65534 -S nogroup || true \\
 && adduser -D -H -u 65534 -G nogroup -s /sbin/nologin nobody || true
WORKDIR /workspace
USER 65534:65534
CMD ["/bin/sh"]
"""


class DockerSandbox(SandboxBackend):
    name = "docker"

    def __init__(
        self,
        docker_binary: str | None = None,
        *,
        image: str = RUNNER_IMAGE,
    ) -> None:
        self._docker = docker_binary or shutil.which("docker") or "docker"
        self._image = image

    # ---- availability ----

    def available(self) -> bool:
        try:
            subprocess.run(
                [self._docker, "version", "--format", "{{.Server.Version}}"],
                check=True,
                capture_output=True,
                text=True,
                timeout=5,
            )
            return True
        except (FileNotFoundError, subprocess.SubprocessError):
            return False

    def ensure_runner_image(self) -> None:
        """Build the runner image if it is not already present.

        Phase 5 chooses "build on first use" over "pull from registry"
        so we never depend on a public image at run time.
        """
        inspect = subprocess.run(
            [self._docker, "image", "inspect", self._image],
            capture_output=True,
            text=True,
        )
        if inspect.returncode == 0:
            return

        with tempfile.TemporaryDirectory(prefix="rizalo-runner-build-") as d:
            (Path(d) / "Dockerfile").write_text(_DOCKERFILE)
            build = subprocess.run(
                [self._docker, "build", "-t", self._image, "--quiet", d],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if build.returncode != 0:
                raise SandboxError(
                    f"runner image build failed: {build.stderr[:400]}"
                )
            logger.info("sandbox_image_built", image=self._image)

    # ---- execution ----

    def run(self, spec: SandboxSpec) -> SandboxResult:
        if spec.image != self._image:
            # Phase 5 restricts to the one hardened image; later a per-tenant
            # allowlist lives in config. Refuse early rather than quietly
            # running something we did not build.
            raise SandboxError(
                f"image {spec.image!r} is not the allowlisted runner {self._image!r}"
            )
        if not spec.command:
            raise SandboxError("spec.command must have at least one argv element")

        self.ensure_runner_image()

        limits = spec.limits
        tmpfs_mb = max(16, limits.memory_mb // 2)

        # Name the container so we can actually `docker kill` it on walltime.
        # Without --name, a Python SIGKILL of the CLI leaves the container
        # running on the daemon until it finishes on its own — walltime
        # becomes cosmetic.
        container_name = f"rizalo-sb-{uuid.uuid4().hex}"

        cmd: list[str] = [
            self._docker,
            "run",
            "--rm",
            "--name", container_name,
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user", "65534:65534",
            "--pids-limit", str(limits.pids),
            "--memory", f"{limits.memory_mb}m",
            "--memory-swap", f"{limits.memory_mb}m",  # disables swap
            "--cpus", str(limits.cpu_count),
            "--tmpfs", f"/tmp:rw,noexec,nosuid,size={tmpfs_mb}m",
        ]

        if spec.workspace is not None:
            abs_ws = spec.workspace.resolve()
            if not abs_ws.is_dir():
                raise SandboxError(f"workspace is not a directory: {abs_ws}")
            cmd += ["-v", f"{abs_ws.as_posix()}:/workspace:ro"]

        workdir = spec.cwd or ("/workspace" if spec.workspace else "/")
        cmd += ["-w", workdir]

        for k, v in spec.env.items():
            if not _is_safe_env_key(k):
                raise SandboxError(f"unsafe env var name: {k!r}")
            cmd += ["-e", f"{k}={v}"]

        cmd += [self._image, *spec.command]

        logger.info(
            "sandbox_run_start",
            kind=spec.kind,
            command=spec.command,
            limits_memory_mb=limits.memory_mb,
            walltime=limits.walltime_seconds,
        )
        started = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=limits.walltime_seconds,
                env={"PATH": os.environ.get("PATH", "")},
            )
        except subprocess.TimeoutExpired as exc:
            duration = time.monotonic() - started
            # The CLI we just SIGKILLed does NOT stop the container on the
            # daemon — it keeps running until it finishes on its own. We
            # must actively `docker kill` it, or walltime is a lie.
            self._force_kill_container(container_name)
            logger.warning(
                "sandbox_run_walltime",
                kind=spec.kind,
                duration=duration,
                container=container_name,
            )
            stdout = (exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or ""))
            stderr = (exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or ""))
            stdout, stderr, truncated = _truncate_output(stdout, stderr, limits.output_bytes)
            return SandboxResult(
                exit_code=-1,
                stdout=stdout,
                stderr=stderr,
                duration_seconds=duration,
                killed_by="walltime",
                output_truncated=truncated,
            )
        except FileNotFoundError as exc:
            raise SandboxError("docker is not installed on PATH") from exc

        duration = time.monotonic() - started
        stdout, stderr, truncated = _truncate_output(
            proc.stdout, proc.stderr, limits.output_bytes
        )

        killed_by: str | None = None
        # Docker reports 137 (128+9) when the kernel OOM-killed the container,
        # and 139 for SIGSEGV. Distinguish OOM from a normal non-zero exit.
        if proc.returncode == 137:
            killed_by = "oom"
        elif _looks_like_pids_cap(stderr):
            killed_by = "pids"

        logger.info(
            "sandbox_run_end",
            kind=spec.kind,
            exit_code=proc.returncode,
            duration=duration,
            killed_by=killed_by,
        )
        return SandboxResult(
            exit_code=proc.returncode,
            stdout=stdout,
            stderr=stderr,
            duration_seconds=duration,
            killed_by=killed_by,
            output_truncated=truncated,
        )

    def _force_kill_container(self, name: str) -> None:
        """Best-effort `docker kill` + wait for removal. Never raises:
        a walltime path must always return a SandboxResult."""
        try:
            subprocess.run(
                [self._docker, "kill", name],
                capture_output=True,
                text=True,
                timeout=10,
            )
        except (subprocess.SubprocessError, FileNotFoundError) as exc:
            logger.warning("sandbox_force_kill_failed", container=name, error=str(exc))
            return
        # With --rm, Docker removes the container after it exits. Poll briefly
        # so a caller that inspects `docker ps` right after sees it gone.
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            r = subprocess.run(
                [self._docker, "inspect", "--format", "{{.State.Running}}", name],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if r.returncode != 0:  # container no longer exists
                return
            if r.stdout.strip() == "false":
                return
            time.sleep(0.1)


# ---- helpers ----


def _truncate_output(stdout: str, stderr: str, cap: int) -> tuple[str, str, bool]:
    truncated = False
    if len(stdout) > cap:
        stdout = stdout[:cap] + f"\n[truncated to {cap} bytes]"
        truncated = True
    if len(stderr) > cap:
        stderr = stderr[:cap] + f"\n[truncated to {cap} bytes]"
        truncated = True
    return stdout, stderr, truncated


def _looks_like_pids_cap(stderr: str) -> bool:
    s = stderr.lower()
    return "fork" in s and ("resource" in s or "retry" in s)


def _is_safe_env_key(key: str) -> bool:
    if not key or not key[0].isalpha():
        return False
    return all(c.isalnum() or c == "_" for c in key)
