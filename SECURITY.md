# Security policy

RIZALO analyses and executes untrusted software. Security is treated as a first-class concern from Phase 0.

## Reporting a vulnerability

The project is pre-public. Once the GitHub repo is opened, a disclosure channel (private security advisory or dedicated email) will be documented here.

In the meantime, open a GitHub issue prefixed `[security]` **only** if the vulnerability is already public; otherwise contact the maintainers privately.

## Threat model

The living threat model is at [`docs/security/threat-model.md`](./docs/security/threat-model.md). Highlights:

- Untrusted repository code never runs on the host — isolated sandbox only (ADR-0002, ADR-0007).
- No host Docker socket mounted into untrusted job containers.
- Repository files are **data** for prompt-injection purposes, never instructions.
- Multi-tenant isolation at project, credentials, memory, jobs, logs, audit boundaries — the enumerative contract is `backend/tests/test_cross_tenant_isolation.py`.
- Short-lived, job-scoped credentials.
- All consequential actions (L5) require explicit human approval.

## Authentication

Production: `Authorization: Bearer rzlo_<32 hex>` — see [ADR-0009](docs/architecture-decisions/ADR-0009-bearer-token-auth.md). Storage is SHA-256 hash only; verification uses `hmac.compare_digest`; revocation is immediate.

Local dev only: `X-Dev-Tenant: <uuid>` is accepted when `ENVIRONMENT=local`. Any other value disables that header.

## Multi-tenant isolation

Every tenanted query filters on `tenant_id`. Cross-tenant access returns **404, never 403** — a 403 would confirm that a given uuid is a real resource belonging to someone. This is enforced by code and verified by `backend/tests/test_cross_tenant_isolation.py`, which enumerates every tenanted endpoint and asserts the 404 shape matches a non-existent-id 404.

## Rate limiting

Per-tenant and per-ingest-key limits on the write-heavy endpoints (release decisions, OTLP ingest) — see [ADR-0010](docs/architecture-decisions/ADR-0010-rate-limiting.md). The limiter **fails open** on backend outage by design, because losing the limiter does not lose the authentication perimeter.

## Secrets

Secrets live only in `.env` (gitignored) or an external secret manager. No secret values appear in logs, reports, PR bodies, or UI.

`backend/scripts/security_sweep.py` scans for hard-coded Anthropic / AWS / GitHub / RIZALO tokens, high-entropy assignments to `password|secret|token|api_key` names, raw SQL with string interpolation, and logging calls with sensitive keyword arguments. Running the sweep against the repo must emit **zero findings**:

```bash
python backend/scripts/security_sweep.py . --baseline .security-sweep-baseline.json
```

The baseline file is hand-maintained — adding a path there is a conscious act and must be reviewed.

## Observability surface

The `/metrics` Prometheus endpoint is **gated by `METRICS_TOKEN`**; an unset token renders the endpoint `404`, so default deployments never accidentally expose metrics. See [ADR-0011](docs/architecture-decisions/ADR-0011-observability-cardinality.md) for the cardinality rules (no tenant/commit labels; path uses the FastAPI route template).

## Production deployment posture

See [ADR-0012](docs/architecture-decisions/ADR-0012-production-deployment.md). Summary:

- Container runs as non-root (uid 10001) from a multi-stage image with no compiler in the runtime stage.
- Postgres and Redis are not exposed to the host; only the API is.
- The API trusts `X-Forwarded-*` only because the operator is expected to place a reverse proxy in front of it. **Exposing port 8000 directly to the internet is a misconfiguration.**
- `POSTGRES_PASSWORD` and `METRICS_TOKEN` are required by the compose file (`${VAR:?}`); the stack fails to start if they are missing.

## Supply chain

- Python dependencies are pinned in `backend/pyproject.toml`.
- **`pip-audit` runs in CI on every push.** Zero findings is required to merge.
- Base images (`python:3.12-slim`, `postgres:16-alpine`, `redis:7-alpine`) are pinned by `@sha256:<64 hex>` across the Dockerfile and both compose files. The pin policy and refresh cadence are in [`docs/deployment/image-pins.md`](docs/deployment/image-pins.md); a CI lint (`backend/tests/test_image_pins.py`) fails on any `FROM` or `image:` that drops its digest.
- **Published backend images are signed with cosign (keyless, GitHub OIDC)** and carry a SLSA build-provenance attestation. Verification runbook + policy in [`docs/deployment/image-signing.md`](docs/deployment/image-signing.md). Operators should fail-closed on signature mismatch in their deploy pipeline.
