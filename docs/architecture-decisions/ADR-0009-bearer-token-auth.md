# ADR-0009 — Bearer token authentication

- **Status:** Accepted (Phase 7d).
- **Date:** 2026-12-30
- **Supersedes:** The `X-Dev-Tenant` header, which is now accepted only when `ENVIRONMENT=local`.

## Context

Up through Phase 6 the backend identified the caller from an `X-Dev-Tenant` HTTP header — fast to work with, but trivially spoofable. A real production surface needs a real credential.

Constraints:

1. The platform is multi-tenant; a stolen token must not be usable against another tenant.
2. Humans and machines both need tokens — browser flows and CI pipelines.
3. The token value must never be recoverable from the database, even by someone with full SQL access.
4. Rotation and revocation must be instant.
5. No third-party identity provider dependency in Phase 7 (OIDC lands later).

## Decision

Backend-issued bearer tokens, prefixed `rzlo_` and followed by 32 hex characters (128 bits of entropy).

- **Storage:** only the SHA-256 hash lives in `api_tokens.token_hash`. The plaintext is returned exactly once at mint time.
- **Verification:** `hmac.compare_digest` on the hash — constant-time, so no timing oracle for token-prefix brute force.
- **Scope:** each token belongs to exactly one tenant. The tenant id is stored on the row and returned by `verify()`; the request pipeline uses it to populate `Principal.tenant_id`, which every tenanted query filters on.
- **Transport:** `Authorization: Bearer rzlo_<hex>`. The `X-Dev-Tenant` fallback remains but `app/tenancy.py::get_principal` rejects it unless `settings.environment == "local"`.
- **Lifecycle:** mint / list-for-tenant / revoke. Revoke is a hard delete — revoked tokens stop working on the next request, not "soon".
- **Expiry (added Phase 9a):** optional `ttl_days` at mint time (1..365). NULL `expires_at` preserves the pre-0010 behaviour for existing tokens. `verify()` raises a distinct `ExpiredToken` so the surface returns `401 token expired` — a client can offer "rotate" instead of a generic auth error. Revoke beats expiry: a revoked-and-expired token raises `RevokedToken`, not `ExpiredToken`.

## Consequences

**Positive**
- Stolen tokens are scoped to one tenant; the blast radius is bounded.
- A database dump reveals only hashes.
- Revocation is immediate.
- No external identity dependency to operate.

**Negative**
- No per-user audit trail yet — tokens are tenant-scoped, not user-scoped. OIDC/SSO (planned post-v0.1) adds the per-user layer.
- Tokens that opt OUT of expiry (no `ttl_days` at mint) are still immortal until revoked — the back-compat default. A future ADR may make a non-null TTL mandatory once we have per-user tokens; right now a non-null default would break automation that mints service tokens without being ready to rotate them.
- The `rzlo_` prefix means a leaked token is easy for a scanner to catch — good for incident response, but also a signpost for attackers crawling GitHub. `backend/scripts/security_sweep.py` scans for this pattern (ADR-0012).

## Rejected alternatives

- **JWT.** Rejected for Phase 7: JWT revocation is painful without a server-side session store, and we gain nothing in a single-backend topology.
- **OIDC / OAuth2.** Deferred — correct for humans eventually, but requires an identity provider commitment outside the scope of the Phase-7 security surface.
