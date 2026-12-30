# ADR-0005 — Local Agent transport

- **Status:** Accepted (Phase 2).
- **Date:** 2026-12-30

## Context

The Local Execution Agent runs on the user's machine and needs to talk to the control plane bidirectionally (dispatch, progress, cancel, results, heartbeats). It must survive NAT/firewalls, work across Windows/macOS/Linux, and avoid inbound exposure on the user's network.

## Decision

**Agent-initiated WebSocket over mTLS**, with job-scoped short-lived JWTs piggybacked on messages.

- The Agent dials the platform; no inbound port on the user side.
- mTLS: client certificate issued at pairing; private key stays on the user's machine.
- Each `job.dispatch` carries a JWT scoped to `(installation_id, project_id, job_id)` with a short expiry.
- Messages are JSON, typed on both sides, versioned (`schema_version`).

## Alternatives considered

| Option | Why not |
| --- | --- |
| gRPC bidi streaming | Excellent perf; heavier client tooling across OSes, harder to debug from a developer's network. Revisit if message throughput becomes a bottleneck. |
| HTTPS long-polling | Simpler infra; higher latency, worse cancellation semantics. |
| Platform-initiated inbound | Reject: requires inbound exposure on the user's network. |

## Consequences

- API gateway terminates WebSocket; a routing layer fans messages to the right project workers.
- Reconnection / resume: Agent uses `Last-Event-Id` semantics on reconnect; the platform replays any unacknowledged messages.
- The control plane never originates a connection to the Agent's host.

## Reversibility

Transport is a layer; the message schema is the hard part. Changing transport later is feasible without changing the protocol.
