# Changelog

All notable changes to RIZALO are recorded here. Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions use [semver](https://semver.org/).

Links at the bottom of each release jump to the merged PR or ADR where the decision was recorded.

## [Unreleased]

## [0.2.0] — 2027-01-02

The hardening release. Eight merged PRs turn the v0.1.0 foundation into a platform an operator can deploy to production with an audit trail: the security posture is now executable, the CI is actually green (not just locally), published images are signed and attested, and the frontend talks to the real backend.

### Security

- **Bearer-token expiry + rotation** ([#26](https://github.com/A-Qaadir/rizalo/pull/26), Phase 9a). Optional `ttl_days` at mint (1..365); `verify()` raises a distinct `ExpiredToken` so clients can offer "rotate" instead of a generic auth error. Revoke beats expiry. Back-compat preserved: pre-0010 tokens stay immortal. See updated [ADR-0009](docs/architecture-decisions/ADR-0009-bearer-token-auth.md).
- **Base-image SHA256 pinning + scripted refresh** ([#27](https://github.com/A-Qaadir/rizalo/pull/27), Phase 9b). Every `FROM` / `image:` in Dockerfile + both compose files pinned to `@sha256:<64 hex>`; a pin-shape lint (`backend/tests/test_image_pins.py`) fails CI on any drop. Refresh via `scripts/pin_base_images.sh` (offline — talks to the Docker Hub registry API directly). Policy in [`docs/deployment/image-pins.md`](docs/deployment/image-pins.md).
- **`pip-audit` in CI with zero findings** ([#29](https://github.com/A-Qaadir/rizalo/pull/29), Phase 9c). Coordinated `fastapi 0.120.4 → 0.170.9` + `redis 5.3.0 → 6.4.0` bump cleared 19 transitive CVEs (14 pyjwt + 5 starlette). New CI job fails on any unignored advisory; no mass-ignore file needed.
- **Cosign keyless signing + SLSA build-provenance on published images** ([#33](https://github.com/A-Qaadir/rizalo/pull/33), Phase 9e). Every image the release workflow pushes to GHCR is signed with the workflow's GitHub OIDC identity (no static key material) and carries a SLSA provenance attestation — verifiable with public Sigstore infrastructure. Release notes carry the exact `cosign verify` command. Runbook: [`docs/deployment/image-signing.md`](docs/deployment/image-signing.md).

### Operations

- **Kubernetes reference manifests** ([#30](https://github.com/A-Qaadir/rizalo/pull/30), Phase 9d). `infrastructure/k8s/base/` kustomize base mirrors the compose shape: Namespace (PSA `restricted`), ConfigMap, Secret template (populated copy stays out of the repo), Postgres StatefulSet, Redis Deployment, one-shot `migrate` Job, two-replica `api` Deployment with zero-downtime rollout, pod anti-affinity, `readOnlyRootFilesystem` + `runAsNonRoot` + all caps dropped. New CI `k8s-lint` job runs `kubeconform` offline on every push. ADR addendum in [ADR-0012](docs/architecture-decisions/ADR-0012-production-deployment.md).
- **CI is green for the first time.** Prior to #29 the CI workflow had been silently failing on every push since it was introduced in Phase 8c — the test suite was run locally with `ENVIRONMENT=local` but CI set `ENVIRONMENT=ci`, which made every `X-Dev-Tenant` test silently 401. Also fixed: Dockerfile `--no-index` + missing `setuptools` in slim (two-step install with `--no-build-isolation`), lint calibration (ruff `N818`/`B008`/`E501` ignored as FastAPI / test idioms), and a sandbox test that worked on Windows but failed on Linux's mode-0700 tempdirs. All five CI jobs have been green on every subsequent push.

### Developer experience

- **Landing-page README + real `CONTRIBUTING.md` + issue/PR templates** ([#28](https://github.com/A-Qaadir/rizalo/pull/28)). Hero shape with badges that mean something, a mermaid architecture diagram GitHub renders natively, a contribution flow that matches how Phase 7–9 PRs actually shipped, and bug / feature / security-redirect issue templates.
- **Frontend wired to the real backend** ([#32](https://github.com/A-Qaadir/rizalo/pull/32), Phase 9g). Typed API client (`ApiError` with the backend's error envelope parsed out, AbortController-aware). Live `HealthBadge` polls `/healthz` in the Topbar. `/dashboard/repositories` page fetches `GET /repositories` with the full loading / error / empty / success / access-denied state matrix per [CLAUDE.md §6](CLAUDE.md). No mocks. No fabricated data.

### Design (implementation deferred)

- **ADR-0013 — OIDC adapter design** ([#31](https://github.com/A-Qaadir/rizalo/pull/31), Phase 9f). Locks the shape of OIDC sign-in before code moves: Authorization Code + PKCE against any compliant provider, provider-neutral `OidcAdapter` Protocol, three identity-to-tenant mapping modes, browser sessions via encrypted cookie alongside existing bearer tokens, explicit out-of-scope list (SAML, RP-initiated logout, RIZALO-side MFA enforcement, social sign-in). **Implementation is gated on the integration-test IdP choice** (Google Workspace / Okta / Entra ID / Authentik).

### Known limitations removed from v0.1.0

- ~~Tokens don't expire automatically~~ → opt-in `ttl_days` at mint ([#26](https://github.com/A-Qaadir/rizalo/pull/26)).
- ~~Image digest pinning is a Phase 9 task~~ → done ([#27](https://github.com/A-Qaadir/rizalo/pull/27)).
- ~~`pip-audit` is manual~~ → runs in CI on every push ([#29](https://github.com/A-Qaadir/rizalo/pull/29)).
- ~~No k8s manifests in-tree~~ → kustomize base + offline lint ([#30](https://github.com/A-Qaadir/rizalo/pull/30)).
- ~~Image signing (cosign) pending~~ → keyless signing + SLSA provenance on every release-workflow push ([#33](https://github.com/A-Qaadir/rizalo/pull/33)).
- ~~Frontend scaffolded but not wired~~ → `HealthBadge` + repositories list against the real API ([#32](https://github.com/A-Qaadir/rizalo/pull/32)).

### Still deferred (explicit, honest)

- **OIDC / SSO implementation.** Design locked in ADR-0013; code waits on the IdP choice. Bearer tokens continue to work unchanged.
- **Vector search.** Baseline lexical recall measured + trigger live (ADR-0008); pgvector adoption stays data-driven.
- **Helm chart, Ingress, HPA, NetworkPolicy in-tree.** Deliberately out of `infrastructure/k8s/base/` ([explained](infrastructure/k8s/README.md)) — operator-layer concerns.
- **`--forwarded-allow-ips '*'` operator responsibility.** Unchanged from v0.1.0 — the deployment shape assumes a reverse proxy in front of port 8000.

### How it was built

Eight merged PRs across Phase 9, each independently reviewed in CI, each with tests (or a documented reason why a test would be a waste):

| PR | Phase | Title |
|---|---|---|
| [#26](https://github.com/A-Qaadir/rizalo/pull/26) | 9a | Token expiry + rotation |
| [#27](https://github.com/A-Qaadir/rizalo/pull/27) | 9b | Base-image SHA256 pinning + refresh runbook + CI lint |
| [#28](https://github.com/A-Qaadir/rizalo/pull/28) | — | GitHub page polish (landing README, CONTRIBUTING, templates) |
| [#29](https://github.com/A-Qaadir/rizalo/pull/29) | 9c | Dep bump + pip-audit in CI + the 3 real CI failures |
| [#30](https://github.com/A-Qaadir/rizalo/pull/30) | 9d | Kubernetes reference manifests + CI dry-run lint |
| [#31](https://github.com/A-Qaadir/rizalo/pull/31) | 9f | ADR-0013 OIDC adapter design |
| [#32](https://github.com/A-Qaadir/rizalo/pull/32) | 9g | Frontend wired to the real backend |
| [#33](https://github.com/A-Qaadir/rizalo/pull/33) | 9e | cosign keyless signing + SLSA provenance |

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

[Unreleased]: https://github.com/A-Qaadir/rizalo/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/A-Qaadir/rizalo/releases/tag/v0.2.0
[0.1.0]: https://github.com/A-Qaadir/rizalo/releases/tag/v0.1.0
