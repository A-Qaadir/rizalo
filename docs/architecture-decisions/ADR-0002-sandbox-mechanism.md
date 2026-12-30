# ADR-0002 — Sandbox isolation mechanism

- **Status:** Accepted (Phase 2). Supersedes the sandbox deferral in ADR-0001.
- **Date:** 2026-12-30

## Context

RIZALO runs untrusted repository code to execute tests, generate repair candidates, and verify them. The isolation mechanism must be portable across local dev, self-hosted, and cloud, and cheap enough per job to be viable at the vertical-slice scale. Four options were on the table: rootless Docker (with seccomp + cgroups), gVisor (`runsc`), Firecracker microVMs, Podman rootless. Docker is not currently on the development machine.

## Decision

**Phase 5 default: rootless Docker with a hardened profile.** The sandbox interface (`backend/app/sandbox/interface.py`) exposes an abstract `Sandbox` protocol; a `gvisor` backend and a `firecracker` backend are allowed as drop-in alternatives (Phase 8). The backend is configurable per deployment.

Key configuration:

- `--user` non-root; UID mapped via user namespaces.
- `--network=none` unless the profile explicitly allows named egress via an outbound proxy.
- `--read-only` root + tmpfs overlays for `/tmp` and `/workspace`.
- Pinned seccomp profile denying `ptrace`, `keyctl`, `clone3(CLONE_NEWUSER)`, kernel-module ops, raw I/O, mount, swapon/off.
- cgroups v2 limits per profile.
- No Docker socket mount at any time.

## Alternatives considered

| Option | Why not (yet) |
| --- | --- |
| **gVisor (runsc)** | Strong kernel-surface reduction; adoption friction on Windows dev machines; measured overhead on compile-heavy tests needs more data. **Kept as a drop-in Phase 8 backend.** |
| **Firecracker microVMs** | Best isolation; infra complexity (KVM access, orchestration). Future candidate for the cloud control-plane variant. |
| **Podman rootless** | Compatible interface, no daemon. Viable alternative; chosen Docker for the broader local-dev ecosystem already using it. Easy swap via the sandbox interface. |

## Consequences

- Phase 4 Docker Compose must ship Docker + the hardened profile + the mirroring egress proxy for repair/verifier.
- Developers without Docker see a clear error pointing to `scripts/install-docker.md`.
- The sandbox interface stays abstract so the gVisor/Firecracker path is a configuration decision, not a rewrite.
- Phase 8 includes a sandbox-escape corpus and publishes results in `research/results/sandbox/`.

## Reversibility

Changing the default backend is a configuration change + migration of the toolchain images. No data migration required.
