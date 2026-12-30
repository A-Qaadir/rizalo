# Sandbox design

**Status:** Phase 2 draft. Default mechanism recorded in ADR-0002.

## Goals

- Untrusted repo code runs in isolation from host, platform services, other sandboxes, and other tenants.
- No host-wide escape via kernel, device, or network.
- Resource-capped (CPU, memory, disk, PIDs, open files, wall-clock).
- Reproducible: same inputs produce the same artifacts bit-for-bit as far as the toolchain allows.

## Non-goals

- Not a shared-machine OS sandbox for the user — RIZALO's sandboxes are for job execution, not for the developer's own workflow.

## Default mechanism (Phase 5): rootless Docker + seccomp + gVisor-ready seam

1. Each job gets a fresh container built from a pinned base image per language.
2. `--user` non-root; container runs with a disposable UID mapped via user namespaces.
3. `--network=none` unless the profile explicitly allows named egress hosts (and then via an outbound proxy, not direct).
4. `--read-only` root filesystem; writable paths are tmpfs: `/tmp`, `/workspace`.
5. Seccomp profile denies `ptrace`, `keyctl`, `clone3(CLONE_NEWUSER)`, kernel-module ops, raw I/O.
6. cgroups v2 limits: CPU quota, RAM, PIDs, swap disabled.
7. No host mounts other than the workspace overlay and a read-only toolchain layer.
8. **No Docker socket mount. No access to the Docker API from inside.**
9. `--init` for reaping; process tree killed on timeout.

The runtime interface in `backend/app/sandbox/interface.py` allows swapping to gVisor (`runsc`) or Firecracker in Phase 8 without caller changes (ADR-0002 keeps both options open).

## Profiles

| Profile | Purpose | Network | CPU | Memory | Walltime |
| --- | --- | --- | --- | --- | --- |
| `scan-light` | AST/parse helpers | none | 1 core | 1 GB | 2 min |
| `test-standard` | pytest/jest/vitest | none | 2 cores | 2 GB | 10 min |
| `test-heavy` | build + tests | none | 4 cores | 4 GB | 20 min |
| `security-standard` | Semgrep | none | 1 core | 1 GB | 5 min |
| `repair-standard` | apply patch + tests | named-egress: package indexes | 2 cores | 2 GB | 15 min |
| `verifier-standard` | independent verification | named-egress: package indexes | 2 cores | 2 GB | 20 min |

Named egress uses an outbound proxy with a per-profile host allowlist and TLS pinning.

## Immutable toolchain layers

Per-language base images built nightly, SBOM'd, signed. The image digest is part of every job record so re-running a job is reproducible.

## Package fetch

When a profile allows package-index egress:
- An allowlist of hosts.
- Mirroring proxy caches artifacts for reproducibility.
- Integrity checks against lockfile hashes.

## Verifier independence

- Verifier profile uses a **separate pool** of sandbox hosts.
- Verifier never sees the generator's prompt log.
- Verifier runs tests selected from its *own* change-impact graph.

## Testing the sandbox itself

Phase 8 includes a dedicated escape-attempt corpus covering:
- Kernel surface abuse.
- Device/file descriptor leaks.
- Network sidechannels.
- Timing/side-channel information leakage between sandboxes on the same host.

Results are published in `research/results/sandbox/`.
