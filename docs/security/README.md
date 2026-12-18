# Security

Status: **Implemented** for authentication and per-user ownership;
**Planned** for roles, refresh tokens and revocation.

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

- There is **no role or admin model**. Every account has the same permissions.
- Ownership is enforced in the service layer by comparing `resource.user_id`
  with the authenticated user's id. On mismatch the service raises
  `NotFoundError`, so the API returns **404** instead of **403** and does not
  reveal that the resource exists.
- Implemented for: users (self only), shopping sessions, wishlist items,
  shipping profiles, search results (through their session) and agent runs
  (through their session).
- `ForbiddenError` → 403 exists in the error mapping but no route raises it yet.

---

## Protected vs public endpoints

| Protected (Bearer token) | Public |
| --- | --- |
| `/users/*` | `/health` |
| `/shopping-sessions/*` | `/auth/register`, `/auth/login` |
| `/wishlist/*` | `/products/*` |
| `/shipping-profiles/*` | `/retailers/*` |
| `/search-results/*` | `/listings/*` |
| `/agent-runs/*` | `/price-history/*` |

The catalogue and price-history endpoints are public, including their **write**
operations. This is a deliberate current-stage choice, not a safe production
configuration. Do not expose the API publicly until roles and write protection
exist.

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

- No roles, admin accounts or fine-grained permissions.
- No refresh tokens, logout, revocation or token rotation.
- No rate limiting, account lockout or brute-force protection on login.
- Catalogue write endpoints are unauthenticated.
- No CORS middleware is configured; a browser frontend would be blocked until it
  is added.
- Compose serves plain HTTP on the host; TLS termination is not part of the repo.
- The frontend has no authentication flow or token storage yet.
