# ADR-0013 — OIDC adapter design (implementation deferred)

- **Status:** Proposed (Phase 9f). Design is accepted; implementation waits on the IdP choice.
- **Date:** 2027-01-02
- **Extends:** [ADR-0009](ADR-0009-bearer-token-auth.md) — bearer tokens stay; OIDC adds a new identity source that mints them.

## Context

ADR-0009 shipped bearer tokens (`rzlo_<32 hex>`) as the primary auth mechanism for v0.1.0. They solve the "service talks to RIZALO" problem well, but they explicitly defer the "human talks to RIZALO" problem: tokens are tenant-scoped, not user-scoped, and there is no audit trail per human. That was the right scope for v0.1.

For v0.2 we want human sign-in without inventing our own identity plane. The right move is an **OIDC adapter**: let an operator point RIZALO at any OIDC provider (Google Workspace, Okta, Entra ID, Authentik, Keycloak, …), do the standard Authorization Code + PKCE flow, and mint a tenant-scoped session once we know who the human is.

Three things had to be settled before code can start:

1. Which provider(s) does the initial release support?
2. How do OIDC identities map to RIZALO tenants?
3. What is the relationship between an OIDC session and an `ApiToken`?

The implementation cost of the first question is minor (it's a config change per provider), but the **contractual** cost is large (different providers surface different claims, groups, and MFA guarantees). Until the user and I agree on an initial provider, the adapter can be drafted but not shipped.

## Decision (design only)

### Flow

Authorization Code + PKCE against any compliant OIDC provider.

```
Browser                RIZALO API                 OIDC Provider
   │ 1. GET /auth/login   │                            │
   ├─────────────────────>│                            │
   │                      │ 2. 302 → /authorize?…      │
   │<─────────────────────│  (with PKCE challenge +    │
   │                         state + nonce)            │
   │ 3. → provider                                     │
   ├───────────────────────────────────────────────────>
   │                                                   │  4. user signs in,
   │                                                   │     consents to scopes
   │ 5. 302 → /auth/callback?code=…&state=…            │
   │<───────────────────────────────────────────────────
   ├─────────────────────>│                            │
   │                      │ 6. POST /token             │
   │                      ├────────────────────────────>
   │                      │    code + verifier         │
   │                      │<────────────────────────────
   │                      │    id_token + access_token │
   │                      │                            │
   │                      │ 7. verify id_token         │
   │                      │    (JWKS, iss, aud,        │
   │                      │     exp, nonce)            │
   │                      │                            │
   │                      │ 8. mint session +          │
   │                      │    maybe RIZALO ApiToken   │
   │<─────────────────────│    Set-Cookie + redirect   │
   │                      │                            │
```

### Provider-neutral `OidcAdapter` protocol

One Python Protocol with three concrete implementations at launch — the operator picks one via env. The Protocol is the contract; provider-specific quirks stay inside their implementation.

```python
class OidcAdapter(Protocol):
    name: str                                # "google" | "okta" | "authentik" | ...
    def authorize_url(self, state: str, pkce_challenge: str) -> str: ...
    async def exchange_code(self, code: str, pkce_verifier: str) -> OidcTokens: ...
    def verify_id_token(self, raw_jwt: str, expected_nonce: str) -> IdTokenClaims: ...
    def tenant_hint(self, claims: IdTokenClaims) -> str | None: ...
```

`tenant_hint()` is the provider-specific claim-to-tenant mapping (see below).

### Identity → tenant mapping

Three mapping modes, selected per tenant via a `tenant_oidc_rules` table:

| Mode | Shape | Use case |
|---|---|---|
| `email_domain` | match on `claims["email"]` suffix | company Google Workspace |
| `group_claim` | match on a group name in `claims["groups"]` / `claims["cognito:groups"]` / provider-specific | Okta / Entra AD groups |
| `allow_list` | match on a list of literal `sub` / `email` values | very small teams, testing |

A claim that maps to **zero** tenants is a 401. A claim that maps to **more than one** tenant sends the user to a tenant-picker page — no implicit "first match wins"; that's a footgun.

### Session ↔ ApiToken

Two surfaces, neither replaces the other:

- **Web session** (browser). Short-lived encrypted cookie (`Secure`, `HttpOnly`, `SameSite=Lax`), carries the resolved `tenant_id` + `user_id` + OIDC subject, expires in 8h. Renewed by silent `prompt=none` on the next request after 7h. No refresh tokens held server-side.
- **Programmatic bearer** (CLI, CI). The user's session can mint a rotating `ApiToken` via `POST /tokens` — exactly as today (ADR-0009), but now with `user_id` populated on the row (today's `ApiToken.user_id` is a TODO). Revocation is per-user, per-token, immediate.

