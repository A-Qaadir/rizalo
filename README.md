# RIZALO

**Self-Testing and Self-Healing Software Intelligence Platform**

> **v0.1.0 — the foundation.** Multi-tenant FastAPI backend with repository registration, OTLP span ingestion, an in-process repair arena, a release guardian, lexical-FTS memory retrieval, bearer-token auth, per-tenant rate limiting, Prometheus metrics, and a production-shaped container image.

[![CI](https://github.com/A-Qaadir/rizalo/actions/workflows/ci.yml/badge.svg)](https://github.com/A-Qaadir/rizalo/actions/workflows/ci.yml) [![Release](https://img.shields.io/github/v/release/A-Qaadir/rizalo)](https://github.com/A-Qaadir/rizalo/releases)

---

## North star

RIZALO must not merely suggest that software has been fixed. It must demonstrate what it changed, what it tested, what evidence supports the result, and what remains uncertain.

Every feature in this release is evaluated against that rule. Code that claims success without evidence is incomplete, not shipped.

## What v0.1.0 actually does

The 0.1.0 surface is the API. A caller — a CI job, a GitHub Action, or a future UI — can walk the full pipeline end-to-end:

1. **Register a repository** and record its revisions.
2. **Mint an ingest key** and stream OTLP/HTTP+JSON traces (`POST /v1/traces`), rate-limited per key.
3. **Record a test run**, open an **investigation** against a failing test, and attach **repair candidates** (manual or AI-sourced).
4. **Run a repair arena** over the candidates; the winner is picked by a documented ladder — verdict (fixed > partial > broken) → risk score → diff size → age.
5. **Ask the release guardian** for a block/warn/pass decision, stored with its rationale and the evidence it looked at.
6. **Search engineering memory** by Postgres FTS; the metric that drives the ADR-0008 pgvector trigger is live and measurable.

Not shipped in 0.1.0: a wired-up frontend, OIDC, k8s manifests, token expiry, vector search. See [`CHANGELOG.md`](CHANGELOG.md) for the full known-limitations list.

## Quick start — local dev

Needs: Docker, Python 3.12, PowerShell or bash.

```powershell
docker compose -f infrastructure/compose/docker-compose.yml up -d
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .[dev]
$env:DATABASE_URL = "postgresql+psycopg://rizalo:rizalo@localhost:5432/rizalo"
$env:REDIS_URL    = "redis://localhost:6379/0"
$env:ENVIRONMENT  = "local"
alembic upgrade head
uvicorn app.main:app --reload
```

Verify:

```powershell
curl http://localhost:8000/healthz
```

Run the suite (202 passing, 2 skipped as of 0.1.0):

```powershell
pytest -q
```

Run the security sweep (must report 0 findings):

```powershell
python scripts/security_sweep.py ..\. --baseline ..\.security-sweep-baseline.json
```

## Quick start — production-shaped

See [`infrastructure/compose/docker-compose.prod.yml`](infrastructure/compose/docker-compose.prod.yml) for the reference target. Minimum required env:

```bash
export POSTGRES_PASSWORD='<long random>'
export METRICS_TOKEN='<long random>'
docker compose -f infrastructure/compose/docker-compose.prod.yml up -d
```

The compose file crashes at startup if either is unset. A one-shot `migrate` service runs `alembic upgrade head` before the `api` service starts; serving pods come up with `SKIP_MIGRATIONS=1` so they don't race.

**Port 8000 is the only external surface.** Postgres and Redis are not exposed to the host. Put a reverse proxy (nginx / caddy / ALB) in front of port 8000 — the uvicorn config trusts `X-Forwarded-*` precisely because the container is expected to be unreachable from outside the service mesh.

Published images: `ghcr.io/A-Qaadir/rizalo/backend:<version>`.

## Architecture at a glance

- **Modular monolith** — one FastAPI app, one Postgres, one Redis. No microservices without an ADR ([ADR-0001](docs/architecture-decisions/ADR-0001-initial-stack.md)).
- **Multi-tenant from day one** — every row is `tenant_id`-scoped; cross-tenant access returns 404, never 403; proven by `backend/tests/test_cross_tenant_isolation.py`.
- **Bearer-token auth** (`rzlo_<32 hex>`), SHA-256 storage, constant-time compare ([ADR-0009](docs/architecture-decisions/ADR-0009-bearer-token-auth.md)).
- **Rate limiting** with a pluggable backend (in-memory for dev, Redis for prod), fail-open by design ([ADR-0010](docs/architecture-decisions/ADR-0010-rate-limiting.md)).
- **Rootless-Docker sandbox** for untrusted repository code ([ADR-0002](docs/architecture-decisions/ADR-0002-sandbox-mechanism.md), [ADR-0007](docs/architecture-decisions/ADR-0007-sandbox-hardening-tests.md)).
- **Prometheus metrics** with strict cardinality rules — no tenant/commit labels ([ADR-0011](docs/architecture-decisions/ADR-0011-observability-cardinality.md)).
- **Production image** — multi-stage, non-root, `tini` as PID 1, HEALTHCHECK, out-of-band migrations ([ADR-0012](docs/architecture-decisions/ADR-0012-production-deployment.md)).

The full ADR index is at [`docs/architecture-decisions/README.md`](docs/architecture-decisions/README.md).

## Security

See [`SECURITY.md`](SECURITY.md). Every claim links to the ADR or test file that backs it. If you find a vulnerability, follow the reporting instructions there.

## Repository layout

```
backend/              FastAPI monolith (the 0.1.0 surface)
  app/                application code
  alembic/            schema migrations
  tests/              202 tests, 2 skipped
  scripts/            entrypoint.sh, security_sweep.py
  Dockerfile          multi-stage, non-root, tini-PID-1
docs/                 architecture decisions, security, product spec
infrastructure/       compose files (dev + prod)
frontend/             scaffolded, not wired in 0.1.0
.github/workflows/    CI (every push/PR) + Release (on v* tags)
SECURITY.md           posture + reporting
CHANGELOG.md          per-version notes
MILESTONES.md         Phase 0 → 8 roadmap (done through 8c)
PROJECT_STATUS.md     living state of the project
```

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). TL;DR:

- Small reviewable PRs. One decision per PR; one feature per PR.
- Tests run against real Postgres + Redis (no mocks for the data path).
- The security sweep (`backend/scripts/security_sweep.py`) must stay at 0 findings.
- Any significant decision gets an ADR in `docs/architecture-decisions/`.

## License

See [`LICENSE`](LICENSE). Final license choice before v1.0 is tracked in [ADR-0006](docs/architecture-decisions/ADR-0006-licensing.md).
