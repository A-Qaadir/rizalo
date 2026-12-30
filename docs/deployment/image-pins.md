# Base-image pin policy

Every container we build or run is pinned to a specific `@sha256:…` digest alongside its human-readable tag. A floating tag (`python:3.12-slim`) is a promise you cannot verify; a digest is an identity.

## What's pinned

| File | Image | Why |
|---|---|---|
| `backend/Dockerfile` | `python:3.12-slim` (builder + runtime, same digest) | runtime stage must not pick up a newer Python patch than the stage we built wheels against |
| `infrastructure/compose/docker-compose.prod.yml` | `postgres:16-alpine`, `redis:7-alpine` | production reproducibility |
| `infrastructure/compose/docker-compose.yml` | same digests as prod | dev catches upstream behaviour changes before prod does |

The pin-shape lint ([`backend/tests/test_image_pins.py`](../../backend/tests/test_image_pins.py)) fails CI if any of these files grows a `FROM` or `image:` reference without a `@sha256:…` suffix.

## When to refresh

Refresh pins when **any** of the following happens:

- A security advisory affects one of the pinned images (check `postgres:16-alpine` release notes, `python:3.12-slim` Debian `slim` CVE feeds).
- We intentionally rebase onto a new minor (e.g. `python:3.12-slim` → `python:3.13-slim`).
- A quarterly audit falls due, whichever comes first.

Never silently bump a pin in an unrelated PR. A pin change is a supply-chain decision; it gets its own PR and its own line in the CHANGELOG.

## How to refresh

```bash
bash scripts/pin_base_images.sh
git diff backend/Dockerfile infrastructure/compose/
```

The script talks to Docker Hub's registry API directly — no local Docker daemon required, so this works in CI and on any developer machine.

If `git diff` is empty, everything is already current and no PR is needed.

If it has changes:

1. Read the changelog for each bumped image. Write one sentence per bump into the PR body.
2. Update the `refreshed YYYY-MM-DD` comment above each bumped pin.
3. Add a `[Unreleased]` entry in `CHANGELOG.md` under `### Security` or `### Changed`.
4. Open the PR as **scope = supply-chain**, not bundled with feature work.

## Why this matters

A floating tag like `postgres:16-alpine` is a moving target: the same `docker pull` on Monday and Wednesday can yield different images. If a tagged image is quietly rebuilt — whether by an upstream maintainer patching a CVE or by an attacker who compromised a registry — a pinned build keeps shipping the bits we reviewed. The cost is that we must do the review and refresh explicitly. That is the correct trade.

## Related

- [ADR-0012 — Production deployment shape](../architecture-decisions/ADR-0012-production-deployment.md)
- [SECURITY.md § Supply chain](../../SECURITY.md)
