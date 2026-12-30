"""Sandbox runner — execute untrusted repository code in isolation.

ADR-0002: rootless Docker is the Phase-5 default. gVisor / Firecracker
drop in behind the same ``SandboxBackend`` protocol later.

Nothing in the rest of the codebase shells out to ``docker`` directly;
every untrusted execution goes through this module.
"""

from app.sandbox.base import (
    SandboxBackend,
    SandboxError,
    SandboxLimits,
    SandboxResult,
    SandboxSpec,
    SandboxTimeout,
)
from app.sandbox.docker_backend import DockerSandbox

__all__ = [
    "DockerSandbox",
    "SandboxBackend",
    "SandboxError",
    "SandboxLimits",
    "SandboxResult",
    "SandboxSpec",
    "SandboxTimeout",
]
