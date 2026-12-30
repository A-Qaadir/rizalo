# ADR-0003: Sandbox hardening invariants are test-asserted

**Status:** Accepted
**Date:** 2026-12-30
**Supersedes:** none (companion to [ADR-0002](0002-sandbox-isolation-technology.md))

## Context

ADR-0002 picked rootless Docker as the sandbox technology and
enumerated the Docker flags that enforce the security model
(`--network=none`, `--read-only`, `--cap-drop=ALL`,
`--security-opt=no-new-privileges`, `--user 65534:65534`, memory/pids
caps, walltime). Those flags live in one method of one Python file
(`app/sandbox/docker_backend.py::DockerSandbox.run`). A misguided
"fix" — removing `--read-only` to debug a flaky test, adding
`--cap-add=SYS_PTRACE` to attach a profiler, flipping
`--network=host` to pull a package — would silently weaken
every tenant's sandbox and nothing would stop it from merging. Flag
review inside a code review is unreliable; a human reviewer who has
not just read ADR-0002 will miss the flip.

CLAUDE.md §2 (the golden rule) applies to the platform's own security
as much as to the user code it fixes: *demonstrate* that the
invariants hold.

## Decision

Every ADR-0002 invariant is encoded as a Docker-gated test that runs
inside the real sandbox and observes whether the invariant holds. The
suite lives at `backend/tests/test_sandbox_hardening.py` and covers,
minimally:

1. **No outbound network**: `wget` to a public IP fails.
2. **Read-only rootfs**: writes to `/` fail; the `/tmp` tmpfs allows
   bounded writes.
3. **Non-root process**: `id -u` returns `65534`.
4. **Memory cap**: a Python allocation above the cap is OOM-killed
   before completing.
5. **Walltime**: a `sleep` past the budget returns
   `killed_by="walltime"` (not a silent survivor).
6. **Workspace read-only mount**: writes under `/workspace` fail and
   the host directory is unchanged.
7. **No new privileges**: `setuid(0)` from the nobody user does not
   yield uid 0.

The tests are skipped when Docker is unreachable (same gate the other
Docker-touching tests use), so local test-only developers aren't
blocked; CI jobs that have Docker available must run them.

## Consequences

**Good**
- A loosening change fails these tests immediately. The PR author has
  to explicitly and visibly either justify the change (update ADR-0002
  and this suite) or revert.
- The suite doubles as runtime documentation of what the sandbox
  guarantees.
- The tests are cheap (~1s each) and bounded (walltimes ≤ 15s).

**Costs**
- Each new hardening invariant now has two homes (the flag in
  `docker_backend.py` and the probe here). Both must move together.
- The tests need a working Docker daemon. Pure unit-test
  environments skip them.

## Alternatives considered

- **Review discipline alone**: already shown insufficient in practice.
- **Static-analysis rule that forbids flag removal**: brittle; a rule
  that greps for exact strings is easy to work around and does not
  observe real runtime behaviour.
- **External sandbox-escape scanners**: valuable later, but heavier
  than this in-repo guard and do not catch a regression as fast.

## Follow-ups

- Expand coverage for `--pids-limit` once a reliable fork-bomb probe
  is small enough to ship in the hardened image.
- Add a signed "sandbox invariants proof" report to each release
  decision once Phase 7b stands up the GitHub Action.
