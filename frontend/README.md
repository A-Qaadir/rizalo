# frontend/

RIZALO frontend — Next.js 16 (App Router) + React 19 + TypeScript strict + Tailwind v4.

## Status

Phase 3 foundation. No fabricated data; every page has loading / error / empty / success / access-denied states.

## Dev

```powershell
npm install
npm run dev
```

Opens at http://localhost:3000.

## Layout

See `docs/architecture/frontend-structure.md` in the repo root for the canonical layout. Shortform:

- `src/app/` — Next routes.
  - `(auth)/` — login, signup.
  - `(dashboard)/` — workspace shell, projects.
- `src/components/ui/` — primitives.
- `src/components/layout/` — Sidebar, Topbar.
- `src/components/shared/` — EmptyState, ErrorState, LoadingState, AccessDeniedState, DemoBadge.
- `src/lib/` — helpers.

## Backend

Not here yet. Auth and projects are wired to the BFF stub at `src/lib/api-client/` which currently returns mock responses labelled with the `demo` badge. The real API arrives in Phase 4.
