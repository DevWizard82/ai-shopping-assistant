# Security

Status: **Implemented** for authentication (including Google Sign-In), password-reset OTP recovery, per-user
ownership and role-based catalogue authorization; **Planned** for refresh
tokens and revocation.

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

### Password recovery

Both recovery flows enforce the same new-password policy (8–128 characters,
stored with Argon2id through `hash_password()`).

**OTP flow (primary, used by the frontend):**
`POST /auth/password-reset/request` → `POST /auth/password-reset/verify` →
`POST /auth/password-reset/complete`.

- The six-digit code is generated with `secrets.randbelow()` (CSPRNG), never
  returned by the API and never written to logs. The database stores only an
  HMAC-SHA256 hash keyed with `JWT_SECRET_KEY` and bound to the user id
  (`password_reset_otps.otp_hash`). The requester IP is also stored only as a
  keyed hash.
- Defaults: 10-minute expiry (`PASSWORD_RESET_OTP_EXPIRE_MINUTES`), 5
  verification attempts (`PASSWORD_RESET_OTP_MAX_ATTEMPTS`), 60-second resend
  cooldown, and sliding 60-minute request limits of 5 per account and 20 per IP.
  Expired rows older than `PASSWORD_RESET_OTP_RETENTION_HOURS` (default 24) are
  removed opportunistically on new OTP requests.
- The request endpoint always returns the same generic `200` response for
  unknown/inactive emails, cooldown, rate limits and email-delivery failures.
  Email delivery uses `EmailService` (SMTP when `SMTP_HOST` is set). If delivery
  raises, the transaction rolls back so no usable OTP remains. In log delivery
  mode the OTP is not printed.
- Issuing a new OTP invalidates earlier active OTPs for the user. Verification
  locks the latest active OTP row and atomically increments its attempt count;
  invalid, expired or used codes return a generic `400`, and exhausted attempts
  return `429` with `Retry-After`. A successful verification returns a signed,
  short-lived `password_reset_verified` JWT tied to the user and OTP id and
  expiring with the OTP.
- Completion locks the user, atomically consumes the OTP (`used_at IS NULL` and
  `expires_at > now()`), updates the Argon2id password hash and invalidates any
  other active OTPs in the same transaction. Replayed or concurrent completion
  attempts leave exactly one winner.

**Legacy link flow:** `POST /auth/forgot-password` and
`POST /auth/reset-password` are retained for backward compatibility and use a
stateless signed `password_reset` JWT link. The new frontend does not use them.

### Google Sign-In

Implemented in
[`backend/app/services/google_auth.py`](../../backend/app/services/google_auth.py),
[`backend/app/services/auth.py`](../../backend/app/services/auth.py),
[`backend/app/repositories/external_identity.py`](../../backend/app/repositories/external_identity.py)
and `POST /auth/google`.

- **Independent verification:** the backend verifies Google ID tokens with
  `google.oauth2.id_token.verify_oauth2_token` (run in a worker thread) against
  Google's public certificates at
  `https://www.googleapis.com/oauth2/v1/certs`. The certificate fetcher is
  thread-safe and cached (default TTL `21600` s, configurable
  `GOOGLE_JWKS_CACHE_TTL_SECONDS`, 0–86400); it refreshes on cache expiry and
  unknown `kid`, with unknown-key refreshes throttled for 30 seconds.
- **Claims checked:** `alg` must be `RS256`; signature; issuer is
  `accounts.google.com` or `https://accounts.google.com`; `aud` contains one of
  the configured `GOOGLE_CLIENT_IDS`; `exp` is in the future; `iat` is numeric
  and not more than 60 seconds in the future; `sub` is non-empty and at most 255
  characters; `nonce` matches the request nonce using constant-time comparison
  when required (`GOOGLE_REQUIRE_NONCE=true` by default) or supplied; `email` is
  present and `email_verified` is exactly `true`. Missing/unverified email is
  `403`, invalid token/claims/nonce is `401`.
- **Rejected inputs:** Google access tokens (e.g. `ya29...`) and opaque strings
  are never accepted as ID tokens; the endpoint never trusts a client-provided
  email, name or JWT payload; no token is decoded without signature verification.
  Verification failures log only the exception class name and never the raw
  token.
