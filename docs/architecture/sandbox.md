# Sandbox — summary

**Status:** Phase 2 draft. Full design in `docs/security/sandbox-design.md`. Mechanism choice in ADR-0002.

## One-line stance

Untrusted repository code never executes on the host or inside a platform service. Each execution happens in a **disposable, resource-capped, network-isolated** sandbox launched for that job and torn down after.

## Backend (Phase 5)

Rootless Docker + a `seccomp` profile + `cgroups v2` limits + `--network=none` + ephemeral writable overlay + `tmpfs /tmp`. **Never** mounts the host Docker socket. See ADR-0002 for alternatives considered (gVisor, Firecracker, Podman).

## Interface

```python
class Sandbox(Protocol):
    async def prepare(self, profile: SandboxProfile) -> SandboxHandle: ...
    async def write(self, handle, path, contents): ...        # repo files, patch
    async def run(self, handle, cmd, *, env, deadline_s) -> RunResult: ...
    async def read(self, handle, path, max_bytes) -> bytes: ...
    async def destroy(self, handle): ...
```

Profiles cap CPU, memory, disk, PIDs, open files, wall-clock time. Network defaults to `none`; profile may allow a *named egress set* (e.g., package index) with per-host allowlist and TLS pinning. The sandbox profile is part of every job record for audit.
