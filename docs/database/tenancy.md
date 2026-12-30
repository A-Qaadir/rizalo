# Tenancy

**Status:** Phase 2 draft.

## Model

RIZALO is **single-database, row-scoped multi-tenant**. Every domain row carries `tenant_id UUID`. The "tenant" is an **organization**.

## Enforcement layers

1. **ORM session filter** (SQLAlchemy event): every SELECT/UPDATE/DELETE on a tenant-scoped table receives `WHERE tenant_id = :current_tenant` injected unless an explicit `admin_elevation` context is active.
2. **Service layer** validates the current user has access to the tenant.
3. **Route handler** never trusts path parameters; it re-resolves entities through the service.
4. **DB** holds the `tenant_id NOT NULL` constraint and a composite `(tenant_id, …)` index on hot columns.

A bug in any one layer can leak. Two bugs in distinct layers are needed to leak in practice. **The Phase 8 isolation test suite verifies all four layers.**

## Admin elevation

Rarely used (e.g., migrations, support flows). Triggers:

- Explicit `with admin_elevation(reason=…):` context.
- Sets a request-scoped flag; the ORM filter is bypassed.
- Every DB op inside the context emits an `AuditLog(action='admin_elevation.use', …)` row.

## Cross-tenant *references*

Only the minimum admissible: a user is cross-tenant (one identity, many memberships). `user_id` is **not** tenant-scoped; `organization_members` and `workspace_members` resolve which tenants a user may access.

## Isolation test suite (Phase 8)

Automated matrix:

- For each API route × each tenant-scoped table: a user of tenant A attempting to read/write a tenant-B resource must receive `404` (never `403`, to avoid leaking existence).
- Property tests with randomised tenant pairs.
- One generator per table populates two tenants' rows and asserts queries from one return only its own rows.

Result: 0 leaks is the release-blocker baseline.
