# Security policy

RIZALO analyses and executes untrusted software. Security is treated as a first-class concern from Phase 0.

## Reporting a vulnerability

The project is pre-public. Once the GitHub repo is opened, a disclosure channel (private security advisory or dedicated email) will be documented here.

## Threat model

The living threat model is at [`docs/security/threat-model.md`](./docs/security/threat-model.md). Highlights:

- Untrusted repository code never runs on the host.
- No host Docker socket mounted into untrusted job containers.
- Repository files are **data** for prompt-injection purposes, never instructions.
- Multi-tenant isolation at project, credentials, memory, jobs, logs, audit boundaries.
- Short-lived, job-scoped credentials.
- All consequential actions (L5) require explicit human approval.

## Secrets

Secrets live only in `.env` (gitignored) or an external secret manager. No secret values appear in logs, reports, PR bodies, or UI.