The session is **not** a bearer token wrapper: an API request with a session cookie still goes through `get_principal()`; `get_principal()` now knows how to resolve either a `Bearer rzlo_…` OR a `Cookie: rizalo_session=…`.

### Mandatory OIDC claims

The adapter refuses a token without: `sub`, `aud` (matching our registered client_id), `iss` (matching the adapter's configured issuer), unexpired `exp`, and the `nonce` we issued in step 2. `email_verified: true` required when mapping by `email_domain`.

### Deliberately out of scope for the first OIDC release

- SAML. OIDC covers every provider we care about in v0.2; SAML adds XML, assertions, and three more CVE classes for no new capability.
- Provider-initiated logout (RP-Initiated Logout). Our logout endpoint clears our cookie; the user signs out of the IdP separately. Adding RP-Initiated Logout is a future ADR.
- MFA enforcement by RIZALO. We rely on the IdP's MFA; we surface whether the `amr` claim proves MFA but don't enforce a minimum. Enforcement belongs with the IdP policy.
- Social sign-in (pure Google OAuth without an enterprise OIDC layer). We want an identity-provider relationship, not "anyone with a Gmail account".

## Consequences

**Positive**
- Standard protocol, minimal lock-in, works with anything OIDC-compliant.
- Audit trail per human (populates `ApiToken.user_id`, gives us "who made this call").
- Session revocation is immediate (clear the cookie server-side).
- The adapter protocol means a new provider is one file, not a rewrite.

**Negative / trade-offs**
- **Implementation waits on a provider choice.** We cannot ship a "works with any OIDC" library without picking one IdP to integration-test against (the spec is consistent; provider behaviour on edge cases is not). The list is in "Implementation gating" below.
- A missed session-renewal window kicks the user back to sign-in. Acceptable for the primary "login once per workday" pattern; a noisy annoyance for long-running browser sessions.
- Cookie-based sessions bring CSRF back into scope. The implementation PR ships with `SameSite=Lax` + a double-submit token on POST/PUT/DELETE; both decisions will get their own sub-ADR at implementation time.

## Rejected alternatives

- **Roll our own username/password** → rejected. The rule in the golden rule's spirit: RIZALO doesn't ship undifferentiated infrastructure when a boring standard does the job.
- **JWT sessions** (no server-side state) → rejected. JWT revocation is painful without a store; since we already have one (`ApiToken` table), a server-side session is cheaper and gives us instant revoke.
- **Magic-link email** → a valid standalone v0.2 option, but it does not answer the "who is this human in the org?" question. Complementary, not a substitute; can land later.

## Implementation gating

Implementation starts once the following are agreed:

- [ ] **Which IdP is the integration-test reference?** One of: Google Workspace, Okta, Microsoft Entra ID, Authentik (self-hosted). The adapter protocol is the same; the test suite needs a specific issuer.
- [ ] **How is the OIDC client secret stored?** New key in `Secret` / `.env.example`, failing loud if unset when OIDC is enabled.
- [ ] **What is the default for the session cookie `domain`?** Usually `None` (host-only); needs confirmation for multi-subdomain deploys.
- [ ] **Is there a transition plan for existing bearer-only tenants?** Default: nothing changes for them; OIDC is opt-in per tenant via the `tenant_oidc_rules` table starting empty.

Once those are answered, the implementation is a small PR per surface:

1. Migration: `tenant_oidc_rules`, `oidc_sessions`, add `user_id` to `api_tokens`.
2. `app/auth/oidc/` — adapter Protocol + one concrete provider.
3. `/auth/login` + `/auth/callback` + `/auth/logout` routes.
4. `get_principal()` update to accept cookie sessions alongside bearer.
5. Tests against a mocked OIDC issuer (we pin a test `issuer` URL for the integration tests).

None of that code exists yet. This ADR locks the shape so the implementation PR isn't a surprise.
