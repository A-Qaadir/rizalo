# ADR-0012 — Production deployment shape

- **Status:** Accepted (Phase 8a).
- **Date:** 2026-12-30

## Context

Phase 7 produced a modular monolith (one FastAPI app, one Postgres, one Redis) with a security surface worth protecting (ADR-0009, ADR-0010). Phase 8 needs a deployment story that other engineers can reproduce and that an orchestrator (compose, ECS, k8s) can consume without rewriting.

Four questions had to be settled:

1. How does the container image minimise runtime surface?
2. How do migrations run relative to the serving process?
3. How are secrets expressed, and what happens when they're missing?
4. How is the API exposed vs. backing services?

## Decision

### Image shape — multi-stage, non-root, tini as PID 1

- **Stage 1 (builder)** has `build-essential + libpq-dev`; compiles wheels into `/wheels`.
- **Stage 2 (runtime)** installs the pre-built wheels and holds **only** `libpq5 + curl + tini`. No compiler in the shipped image.
- Runs as uid 10001, fixed so bind-mounted volumes are predictable across hosts.
- `tini` as PID 1 reaps zombies and forwards `SIGTERM` to uvicorn's worker children — the orchestrator's graceful-shutdown signal actually propagates.
- `HEALTHCHECK` against `/healthz`, so the orchestrator doesn't need a separate probe config.

### Migrations — out-of-band, never inline on serving-pod startup

The container ENTRYPOINT is `/usr/local/bin/entrypoint.sh`, which accepts three commands:

| Command | Behaviour |
|---|---|
| `serve` (default) | run `alembic upgrade head` (unless `SKIP_MIGRATIONS=1`), then `uvicorn --workers $WORKERS --proxy-headers` |
| `migrate` | run `alembic upgrade head` and exit 0 — intended for a one-shot k8s Job or compose service |
| anything else | `exec "$@"` — preserves `docker run … bash` for debugging |

The production compose uses a dedicated `migrate` service that runs to completion before `api` starts (`depends_on.service_completed_successfully`). Serving pods run with `SKIP_MIGRATIONS=1` so they do not race.

### Secrets — fail loud at boot

`app/config.py` uses `pydantic-settings` with `Field(...)` (no default) on `DATABASE_URL` and `REDIS_URL`. A missing one crashes the process at startup, not silently with a fallback. The production compose extends this to `POSTGRES_PASSWORD` and `METRICS_TOKEN` via `${VAR:?message}` interpolation — `docker compose config` fails before anything starts.

### Network — API is the only external surface

The production compose exposes port 8000 for the API. Postgres and Redis are reachable only on the compose network; the operator is expected to place a real reverse proxy (nginx / caddy / ALB) in front of the API. `--proxy-headers --forwarded-allow-ips '*'` on uvicorn trusts `X-Forwarded-*` precisely because the container is not reachable from outside the service mesh — enforcing that boundary is an operator responsibility (documented in SECURITY.md).

## Consequences

**Positive**
- Tiny runtime image (no compiler, no dev headers).
- Graceful shutdown works without a custom signal handler.
- Migrations and serving are decoupled; rolling restarts don't fight alembic.
- `METRICS_TOKEN=unset` → `/metrics` returns 404; there is no accidental exposure in default deployments.

**Negative**
- The multi-stage build is slightly longer than a single-stage one.
- `--forwarded-allow-ips '*'` requires an operator to actually place a reverse proxy; a misconfigured deployment that exposes 8000 directly would trust client-supplied headers.
- No k8s manifests in this ADR. Compose is the Phase 8 reference target; manifests are a Phase 9 concern once the first operator picks one.

## Addendum — Phase 9d: Kubernetes reference manifests (2027-01-02)

[`infrastructure/k8s/base/`](../../infrastructure/k8s/base/) now carries a kustomize base that mirrors the compose shape: Namespace (with PSA `restricted`), ConfigMap + Secret template, Postgres StatefulSet, Redis Deployment, one-shot `migrate` Job, and a two-replica `api` Deployment with zero-downtime rollout, soft pod anti-affinity, and `readOnlyRootFilesystem` + `runAsNonRoot` + all caps dropped.

Operators with a managed Postgres/Redis delete the in-tree `postgres.yaml`/`redis.yaml` and point the DSNs in the Secret at their managed instances. Ingress, HPA, Helm, and NetworkPolicy are deliberately out of scope ([`infrastructure/k8s/README.md`](../../infrastructure/k8s/README.md) explains why) — cluster-specific concerns that belong at the operator layer, not in the reference manifests.

The Secret is a **template**, never a populated file. A missing `secretKeyRef` wedges the pod in `CreateContainerConfigError` immediately — fail-loud, same posture as the compose `${VAR:?}` interpolation.

CI runs `kubectl kustomize … | kubectl apply --dry-run=client` on every push — catches YAML/schema errors without needing a live cluster.

## Addendum — Phase 9b: base-image digest pinning (2026-12-31)

Every `FROM` in `backend/Dockerfile` and every `image:` in the compose files now carries a `@sha256:<64 hex>` suffix alongside the human-readable tag. A floating tag like `postgres:16-alpine` is a promise you cannot verify; a digest is an identity.

The refresh procedure is scripted (`scripts/pin_base_images.sh` talks to Docker Hub's registry API directly — no local Docker daemon needed) and the policy is in [`docs/deployment/image-pins.md`](../deployment/image-pins.md). A new pin-shape lint ([`backend/tests/test_image_pins.py`](../../backend/tests/test_image_pins.py)) fails CI if any `FROM` or `image:` grows a reference without a digest, so this cannot silently decay.
