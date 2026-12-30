# ADR-0001 — Initial stack

- **Status:** Accepted
- **Date:** 2026-12-30
- **Phase:** 0

## Context

RIZALO needs a starting technology baseline so that research in Phase 1 and architecture work in Phase 2 can be grounded in realistic constraints. The master specification (Part 8) proposes a stack; this ADR confirms that baseline, calls out alternatives explicitly considered, and records what remains open.

## Decision

Adopt the following **starting** stack. Each component may be replaced via a superseding ADR if Phase 1/2 research or benchmarks justify it.

### Frontend
- **Next.js (App Router) + React + TypeScript**
- Tailwind CSS + shadcn/ui
- React Flow for the Software Intelligence Graph
- A charting library to be chosen in Phase 3 (candidates: Recharts, Visx, ECharts)

### Backend
- **Python 3.12 + FastAPI + Pydantic v2**
- SQLAlchemy 2.x + Alembic
- Starts as a **modular monolith**; microservices only when justified

### Data
- **PostgreSQL 16** as the source of truth
- Redis for caching and job coordination
- pgvector added when embeddings are justified by measurement
- Object storage (S3-compatible, e.g. MinIO locally) for artifacts

### Jobs / workers
- Start with a lightweight queue backed by PostgreSQL/Redis (e.g. `arq` or `rq`). Reassess at the first scaling pain point.

### AI adapter
- **Anthropic Claude as the primary provider** (default per user selection).
- Adapter is provider-neutral; OpenAI and local runtimes are optional backends that may be added later.
- Deterministic tools must continue working if the model provider is unavailable.

### Sandbox (placeholder — see ADR-0005)
- Starting stance: **Docker rootless** for development. gVisor / Firecracker / Podman to be evaluated in Phase 2. Decision deferred because Docker is not currently installed on the development machine.

### CI
- GitHub Actions is the target CI once a GitHub remote exists.
- Local pre-commit: Ruff + mypy + ESLint + TypeScript.

### Deployment
- Docker Compose for local and self-hosted.
- Cloud control-plane deployment pattern to be specified in Phase 4.

## Alternatives considered

| Alternative | Why not (yet) |
| --- | --- |
| Monorepo with Rust/Go services for performance-critical workers | Premature. Modular monolith first. Revisit when measured. |
| Graph database (Neo4j, Dgraph) for the Software Intelligence Graph | Add only if PG + proper indexes cannot meet query needs. |
| NestJS / tRPC backend | FastAPI matches the Python-heavy AI/ML tooling and community. |
| Celery for jobs | Heavier than needed early. Start simple. |
| Multiple AI providers equal-weight from day 1 | Adapter is neutral but shipping costs demand one default to make progress. User chose Anthropic. |

## Consequences

- Phase 1 research and Phase 2 architecture may specialise or replace any of the above.
- The AI adapter must be designed to keep Anthropic from leaking into call sites.
- The Docker-not-installed gap must be resolved before Phase 4 Docker Compose work.

## Supersedes / superseded by

None.