- **Nonce & replay protection:** the frontend generates 16 random bytes with
  `expo-crypto`, hex-encodes them, sends the nonce in the Google authorization
  request and to `/auth/google`, and rotates the nonce after each sign-in
  attempt settles. The server verifies the signed ID token first, checks the
  nonce in constant time, and atomically consumes a keyed HMAC-SHA256 digest of
  `(provider, nonce)` inside a `consumed_oidc_nonces` savepoint before issuing
  any JWT. Replayed or concurrent duplicate nonces are rejected with `401`;
  expired records are pruned on subsequent consumptions.
- **Rate limiting:** `POST /auth/google` enforces a per-IP fixed-window rate
  limit (`GOOGLE_AUTH_RATE_LIMIT_REQUESTS` /
  `GOOGLE_AUTH_RATE_LIMIT_WINDOW_SECONDS`, default 15 per 60 s) using the direct
  socket peer IP (`request.client.host`, never trusting forwarded headers)
  before token verification, returning `429` with `Retry-After`. Uses Redis
  atomically when configured, with a bounded in-memory fallback when Redis is
  unavailable.
- **Account resolution and linking:** the immutable key is
  `(provider='google', subject=sub)`. An existing identity resolves its linked
  local user (inactive → `403`); refreshed Google email/verification metadata is
  updated. A first login creates a local `User` (active, role `user`, no
  password hash) and the `ExternalIdentity` row in one transaction. If a local
  password account already has that email, the API returns `409` and **never
  auto-links**; there is no in-session link endpoint yet. Concurrent first
  logins are serialized by the unique constraints (`users.email`,
  `external_identities(provider, subject)`); the losing transaction rolls back
  and resolves the winner (or returns `409` for a different subject/email).
- **Configuration/unavailability:** with `GOOGLE_CLIENT_IDS` empty or Google
  certificates unreachable/invalid, `/auth/google` returns `503`; it never
  accepts an unverified token as fallback. Client IDs are public values; no
  Google client secret is used or stored in the frontend.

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
| Health, auth | `/health` is public | `/auth/register`, `/auth/login`, `/auth/google`, legacy `/auth/forgot-password`, `/auth/reset-password` and `/auth/password-reset/*` are public |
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
  and exception type). SMTP credentials (`SMTP_USER`, `SMTP_PASSWORD`) are
  environment-only; password-reset OTPs and requester IPs are not logged, and
  OTP delivery failures log only the exception type.
- Google OAuth client IDs (`GOOGLE_CLIENT_IDS` and the frontend
  `EXPO_PUBLIC_GOOGLE_*_CLIENT_ID` values) are public identifiers, not secrets.
  No Google client secret is required or accepted by this implementation. The
  frontend must never hold a client secret; Google ID tokens are verified
  server-side and raw tokens are never logged.

No secret is documented or committed in this repository.

---

## Known limitations

- Roles are coarse (`user`, `curator`, `admin`); there is no per-resource
  permission model or audit trail for privileged actions.
- No refresh tokens, logout, revocation or token rotation. Because access
  tokens are stateless, completing a password reset changes the password but
  cannot invalidate access tokens already issued; they remain valid until their
  `ACCESS_TOKEN_EXPIRE_MINUTES` expiry.
- The legacy link-based reset flow uses a stateless JWT and is not single-use;
  only the OTP flow atomically consumes its challenge. Legacy endpoints are kept
  for compatibility.
- Password-reset email delivery is synchronous and has no retry/outbox;
  delivery failures intentionally look identical to success to prevent account
  enumeration. Per-IP limits use the direct socket peer IP; forwarded headers
  are not trusted.
- No rate limiting, account lockout or brute-force protection on password login
  (`/auth/login`); `POST /auth/google` is rate-limited per IP, though without
  Redis the fallback limiter is per-process.
- Google Sign-In has no account-linking endpoint or in-session link flow;
  matching password email returns `409` instead, and recent account revocation
  still relies on token expiry like password login.
- Native Google Sign-In requires manual Google Cloud client setup plus
  `ios.bundleIdentifier`/`android.package` and redirect-scheme configuration in
  `frontend/app.json`; no native identifiers or live credentials are committed.
- CORS is configured only for the development environment and an explicit
  origin allowlist.
- Compose serves plain HTTP on the host; TLS termination is not part of the repo.
- Web tokens are memory-only, which limits persistence but does not remove XSS
  exposure.
- No production retailer adapter is registered, so retailer search/ingestion is
  unavailable in the current deployment.
