# Changelog

All notable changes to RIZALO are recorded here. Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions use [semver](https://semver.org/).

Links at the bottom of each release jump to the merged PR or ADR where the decision was recorded.

## [Unreleased]

### Added
- **Cosign keyless signing + SLSA provenance on published images** ([#33](https://github.com/A-Qaadir/rizalo/pull/33), Phase 9e). Every image the release workflow pushes to GHCR is now signed keyless (GitHub OIDC identity, by digest) and carries a SLSA build-provenance attestation — verifiable via public Sigstore infrastructure (Fulcio + Rekor), no secrets stored anywhere. Release notes now include the exact `cosign verify` command. Full runbook in [`docs/deployment/image-signing.md`](docs/deployment/image-signing.md).
- **Frontend wired to the real backend** ([#32](https://github.com/A-Qaadir/rizalo/pull/32), Phase 9g). The Phase-3 scaffold was drawing boxes; this PR plugs it into the API. New `frontend/src/lib/config.ts` (fail-loud on unset `NEXT_PUBLIC_API_URL`) + `src/lib/api.ts` (typed client, uniform `ApiError` with the backend error envelope parsed out, AbortController-aware). New `HealthBadge` live-polls `GET /healthz` in the Topbar. New `/dashboard/repositories` page fetches `GET /repositories` with the full loading / error / empty / success / access-denied state matrix per CLAUDE.md §6 — no mocks, no fabricated data. Dev uses `X-Dev-Tenant` (backend accepts only with `ENVIRONMENT=local`); prod will use OIDC sessions once an IdP is picked.
- **Kubernetes reference manifests** ([#30](https://github.com/A-Qaadir/rizalo/pull/30), Phase 9d). `infrastructure/k8s/base/` kustomize base mirrors the compose shape: Namespace (PSA restricted), ConfigMap, Secret template (populated copy stays out of the repo), Postgres StatefulSet, Redis Deployment, one-shot `migrate` Job, two-replica `api` Deployment with zero-downtime rollout, soft pod anti-affinity, `readOnlyRootFilesystem` + `runAsNonRoot` + all caps dropped. CI `k8s-lint` job runs `kubectl apply --dry-run=client` on every push. Scope and intentional exclusions in [`infrastructure/k8s/README.md`](infrastructure/k8s/README.md); ADR addendum in [ADR-0012](docs/architecture-decisions/ADR-0012-production-deployment.md).

### Previously in Phase 9
- **Token expiry** ([#26](https://github.com/A-Qaadir/rizalo/pull/26), Phase 9a). Optional `ttl_days` at mint time (1..365); `verify()` raises `ExpiredToken` for a stale token so the HTTP surface returns `401 token expired` — distinct from `invalid`/`revoked` so a client can offer "rotate" instead of a generic auth error. Pre-0010 tokens keep working (NULL `expires_at` = immortal, back-compat preserved). Partial index on `expires_at IS NOT NULL` so "which tokens expire soon" stays cheap. See the updated [ADR-0009](docs/architecture-decisions/ADR-0009-bearer-token-auth.md).
- **Base-image SHA256 pinning** ([#27](https://github.com/A-Qaadir/rizalo/pull/27), Phase 9b). Every `FROM` in `backend/Dockerfile` and every `image:` in both compose files is now pinned to a specific `@sha256:<64 hex>` alongside the human tag. A floating tag can silently resolve to different bytes across days; a digest is an identity. Refresh is scripted and offline-safe (`scripts/pin_base_images.sh` talks to Docker Hub's registry API; no local Docker daemon). A new pin-shape lint (`backend/tests/test_image_pins.py`) fails CI if a new base-image reference lands without a digest, so this cannot silently decay. Policy and refresh cadence in [docs/deployment/image-pins.md](docs/deployment/image-pins.md); see the Phase 9b addendum to [ADR-0012](docs/architecture-decisions/ADR-0012-production-deployment.md).

### Removed from the 0.1.0 "known limitations" list
- "Tokens don't expire automatically — revocation is the only control" is no longer true as of this release. Operators can now opt in with `ttl_days` and rotate on a schedule.
- "Image digest pinning is a Phase 9 task" — done in #27.

### Still deferred
- `pip-audit` in CI remains deferred until a follow-up PR can bump the deps that currently pull CVE-affected transitives (`redis==5.3.0` pins `PyJWT~=2.9.0`; `fastapi==0.120.4` pins `starlette<0.55`). Introducing pip-audit alongside a mass-ignore file would undermine the point of the audit — the correct pattern is to ship the audit WITH the dep bumps so CI goes green on the same commit. Scheduled as Phase 9c.

## [0.1.0] — 2026-12-31

First tagged release. Multi-tenant FastAPI backend with repository registration, OTLP span ingestion, in-process repair arena, release guardian, lexical-FTS memory retrieval, bearer-token auth, per-tenant rate limiting, Prometheus metrics, and a production-shaped container image. This is a **foundation**, not a finished product — the surface it exposes is small, documented, and intentionally gated.

### What works end-to-end

- Register a repository and record revisions.
- Ingest OTLP/HTTP+JSON traces with a per-repo bearer ingest key.
- Record a test run and investigate a failure.
- Open a repair arena over multiple candidates, pick a winner by verdict + risk + diff-size + age (`backend/app/repair/arena.py`).
- Compute a release decision (block/warn/pass) from the arena outcome plus risk signals, persisted with rationale (`backend/app/release/guardian.py`).
- Search engineering memory by Postgres FTS; the ADR-0004 adoption trigger for pgvector is measurable live.
- Scrape Prometheus metrics with a bearer-gated `/metrics` endpoint.

### Security posture

- Multi-tenant isolation enforced in every tenanted query; cross-tenant access returns **404, never 403** — proven by `backend/tests/test_cross_tenant_isolation.py` across every tenanted endpoint.
- Bearer-token authentication (`rzlo_<32 hex>`), SHA-256 hash storage, `hmac.compare_digest` ([ADR-0009](docs/architecture-decisions/ADR-0009-bearer-token-auth.md)).
- Per-tenant + per-ingest-key rate limiting, fail-open by design ([ADR-0010](docs/architecture-decisions/ADR-0010-rate-limiting.md)).
- `/metrics` returns 404 when `METRICS_TOKEN` is unset — no accidental exposure.
- Rootless-Docker sandbox for untrusted repository code ([ADR-0002](docs/architecture-decisions/ADR-0002-sandbox-mechanism.md), hardening invariants in [ADR-0007](docs/architecture-decisions/ADR-0007-sandbox-hardening-tests.md)).
- Secrets scanner (`backend/scripts/security_sweep.py`) catches hard-coded tokens, raw-SQL interpolation, and logging leaks; CI gates on zero findings.

### Production deployment

- Multi-stage container image: no compiler in the runtime layer, non-root uid 10001, `tini` as PID 1, HEALTHCHECK on `/healthz` ([ADR-0012](docs/architecture-decisions/ADR-0012-production-deployment.md)).
- Entrypoint supports `serve` (migrate + uvicorn) and `migrate` (one-shot).
- `infrastructure/compose/docker-compose.prod.yml` fails to start if `POSTGRES_PASSWORD` or `METRICS_TOKEN` is unset.
- Published images (this release and forward) at `ghcr.io/A-Qaadir/rizalo/backend:<version>`.

### Observability

- Prometheus counters and histograms on every durable state change ([ADR-0011](docs/architecture-decisions/ADR-0011-observability-cardinality.md)).
- Cardinality discipline: no per-tenant, per-user, or per-commit labels; HTTP `path` label uses the FastAPI route template.
- Structured JSON logs with a correlation id on every request.

### Known limitations in 0.1.0

- The frontend is scaffolded but not wired to the backend. The usable surface in 0.1.0 is the API.
- No OIDC / SSO. Bearer tokens are tenant-scoped, not user-scoped.
- No token expiry — revocation is the only control.
- `--forwarded-allow-ips '*'` on uvicorn trusts `X-Forwarded-*`; the operator **must** place a reverse proxy in front of port 8000.
- Vector search is deferred ([ADR-0008](docs/architecture-decisions/ADR-0008-memory-retrieval-fts-vs-vector.md)); baseline lexical recall is measured and honest.
- No k8s manifests in-tree yet. Compose is the reference target.
- CI runs the suite + sweep + Dockerfile build. Dependency CVE scan (`pip-audit`), image signing, and image digest pinning are Phase 9.

### How it was built

Nine merged PRs across Phase 7–8, each independently reviewed, each with tests. Full list:

| PR | Phase | Title |
|---|---|---|
| [#17](https://github.com/A-Qaadir/rizalo/pull/17) | 7a | Sandbox hardening invariants are test-asserted |
| [#18](https://github.com/A-Qaadir/rizalo/pull/18) | 7b | Guardian GitHub Action |
| [#19](https://github.com/A-Qaadir/rizalo/pull/19) | 7c | pgvector ADR + measured baseline |
| [#20](https://github.com/A-Qaadir/rizalo/pull/20) | 7d | Bearer-token authentication |
| [#21](https://github.com/A-Qaadir/rizalo/pull/21) | 7e | Per-tenant rate limiting + envelope-headers fix |
| [#22](https://github.com/A-Qaadir/rizalo/pull/22) | 7f | Observability metrics + `/metrics` endpoint |
| [#23](https://github.com/A-Qaadir/rizalo/pull/23) | 8a | Production deployment config |
| [#24](https://github.com/A-Qaadir/rizalo/pull/24) | 8b | Security sweep + ADR consolidation |
| [#25](https://github.com/A-Qaadir/rizalo/pull/25) | 8c | CI + release workflow + CHANGELOG + v0.1.0 |

Prior phases (0–6) laid the foundation: configuration, migrations, repository registration, test-run recording, investigations, repair candidates, arena evaluation, release guardian, memory retrieval. Those PRs are visible in the repo's merged history.

[Unreleased]: https://github.com/A-Qaadir/rizalo/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/A-Qaadir/rizalo/releases/tag/v0.1.0
