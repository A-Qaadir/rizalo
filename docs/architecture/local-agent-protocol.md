# Local Execution Agent — protocol

**Status:** Phase 2 draft. See ADR-0005 for transport choice.

The Local Agent runs on a user's machine and lets RIZALO work with local repositories without granting the platform direct host access.

## Trust model

- Agent is **trusted** for the scope it is granted, but scoped-by-default:
  - One installation per *workspace*.
  - Each registered local repo adds one *allow entry* (absolute path).
- Communication uses **mTLS** with a certificate issued per installation and short-lived session tokens scoped to a project.
- The Agent **cannot** execute untrusted repo code on the host. Any execution happens inside a sandbox the Agent launches (see `docs/security/sandbox-design.md`).
- The Agent **cannot** push, commit, merge, deploy, or rollback.

## Capabilities

| Capability | Direction | Note |
| --- | --- | --- |
| Register installation | Agent → Platform | On first run; outputs a pairing code the user copy-pastes into the UI. |
| List allowed repos | Platform → Agent | Scoped to installation. |
| Scan repo | Platform → Agent | Reads files; returns metadata + extracted artifacts. |
| Run test job | Platform → Agent | Runs *inside sandbox* on the local machine. |
| Fetch log slice | Platform → Agent | Only paths the user explicitly authorised. |
| Report health | Agent → Platform | Heartbeats every N seconds. |
| Cancel job | Platform → Agent | Cooperative. |

## Messages (schema sketch)

```json
// AgentHello (Agent → Platform)
{
  "type": "agent.hello",
  "installation_id": "uuid",
  "agent_version": "0.1.0",
  "os": "windows",
  "arch": "x86_64",
  "caps": ["scan", "test", "fetch", "cancel"]
}

// JobDispatch (Platform → Agent)
{
  "type": "job.dispatch",
  "job_id": "uuid",
  "kind": "test",
  "project_id": "uuid",
  "repo_allow_id": "uuid",
  "sandbox_profile": "standard",
  "inputs": { "tests": ["tests/test_foo.py::test_bar"] },
  "deadline_s": 900,
  "token": "short-lived JWT, project+job scoped"
}

// JobProgress (Agent → Platform)
{ "type": "job.progress", "job_id": "uuid", "stage": "running", "done": 3, "total": 12 }

// JobResult (Agent → Platform)
{ "type": "job.result", "job_id": "uuid", "state": "completed",
  "outputs_ref": "s3://..", "summary": { "passed": 10, "failed": 2 } }
```

All messages carry `correlation_id` and are typed on both sides.

## Transport

Default: **WebSocket over mTLS**, Agent-initiated. The Agent connects out to the platform; the platform never initiates to the Agent's machine (avoids NAT/firewall friction and inbound exposure).

Alternatives considered: gRPC streaming, HTTPS long-poll. Decision recorded in ADR-0005.

## Authentication

- Pairing: user signs in on the platform UI → generates a one-time pairing code → user pastes into the Agent CLI. Agent exchanges the code for a client certificate + rotating session token.
- Session token lifetime: 60 minutes; refreshed on heartbeat.
- Revocation: admin UI can revoke an installation; platform sends `agent.revoke` and closes the socket.

## Audit

Every job dispatched, cancelled, or completed is logged with: user id, tenant, installation id, project id, correlation id, inputs summary (never the full payload), outcome.

## Non-goals

- No arbitrary shell execution on the host.
- No general file-read access outside the registered repo allow entries.
- No user-impersonation (the Agent acts as itself, not as a specific user; who authorised a job is recorded separately).
