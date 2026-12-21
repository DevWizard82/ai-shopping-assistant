# Security

Status: **Implemented** for authentication, per-user ownership and role-based
catalogue authorization; **Planned** for refresh tokens and revocation.

- [Authentication](#authentication)
- [Authorization](#authorization)
- [Protected vs public endpoints](#protected-vs-public-endpoints)
- [Secrets and configuration](#secrets-and-configuration)
- [Known limitations](#known-limitations)

Related: [API reference](../api/README.md), [Architecture](../architecture/README.md),
[environment variables in the root README](../../README.md#environment-variables).

---

## Authentication

Implemented in
[`backend/app/core/security.py`](../../backend/app/core/security.py) and
[`backend/app/api/dependencies.py`](../../backend/app/api/dependencies.py).

### Passwords

- Hashing: **Argon2id** through `argon2-cffi` (`PasswordHasher(type=Type.ID)`).
- `hash_password()` produces the stored hash (`users.hashed_password`).
- `verify_password()` returns `False` for a missing hash or any verification
  error; it never leaks which part failed.
- The hash column is nullable, so accounts without a password are representable.

### Access tokens

- **JWT**, `HS256` by default (configurable to HS384/HS512).
- Claims: `sub` (user UUID as a string), `type` (`"access"`), `iat`, `exp`.
- Lifetime: `ACCESS_TOKEN_EXPIRE_MINUTES`, default 30 minutes.
- Signing key: `JWT_SECRET_KEY`, required and at least 32 characters.
- `decode_access_token()` verifies the signature and requires `sub`, `exp` and
  `type`; it rejects any token whose `type` is not `"access"` and any non-UUID
  subject.
- There is **no refresh token, no logout and no revocation list**. A token is
  valid until it expires.

### Request authentication

`get_current_user` uses `HTTPBearer(auto_error=False)`:

1. Missing or empty credentials → `UnauthorizedError` → **401**.
2. Decode the token → invalid/expired → **401**.
3. Load the user by id; missing or inactive → **401**.

The resulting `User` is exposed to routes as `CurrentUser`.

---

## Authorization

- Users have a `role` of `user`, `curator` or `admin`. `CuratorUser` returns
  **403** for ordinary users on protected operations.
- Catalogue mutations (products, retailers, listings, price history),
  normalization and retailer ingestion require curator/admin. Product matching
  and retailer search require only an active authenticated user.
- Ownership is enforced in the service layer by comparing `resource.user_id`
  with the authenticated user's id. On mismatch the service raises
  `NotFoundError`, so the API returns **404** instead of **403** and does not
  reveal that the resource exists.
- Implemented for: users (self only), shopping sessions, wishlist items,
  shipping profiles, search results (through their session) and agent runs
  (through their session).

---

## Protected vs public endpoints

| Area | Read | Write |
| --- | --- | --- |
| Health, auth | `/health` is public | `/auth/register`, `/auth/login` are public |
| Products, retailers, listings, price history | Public | **Curator/admin** Bearer token |
| Users | Self only (Bearer) | Self only (Bearer) |
| Shopping sessions, wishlist, shipping profiles, search results, agent runs | Owner only (Bearer) | Owner only (Bearer) |
| Normalization | - | Curator/admin |
| Matching | Any active authenticated user | - |
| Retailer search | Any active authenticated user | - |
| Retailer ingestion | - | Curator/admin |

Catalogue and price-history **reads** are public; their **mutations** require a
curator or admin. User-owned resources require a Bearer token and enforce
ownership (foreign ids return 404). The retailer search/ingest endpoints also
require the retailer to have a registered adapter.

This was corrected by P0.1; earlier documentation that described catalogue
writes as public is obsolete.

---

## Secrets and configuration

- `.env` is git-ignored; `.env.example` contains placeholders only.
- `JWT_SECRET_KEY` has no default and must be at least 32 characters. Generate
  one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
- `DATABASE_URL` and the PostgreSQL passwords come from the environment.
- Redis has no authentication configured in Compose and is bound to
  `127.0.0.1` on the host; it must never be exposed publicly.
- Logs avoid connection URLs and credentials (the cache logs only the operation
  and exception type).

No secret is documented or committed in this repository.

---

## Known limitations

- Roles are coarse (`user`, `curator`, `admin`); there is no per-resource
  permission model or audit trail for privileged actions.
- No refresh tokens, logout, revocation or token rotation.
- No rate limiting, account lockout or brute-force protection on login.
- CORS is configured only for the development environment and an explicit
  origin allowlist.
- Compose serves plain HTTP on the host; TLS termination is not part of the repo.
- Web tokens are memory-only, which limits persistence but does not remove XSS
  exposure.
- No production retailer adapter is registered, so retailer search/ingestion is
  unavailable in the current deployment.
