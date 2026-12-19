# ADR-0013: Single-owner auth now, tenancy and OIDC seams for later

- **Status:** Proposed · 2026-12-19
- **Context:** BR wants one local admin now and future RBAC/multi-tenant isolation, mobile auth and developer API keys, without building them in Increment 1.
- **Decision:** API binds to 127.0.0.1; an owner bearer token (random 256-bit, stored in Keychain) authenticates Studio and the mock client. All requests resolve to a `Principal(owner_id, roles, scopes)` through an `Authenticator` interface. Every table has `owner_id`; repositories always filter by it, and an integration test asserts that a second synthetic owner cannot read the first owner's objects through any endpoint. OAuth tokens for platforms are stored in Keychain, referenced by key from `destination_account.token_ref`, scoped least-privilege.
- **Consequences:** + Cross-tenant tests exist from day one at near-zero cost. − No user management UI until Stage 2 (intended).
