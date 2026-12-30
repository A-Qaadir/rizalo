# Frontend structure

**Status:** Phase 2 draft.

Next.js App Router. Feature-based folders; **no business logic in components**.

```
frontend/
  package.json
  tsconfig.json
  next.config.ts
  tailwind.config.ts
  src/
    app/                              # Next.js routes
      (auth)/
        login/
        signup/
      (dashboard)/
        layout.tsx                    # shell with nav
        page.tsx                      # workspace overview
        projects/
          [projectId]/
            page.tsx                  # project overview
            brain/
            graph/
            testing/
            runtime/
            investigations/
              [investigationId]/
            repairs/
              [candidateId]/
            security/
            risk/
            memory/
            releases/
            copilot/
            settings/
      admin/
        audit/
        integrations/
        permissions/
        teams/
      api/                            # Next route handlers only for
                                      # frontend-owned concerns (BFF, uploads).
                                      # All business endpoints live on FastAPI.
    components/
      ui/                             # shadcn/ui primitives (button, dialog, ...)
      layout/                         # Shell, Sidebar, Breadcrumbs, PageHeader
      shared/                         # SourceReference, EvidenceList, DiffView,
                                      # VerificationBadge, RiskBreakdown,
                                      # AutonomyBadge
    features/
      <feature>/
        hooks/
        api/                          # React Query hooks wrapping the SDK
        views/                        # pure presentational components
        schemas/                      # zod schemas mirroring OpenAPI
    hooks/
    lib/
      api-client/                     # generated from OpenAPI
      auth/
      permissions/                    # client-side mirror of backend RBAC
      date/
      format/
    services/                         # orchestration across features
    types/                            # generated types from OpenAPI
    styles/
      globals.css
      tokens.css                      # design tokens — see docs/design/
  tests/
    e2e/                              # Playwright
    unit/                             # Vitest
```

## Non-negotiables

- **Every page has** loading, error, empty, success, and access-denied states. A page with only the success state is a bug.
- **No dead controls.** A control that doesn't do the thing it names is deleted.
- Permission-aware controls are driven by claims the API returns alongside each resource. The UI never guesses what the user can do.
- No fabricated data in production. Demo data, if used, carries a visible `demo` badge and never shares a layout with real data.
- Strict TypeScript (`"strict": true`, `"noUncheckedIndexedAccess": true`).

## State

- Server state: **React Query**.
- Form state: **React Hook Form** + zod.
- UI-local state: component state.
- No global Redux-like store planned for Phase 3.

## Styling

- Tailwind CSS with the tokens defined in `docs/design/tokens.md` (Phase 3).
- Dark-first, WCAG AA contrast target.
- shadcn/ui components are *copied in* and styled against the tokens; we do not import a design-system package as a black box.

## Routing & auth

- Next middleware checks session; API responses include RBAC claims used to render.
- The frontend never relies on route hiding for security. The backend is source of truth.

## Accessibility baseline

- Keyboard navigation for all interactive controls.
- Focus traps in dialogs; focus return on close.
- `aria-live="polite"` for toast / status messages.
- Automated a11y tests on the critical pages in Phase 8.
