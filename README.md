<div align="center">

# RIZALO

### Self-Testing and Self-Healing Software Intelligence Platform

*Investigate failures, sandbox-test candidate repairs, independently verify them, and never claim success without evidence.*

[![CI](https://github.com/A-Qaadir/rizalo/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/A-Qaadir/rizalo/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/A-Qaadir/rizalo?include_prereleases)](https://github.com/A-Qaadir/rizalo/releases)
[![License](https://img.shields.io/github/license/A-Qaadir/rizalo)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)](backend/pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-modular_monolith-009688?logo=fastapi&logoColor=white)](backend/app/main.py)
[![Tests](https://img.shields.io/badge/tests-217_passing-brightgreen)](backend/tests)
[![Security sweep](https://img.shields.io/badge/security_sweep-0_findings-brightgreen)](backend/scripts/security_sweep.py)

</div>

---

## The north star

> **RIZALO must not merely suggest that software has been fixed. It must demonstrate what it changed, what it tested, what evidence supports the result, and what remains uncertain.**

Every feature that has shipped is evaluated against that rule. If a feature claims a success it cannot show, it is incomplete, not shipped. The 217-test suite, the 12 architecture decision records, the security sweep that fails CI on the first hard-coded credential — these exist to make that rule executable.

## What it is

A multi-tenant FastAPI backend that walks a specific loop per repository:

<table>
<tr>
<td width="50%" valign="top">

**1. Understand**
Register a repo, record revisions, ingest OpenTelemetry traces through a bearer-authenticated ingest endpoint.

**2. Investigate**
When a test fails, open an investigation and rank candidate repairs (manual or AI-sourced) without touching the source tree.

**3. Verify**
Run a **repair arena** over the candidates in rootless-Docker sandboxes with `--network=none`, `--read-only`, dropped caps. The winner is chosen by a documented ladder: *verdict → risk → diff size → age.*

</td>
<td width="50%" valign="top">

**4. Guard**
A **release guardian** turns arena outcomes plus risk signals into a block / warn / pass decision. The decision is persisted with its rationale and the evidence it looked at — the golden rule in JSONB.

**5. Remember**
Engineering memory is searchable by Postgres FTS. A metric on every search drives the adoption trigger for vector search ([ADR-0008](docs/architecture-decisions/ADR-0008-memory-retrieval-fts-vs-vector.md)) — we adopt pgvector only when the data says we must.

**6. Observe**
Prometheus metrics on every durable state change. Cardinality discipline enforced ([ADR-0011](docs/architecture-decisions/ADR-0011-observability-cardinality.md)): no tenant, user, or commit labels — those belong in logs, which we have.

</td>
</tr>
</table>

## Architecture at a glance

```mermaid
flowchart LR
    Client["Client<br/>(CI, gh Action, UI)"]
    Proxy["Reverse proxy<br/>(nginx/caddy/ALB)"]

    subgraph Container["rizalo-backend container (non-root, tini PID 1)"]
        direction TB
        API["FastAPI (uvicorn)<br/>bearer auth<br/>per-tenant rate limit<br/>/metrics (token-gated)"]
        Arena["Repair Arena"]
        Guardian["Release Guardian"]
        Memory["Engineering Memory<br/>(FTS)"]
        Sandbox["Rootless Docker<br/>--network=none<br/>--read-only"]
    end

    PG[("PostgreSQL 16<br/>tenant_id on every row")]
    Redis[("Redis 7<br/>rate-limit<br/>counters")]
    Prom(["Prometheus<br/>scrape /metrics"])

    Client -->|HTTPS| Proxy
    Proxy -->|X-Forwarded-*| API
    API --> Arena
    API --> Guardian
    API --> Memory
    Arena --> Sandbox
    API --> PG
    API --> Redis
    Prom -->|Bearer METRICS_TOKEN| API

    classDef store fill:#0b3d2e,stroke:#1a7a5a,color:#fff
    classDef ext fill:#1a1a2e,stroke:#4a4a6a,color:#fff
    class PG,Redis store
    class Client,Proxy,Prom ext
```

Every arrow in that picture is backed by code in this repository and a test in `backend/tests/`. No boxes exist that do nothing.

## What's in the current release

**v0.1.0 — the foundation**, tagged as [`v0.1.0`](https://github.com/A-Qaadir/rizalo/releases/tag/v0.1.0), image at `ghcr.io/A-Qaadir/rizalo/backend:0.1.0`.

| | |
|---|---|
| Bearer-token auth | `rzlo_<32 hex>`, SHA-256 hash storage, `hmac.compare_digest`, now with optional TTL ([ADR-0009](docs/architecture-decisions/ADR-0009-bearer-token-auth.md)) |
| Multi-tenant isolation | every row tenant-scoped; cross-tenant access returns **404, never 403** — proven end-to-end in [`test_cross_tenant_isolation.py`](backend/tests/test_cross_tenant_isolation.py) |
| Rate limiting | in-memory for dev, Redis-backed for prod; fails open by design ([ADR-0010](docs/architecture-decisions/ADR-0010-rate-limiting.md)) |
| Sandbox | rootless Docker, no network, no writable root, dropped caps; invariants test-asserted ([ADR-0007](docs/architecture-decisions/ADR-0007-sandbox-hardening-tests.md)) |
| Observability | Prometheus counters/histograms, `/metrics` gated by `METRICS_TOKEN` — 404s when the env var is unset |
| Supply chain | security sweep for secrets + raw-SQL + logging leaks; all base images pinned by `@sha256` digest with a scripted refresh ([docs/deployment/image-pins.md](docs/deployment/image-pins.md)) |
| Production image | multi-stage, non-root uid 10001, tini as PID 1, `/healthz` HEALTHCHECK, out-of-band migrations ([ADR-0012](docs/architecture-decisions/ADR-0012-production-deployment.md)) |

Full release notes are in [`CHANGELOG.md`](CHANGELOG.md). Known limitations for v0.1.0 are listed there, honestly.

## Quick start

### Local dev (30 seconds)

```bash
docker compose -f infrastructure/compose/docker-compose.yml up -d
cd backend
python -m venv .venv && . .venv/Scripts/activate   # or ./bin/activate on mac/linux
pip install -e .[dev]
export DATABASE_URL="postgresql+psycopg://rizalo:rizalo@localhost:5432/rizalo"
export REDIS_URL="redis://localhost:6379/0"
export ENVIRONMENT=local
alembic upgrade head
uvicorn app.main:app --reload
```

Verify:

```bash
curl http://localhost:8000/healthz
pytest -q                                                   # 217 passing
python scripts/security_sweep.py .. --baseline ../.security-sweep-baseline.json  # 0 findings
```

### Production-shaped

```bash
export POSTGRES_PASSWORD='<long random>'
export METRICS_TOKEN='<long random>'
docker compose -f infrastructure/compose/docker-compose.prod.yml up -d
```

The compose file **crashes at startup** if either env var is unset — fail loud, not silently. A one-shot `migrate` service runs `alembic upgrade head` before `api` starts; serving pods come up with `SKIP_MIGRATIONS=1` so they don't race.

**Port 8000 is the only external surface.** Postgres and Redis are not exposed to the host. Put a reverse proxy (nginx / caddy / ALB) in front of port 8000 — the uvicorn config trusts `X-Forwarded-*` precisely because the container is expected to be unreachable from outside the service mesh.

## Who this is for

- **Teams that already run CI but want more than "it passed"** — an evidence trail per release decision.
- **Platform engineers** who need multi-tenant isolation as a proven contract, not an assertion.
- **Researchers** exploring self-healing systems who want a real, non-toy substrate to build on. The memory-retrieval [ADR-0008](docs/architecture-decisions/ADR-0008-memory-retrieval-fts-vs-vector.md) is a good example of the measurement culture.

## How decisions are made here

Twelve ADRs in [`docs/architecture-decisions/`](docs/architecture-decisions/) record every load-bearing technical decision — including the ones where we chose **not** to add complexity (no microservices, no vector DB yet, no k8s manifests in 0.1.0). Each ADR has Context, Decision, Consequences, and Rejected Alternatives.

If you're reading the code and wondering "why this and not that", the ADR is almost always the answer.

## Security

[`SECURITY.md`](SECURITY.md) carries the posture with every claim linking to the ADR or test file that backs it. Vulnerability reports should follow the disclosure instructions there.

## Contributing

[`CONTRIBUTING.md`](CONTRIBUTING.md) describes how PRs are actually reviewed here — small, one-decision-per-PR, test-before-commit, security-sweep-must-pass. Issue and PR templates are wired up.

## Repository layout

```text
backend/                 FastAPI modular monolith — the v0.1.0 surface
  app/                     application code, organised by feature
  alembic/                 schema migrations
  tests/                   217 tests (real Postgres + Redis, no data-path mocks)
  scripts/                 entrypoint.sh, security_sweep.py
docs/
  architecture-decisions/  12 ADRs, indexed in README
  deployment/              image-pins.md and other runbooks
  product/                 master spec
  security/                threat model
infrastructure/compose/  dev + prod compose files
frontend/                scaffolded, not wired in v0.1.0
scripts/                 repo-level scripts (image-pin refresh, etc.)
.github/workflows/       CI (every push/PR) + Release (on v* tag push)
```

## License

[`LICENSE`](LICENSE). Final license choice before v1.0 is tracked in [ADR-0006](docs/architecture-decisions/ADR-0006-licensing.md).

---

<div align="center">

*Built in phased, reviewable PRs — 27 merged so far. Every ADR has a commit behind it; every commit has a test behind it.*

</div>
