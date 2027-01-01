# Kubernetes deployment

Reference manifests for deploying RIZALO to a Kubernetes cluster. These manifests are the same shape as the production compose file (see [ADR-0012](../../docs/architecture-decisions/ADR-0012-production-deployment.md)): a one-shot `migrate` Job, then a long-running `api` Deployment, both pulling the same `@sha256`-pinned image.

## Layout

```text
k8s/
  base/                         Vanilla manifests, overlay-ready
    namespace.yaml              The rizalo namespace
    configmap.yaml              Non-secret config (ENVIRONMENT, WORKERS, …)
    secret.example.yaml         Shape of the Secret operators must create
    postgres.yaml               StatefulSet + Service (for getting-started;
                                operators with a managed DB point the app
                                at that instead and delete this file)
    redis.yaml                  Deployment + Service (same caveat)
    migrate-job.yaml            One-shot alembic upgrade head
    api.yaml                    Deployment (2 replicas) + Service
    kustomization.yaml          Ties it all together
```

## Applying it

```bash
# 1. Create the namespace
kubectl apply -f base/namespace.yaml

# 2. Create the Secret with your real values. DO NOT commit this.
cp base/secret.example.yaml my-secret.yaml
# …edit my-secret.yaml to fill POSTGRES_PASSWORD, METRICS_TOKEN,
#    optionally ANTHROPIC_API_KEY…
kubectl apply -f my-secret.yaml
rm my-secret.yaml   # or move it out of the repo

# 3. Apply the base (optionally after `kustomize edit` to pin the
#    image tag you want)
kubectl apply -k base/

# 4. Watch the migration complete, then the api come up
kubectl -n rizalo wait --for=condition=complete job/migrate --timeout=120s
kubectl -n rizalo rollout status deploy/api
```

## What's in, what's out

**In scope:** a reproducible starter that matches the compose shape and satisfies the security posture ADRs (non-root, read-only rootfs where possible, no host docker socket).

**Out of scope (intentional):**
- Ingress. Ingress class, TLS, and hostnames are cluster-specific; the `api` Service is ClusterIP. Operators add their own Ingress / Gateway / service mesh.
- HPA. Worker count (`WORKERS` env) handles uvicorn-level concurrency; pod-level autoscaling is a tuning decision the operator makes with real load data.
- PodSecurityPolicies / PSA labels. Namespace-level policy is cluster-wide configuration.
- Network policies. The compose file assumes a reverse proxy boundary; on k8s the NetworkPolicy shape depends on your CNI (Calico, Cilium, etc.) and is best authored against the running cluster.
- Helm chart. Kustomize is in-tree; Helm can come in a follow-up PR if operators ask.

## Security posture mapping

| ADR claim | How the k8s manifests honour it |
|---|---|
| Non-root runtime ([ADR-0012](../../docs/architecture-decisions/ADR-0012-production-deployment.md)) | `securityContext.runAsNonRoot: true`, `runAsUser: 10001` |
| No host docker socket ([CLAUDE.md §5](../../CLAUDE.md)) | No `hostPath` volumes anywhere |
| Fail-loud on missing secrets ([ADR-0012](../../docs/architecture-decisions/ADR-0012-production-deployment.md)) | `valueFrom.secretKeyRef` with no default; a missing key wedges the pod in `CreateContainerConfigError` — visible immediately |
| `/metrics` gated by env var ([ADR-0011](../../docs/architecture-decisions/ADR-0011-observability-cardinality.md)) | `METRICS_TOKEN` is a Secret ref; if unset the container boots with the env var empty and `/metrics` 404s |
| Image pinned by digest ([image-pins.md](../../docs/deployment/image-pins.md)) | The base `kustomization.yaml` carries a placeholder tag; operators substitute a specific `@sha256` via `kustomize edit set image` |

## CI lint

`.github/workflows/ci.yml` runs `kubectl --dry-run=client` on every manifest in `base/` on each push. That catches YAML errors and schema violations without needing a live cluster.
