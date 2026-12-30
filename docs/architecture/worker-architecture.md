# Worker architecture

**Status:** Phase 2 draft.

Workers are bounded jobs. Each role gets its own queue; one role per worker process in production.

## Job lifecycle

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Running: worker picks up
    Queued --> Cancelled: user cancels
    Running --> Completed: success
    Running --> Failed: unhandled error
    Running --> TimedOut: deadline
    Running --> Cancelled: user cancels
    Failed --> Queued: retry (bounded)
    TimedOut --> Queued: retry (bounded)
```

## Job record

Every job persists:

- `id`, `tenant_id`, `project_id`, `kind` (role), `inputs` (JSON), `state`, `attempt`.
- `started_at`, `finished_at`, `duration_ms`.
- `correlation_id` (propagates to logs, AI adapter, sandbox).
- `outputs_ref` (object-storage key for large payloads).
- `error` (typed).
- `cancellation_requested_at`.

## Roles

| Role | Trigger | Sandbox? | Typical duration |
| --- | --- | --- | --- |
| scan | repo register, webhook push | no | seconds–minutes |
| parse | after scan | no | seconds |
| test | user, repair, verifier | **yes** | seconds–minutes |
| security | after scan, user | **yes** (for runtime scans) | seconds |
| repair | user-approved plan | **yes** | minutes |
| verifier | after repair | **yes** (separate pool) | minutes |
| memory | after investigation/repair | no | seconds |
| risk | nightly + on commit | no | seconds |
| investigation | investigation open | no (reads) | seconds |

## Timeouts, retries, cancellation

- **Hard timeout** per role; recorded in config.
- **Retry policy**: at most 2 retries for transient errors (DB deadlock, provider 5xx). Zero retries for logic errors.
- **Cancellation** is cooperative. Workers check a flag at safe points and emit an audit entry on cancel.
- **Idempotency.** Each job carries an `idempotency_key`; repeated submissions return the existing job.

## Progress reporting

Workers call `job.update_progress(stage, done, total)` which emits WebSocket events on the API gateway. Progress is **informational**, not load-bearing for correctness.

## Resource isolation

- CPU and memory limits per role, enforced by the orchestrator.
- Workers that touch untrusted code **never** run the untrusted code themselves — they launch a sandbox (see `docs/security/sandbox-design.md`).

## Error classification

| Class | Retry? | Example | UX |
| --- | --- | --- | --- |
| Transient | yes | Network, DB deadlock | Show progress; auto-retry. |
| Input | no | Bad config, missing file | Mark failed with reason. |
| Sandbox | no | OOM in sandbox, timeout | Mark failed; include limits. |
| Provider | retry/fallback | AI 429/5xx | Use fallback or degrade. |
| Bug | no | Uncaught exception | Alert + capture. |

## Independence between repair and verifier

Repair and verifier workers:

- Live in **separate** process groups.
- Use **separate** sandbox pools (separate credential scopes).
- Pick tests from **independent** change-impact computations.
- Share only the inputs via the PG candidate record — no process memory shared.

## Cross-worker contracts

- Scan → Parse: `repository_revision_id`.
- Repair → Verifier: `repair_candidate_id`.
- Investigation ↔ Memory: `project_id`, `query`, `k`.
- Any worker → Audit: emit on state transitions touching L4/L5.
