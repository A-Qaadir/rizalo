# API conventions

**Status:** Phase 2 draft. Normative contract: `openapi.yaml`.

## Versioning

- URL-based: `/v1/…`.
- Breaking changes go in `/v2/…` with an overlap period. `v1` is maintained until formally sunset in release notes.

## Resource naming

- Plural nouns. Hierarchical paths reflect ownership: `/v1/projects/{projectId}/repositories/{repoId}/scans`.
- IDs are URL-safe UUID v7.

## Verbs

- `GET` idempotent reads.
- `POST` create or trigger a non-idempotent action (job creation). Uses `Idempotency-Key` header when safe.
- `PATCH` partial update.
- `PUT` for full replacement; used sparingly.
- `DELETE` soft-delete.

## Error envelope

```json
{
  "error": {
    "type": "https://rizalo.dev/errors/permission-denied",
    "title": "Permission denied",
    "status": 403,
    "detail": "Viewer role cannot submit scans.",
    "code": "rbac.insufficient_role",
    "correlation_id": "01HJ…",
    "fields": { "role": "viewer", "required": "developer" }
  }
}
```

- `type` is a stable URL identifier for the problem class.
- `code` is a machine-parseable short string.
- `correlation_id` is always present; the UI surfaces it in the error state.

## Pagination

Cursor-based, forward-only by default:

```
GET /v1/projects/{id}/repositories?limit=25&cursor=abc
→ { "items": [...], "next_cursor": "def", "has_more": true }
```

Server caps `limit` (typical 100). Offset pagination is **not** offered on tenant-shared endpoints.

## Filtering and sorting

- `filter[field]=value` repeatable.
- `sort=field,-other` (minus prefix descending).
- Server rejects unknown fields with a typed error.

## Idempotency

- `Idempotency-Key: <uuid>` required on `POST` endpoints that create a resource. Server deduplicates per tenant for 24 hours.

## Authentication

- Bearer tokens (short-lived access + refresh). Session rotation on refresh.
- Agents: mTLS plus `Agent-Authorization: Bearer <job-scoped token>`.

## Rate limiting

- Per user + per tenant. Hits include `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`.
- 429 response uses the standard error envelope with `type` = `.../rate-limited`.

## Permission claims per resource

Every resource response includes a `_claims` block:

```json
"_claims": { "can_edit": true, "can_delete": false, "can_run_scan": true }
```

The UI renders from claims, not from role names.

## WebSocket channels

- `/v1/ws` requires session; subscribes to channels like `jobs:{id}`, `projects:{id}:investigations`.
- Server pushes typed events; clients never execute server-sent commands.
