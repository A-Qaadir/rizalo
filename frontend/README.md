# frontend/

RIZALO frontend — Next.js 16 (App Router) + React 19 + TypeScript strict + Tailwind v4.

## Status

Phase 9g: real backend is wired. The Topbar carries a live backend-health badge that polls `GET /healthz` every 30s, and `/dashboard/repositories` fetches `GET /repositories` with the full loading / error / empty / success / access-denied state matrix.

## Dev

```powershell
# 1. Start the backend stack (Postgres + Redis + api)
cd ..
docker compose -f infrastructure/compose/docker-compose.yml up -d
cd frontend

# 2. Frontend env
cp .env.local.example .env.local
# (edit if your backend isn't at http://localhost:8000)

# 3. Run
npm install
npm run dev
```

Opens at http://localhost:3000. The health badge turns green once the backend responds.

The dev flow uses the `X-Dev-Tenant` header, accepted by the backend only when `ENVIRONMENT=local` (see [ADR-0009](../docs/architecture-decisions/ADR-0009-bearer-token-auth.md)). Production will use OIDC sessions per [ADR-0013](../docs/architecture-decisions/ADR-0013-oidc-adapter-design.md) once an IdP is picked.

## Layout

See `docs/architecture/frontend-structure.md` in the repo root for the canonical layout. Shortform:

- `src/app/` — Next routes.
  - `(auth)/` — login, signup.
  - `(dashboard)/` — workspace shell, projects.
- `src/components/ui/` — primitives.
- `src/components/layout/` — Sidebar, Topbar.
- `src/components/shared/` — EmptyState, ErrorState, LoadingState, AccessDeniedState, DemoBadge.
- `src/lib/` — helpers.

## Backend integration

- `src/lib/config.ts` — reads `NEXT_PUBLIC_API_URL`, fail-loud on unset.
- `src/lib/api.ts` — typed API client. Every request goes through `request()` for uniform auth + error-envelope handling. Non-2xx throws `ApiError` with the backend's `{error: {code, message, correlation_id}}` envelope parsed out.
- `src/components/shared/HealthBadge.tsx` — live backend-health with loading / error / success states (no "empty" — /healthz either answers or errors).
- `src/app/dashboard/repositories/page.tsx` — all five states per [CLAUDE.md §6](../CLAUDE.md).

No mocks. No fabricated data. If the backend isn't running, the UI says so.
