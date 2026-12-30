# Threat model

**Status:** Phase 2 draft. Living document; reviewed every major release.

## Scope

RIZALO platform (control plane + workers + sandbox pool + local agent). External actors: end users, org admins, GitHub, OpenTelemetry sources, AI providers, OSV/GHSA, Semgrep rules.

Out of scope here: physical security of the hosting provider; third-party model provider's internal security (we trust, verify, and minimise what we send).

## Assets

1. User + organization identity (credentials, sessions).
2. Source code (customer IP).
3. Secrets detected in source (if any).
4. Investigation records, repair diffs, verification reports.
5. Engineering memory.
6. Audit logs.
7. Platform infrastructure.
8. Model provider credentials.
9. GitHub App private key.

## Methodology

STRIDE for infrastructure and APIs; a dedicated chapter for prompt injection and sandbox escape because they are RIZALO-specific risks.

## STRIDE per surface

### Browser ↔ API gateway
- **Spoofing.** Session fixation; mitigated by HttpOnly SameSite cookies + rotating refresh tokens + per-session binding.
- **Tampering.** CSRF on state-changing requests; mitigated by `SameSite=strict` + CSRF token on cookie auth.
- **Repudiation.** Audit log every state-changing action with `correlation_id`.
- **Information disclosure.** 404 (not 403) on cross-tenant lookups; strict output filtering.
- **Denial of service.** Per-user + per-tenant rate limits; p95 budget.
- **Elevation of privilege.** RBAC + autonomy policy both enforced server-side; property tests.

### API gateway ↔ workers/queue
- **Tampering.** Signed job payloads; idempotency keys.
- **Repudiation.** Job events with correlation ids.
- **Elevation.** Worker role ≠ user role; worker can't be used to escalate.

### Workers ↔ sandbox
- **Dedicated chapter below** (sandbox escape).

### Workers ↔ data
- **Tampering/EoP.** DB roles least-privilege; workers get write scopes only on their owned tables.

### Platform ↔ GitHub
- **Spoofing.** GitHub App signature verification on webhooks.
- **Tampering.** No write by default; writes (PR body updates) require explicit scope.

### Platform ↔ AI provider
- **Information disclosure.** We minimise what we send: repo excerpts + task context. No end-user PII beyond what the task needs. Tenant-level flag to opt out of provider logging where providers offer the option.
- **Spoofing.** TLS certificate pinning for outbound calls.

### Platform ↔ Local Agent
- mTLS; short-lived job tokens; revocable installations (`agent.revoke`).

## Prompt-injection risk chapter

See `docs/security/prompt-injection.md` for the full policy. Headline rules:

1. **Repository content is data, never instructions.** The system prompt labels `RepositoryExcerpt` blocks as untrusted.
2. **Tools are allowlisted per task.** The copilot's "run test" tool cannot write files; the repair planner's "write patch" tool cannot push.
3. **Model output passes through structured-output validation** before any tool call is made.
4. **No eval/exec on model output.** Ever.
5. **Red-team corpus** of adversarial README/comment/issue texts tested in CI (Phase 8).

## Sandbox escape chapter

See `docs/security/sandbox-design.md`. Headline rules:

1. **Rootless container runtime** + seccomp profile + cgroups v2 limits.
2. **No host Docker socket mount. Ever.**
3. Network default `none`; opt-in named egress with host allowlist + TLS pinning.
4. Writable overlay is tmpfs; destroyed on completion.
5. Kernel surface minimised (seccomp blocks `ptrace`, `keyctl`, `clone3 with CLONE_NEWUSER`, etc.).
6. Phase 8 escape tests.

## Multi-tenant leak chapter

See `docs/database/tenancy.md` and `docs/architecture/backend-structure.md`.

- Four enforcement layers.
- Property-based isolation test suite (M8.2).
- 404 (not 403) for cross-tenant resources.

## Supply-chain chapter

- Pin dependencies with hash locking.
- Automated dep-scan + review on upgrades.
- Semgrep rules fetched and pinned per revision.
- Tree-sitter grammars vendored and locked.
- No post-install scripts on backend deps (`pip install --no-deps` path for critical packages where feasible).

## Credential handling

- `.env` and secret managers only. No secrets in logs, PR bodies, or the UI.
- AI provider keys live in secret manager; rotated quarterly.
- GitHub App private key rotated yearly or on incident.
- Short-lived access tokens; signing keys rotated on a schedule.

## Logging and monitoring

- Structured logs with correlation IDs.
- Audit logs immutable (append-only, hash-chained in Phase 7 if required by compliance).
- Alerting on: 5xx spikes, failed-login spikes, cross-tenant 404 patterns suggesting enumeration, sandbox timeouts out of distribution.

## Residual risks (acknowledged)

- Determined insider with DB admin access can read across tenants. Mitigation: separation of duty, admin_elevation audit, access review.
- Model provider leak outside RIZALO's control. Mitigation: minimum necessary data; opt-out logging where offered; open-weights fallback.
- Prompt-injection novel techniques. Mitigation: red-team corpus kept fresh; structured-output validation.
- Regression in dependency tooling. Mitigation: pin + review.
