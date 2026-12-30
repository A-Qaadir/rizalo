"""Sandbox types + protocol.

The surface stays narrow on purpose: a backend takes a SandboxSpec
(what to run, with what caps) and returns a SandboxResult (what
happened). Streaming logs, interactive shells and GPU access land
behind the same protocol when there's a concrete use case for them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class SandboxLimits:
    """Resource caps enforced by the backend.

    All fields are HARD limits — a job that exceeds them is killed and
    the result's `killed_by` tells you which cap tripped.
    """

    memory_mb: int = 512
    cpu_count: float = 1.0
    pids: int = 128
    walltime_seconds: int = 60
    # Max bytes of stdout + stderr retained; excess is truncated with a
    # one-line marker. Prevents a chatty job from exhausting the API pod's RAM.
    output_bytes: int = 256 * 1024


@dataclass(frozen=True)
class SandboxSpec:
    """A single sandboxed execution."""

    # Image reference. For Phase 5 we build a local image once and reuse
    # it; the backend never pulls from a public registry at run time.
    image: str

    # argv, passed as docker CMD. First element is the executable.
    command: list[str]

    # Host directory mounted read-only at /workspace inside the container.
    # Typically the cloned revision path.
    workspace: Path | None = None

    # Working directory inside the container. If workspace is given but
    # cwd is None, defaults to /workspace.
    cwd: str | None = None

    # Environment variables set inside the container. Only the keys
    # named here are set; the backend does not inherit the host env.
    env: dict[str, str] = field(default_factory=dict)

    limits: SandboxLimits = field(default_factory=SandboxLimits)

    # Optional label for audit/log lines — "test_run", "repair_candidate", etc.
    kind: str = "exec"


@dataclass(frozen=True)
class SandboxResult:
    exit_code: int
    stdout: str
    stderr: str
    duration_seconds: float
    # Populated only when the backend had to kill the container:
    # "walltime", "oom", "pids", or None on a clean exit.
    killed_by: str | None = None
    # True iff stdout+stderr were truncated to fit `output_bytes`.
    output_truncated: bool = False


class SandboxError(RuntimeError):
    """Backend-level failure (image missing, daemon unreachable, etc.).

    A SandboxResult with a non-zero exit code is NOT an error — the job
    ran, it just failed. SandboxError is raised only when the sandbox
    itself could not run the job.
    """


class SandboxTimeout(SandboxError):
    """The job exceeded ``limits.walltime_seconds`` and had to be killed.

    Also returned as a SandboxResult with killed_by="walltime" when the
    backend prefers to report the outcome rather than raise.
    """


class SandboxBackend(Protocol):
    name: str

    def run(self, spec: SandboxSpec) -> SandboxResult:
        """Execute ``spec`` and return the outcome. Never raises on
        non-zero exit codes; only on infrastructure failures."""
        ...

    def available(self) -> bool:
        """Return True iff the backend is usable right now (daemon up,
        image present or buildable)."""
        ...
