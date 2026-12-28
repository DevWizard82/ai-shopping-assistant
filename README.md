<div align="center">

<h1>AI Shopping Assistant</h1>

<p>
  <strong>Intelligent product discovery and price comparison for the Moroccan market.</strong><br>
  A FastAPI backend with PostgreSQL and an Expo frontend, packaged for Docker Compose.
</p>

<p>
  <img alt="Backend" src="https://img.shields.io/badge/Backend-REST_API-0F172A?style=flat-square">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/Framework-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white">
  <img alt="PostgreSQL 17" src="https://img.shields.io/badge/PostgreSQL-17-4169E1?style=flat-square&logo=postgresql&logoColor=white">
  <img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white">
  <img alt="Project status: early development" src="https://img.shields.io/badge/Status-Early_Development-F59E0B?style=flat-square">
</p>

<p>
  The backend provides a REST API for a product catalogue, price history, shopping
  sessions, wishlists, shipping profiles, search results, and bounded A5 agent
  execution (`agent_runs` and `agent_run_steps`). JWT authentication and
  role-based authorization are implemented, and the Expo frontend includes an
  implemented MVP with Ask AI integration.
</p>

</div>

---

## 🧭 Navigation

[Overview](#overview) · [Features](#features) · [Architecture](#architecture) · [Installation](#installation) · [Local Development](#local-development) · [API Reference](#api-reference) · [Database](#database) · [Environment Variables](#environment-variables) · [Docker Commands](#docker-commands) · [Troubleshooting](#troubleshooting)

<p align="center">
  <a href="#installation">
    <strong>🚀 Get Started — Backend Installation</strong>
  </a>
</p>

---

<a name="overview"></a>

## 📌 Overview

**AI Shopping Assistant** is a backend-first project for an intelligent shopping
assistant aimed at the Moroccan market. It exposes a REST API for products,
retailers, listings, price history, shopping sessions, wishlists, shipping
profiles, search results and agent-run records, persisted in PostgreSQL. An
optional Redis cache sits in front of the read-heavy catalogue endpoints.

The product goal is AI-assisted product discovery and price comparison. The
backend delivers the commerce data model, API, and a bounded A5 agent execution
layer (`POST /agent-runs/{run_id}/execute`) using LangGraph and an OpenAI
provider client behind `AGENT_ENABLED=false` by default. Execution is
synchronous per request, owner-scoped, read-only across 14 tools, and bounded by
step, timeout, rate, and per-user concurrency limits. Metrics are process-local
and conversation continuity uses up to the last 3 completed runs in the session.

The repository also contains an Expo (React Native) frontend under
[`frontend/`](frontend/). It is a working MVP with five primary destinations
(Home, Explore, Ask AI, My List, Profile), JWT authentication, email-OTP password recovery, Google Sign-In, onboarding and
auth screens, and a typed API client for the existing catalogue and user APIs. It consumes the normalized
catalogue read endpoints, product matching, the retailer search/ingestion
workflow and the landed-cost estimate API. No production retailer adapter is
registered yet, and the customs/FX registries are empty, so retailer searches
and landed-cost totals remain incomplete by design. See the
[frontend documentation](docs/frontend/README.md).

### 📚 Documentation

Detailed technical documentation lives in [`docs/`](docs/README.md):

| Document | Contents |
| --- | --- |
| [Architecture](docs/architecture/README.md) | System overview, backend layering, request lifecycle, infrastructure |
| [Database](docs/database/README.md) | Complete ERD and per-table reference |
| [API](docs/api/README.md) | Every endpoint, schemas and error responses |
| [Security](docs/security/README.md) | Authentication, authorization and limitations |
| [Frontend](docs/frontend/README.md) | Expo app structure, navigation, screens and integration status |
| [Landed cost](docs/landed-cost/README.md) | Deterministic landed-cost calculator and its policy boundary |
| [Pricing intelligence](docs/pricing/README.md) | Price observations, statistics, comparable offers, deal evaluation and landed-cost insight |

<a name="features"></a>

## ✨ Features

### 📊 Implementation status

| Area | Status | Notes |
| --- | --- | --- |
| Backend REST API | **Implemented** | Products, retailers, listings, users, shopping sessions, wishlist, shipping profiles, price history, search results and agent-run records |
| Authentication and ownership | **Implemented** | Argon2id password hashing, JWT access tokens, email-OTP password recovery with rate limits and single-use atomic challenges, Google Sign-In ID-token verification for web/iOS/Android client IDs, per-user checks on user-owned resources |
| Async persistence | **Implemented** | SQLAlchemy 2, `asyncpg`, PostgreSQL 17 |
| Redis caching | **Implemented (optional)** | Read-through cache for product, listing and retailer reads, with a `NullCache` fallback |
| Alembic migrations | **Implemented** | Fourteen revisions through `n5e6f7a8b9c0`: catalogue, wishlist timestamps, user roles, normalization, identifiers, retailer ingestion, leases, adapter slug, landed-cost estimates, price-observation integrity, agent run steps, password-reset OTP challenges and external identities |
| Domain primitives | **Implemented** | `Money`, normalization and matching contracts, pricing statistics/comparison/deal evaluation and the deterministic landed-cost calculator, used by the corresponding services |
| Docker Compose stack | **Implemented** | Backend, PostgreSQL, Redis and an optional pgAdmin service |
| Automated tests | **Implemented** | Fast SQLite unit/API tests, PostgreSQL integration tests and live Redis cache tests |
| AI agent execution (A5) | **Implemented (bounded MVP)** | Authenticated owner-scoped run execution, LangGraph tool loop, persisted `agent_runs`/`agent_run_steps`, deterministic pricing/landed-cost tools, rate/concurrency limits, Ask AI frontend integration |
| Expo frontend | **Implemented (MVP)** | Home, Explore, Ask AI, My List and Profile destinations plus onboarding/auth screens; typed API client; Google Sign-In and email-OTP recovery |
| Frontend ↔ backend integration | **Partial** | Catalogue (normalized attributes, offers, matching, retailer integration, landed-cost estimates/history/insight), auth, sessions, wishlist and account use real APIs; retailer adapters, customs rules and FX rates are not populated |
| Shopping Intelligence | **Partial** | Product normalization, matching, retailer ingestion, normalized catalogue reads, deterministic landed-cost estimation and pricing-intelligence domains implemented; Moroccan customs rules and live FX/shipping data remain empty, and shopping-session intelligence, reliability and ranking are planned |
| Pricing Intelligence | **Partial** | Price-observation integrity, exact statistics, comparable offers, deal-evaluation domain and target-only landed-cost insight API/frontend implemented; no dedicated statistics/deal API or UI |
| Roles and admin authorization | **Implemented** | `user`, `curator` and `admin` roles; catalogue mutations and retailer ingestion require curator/admin, while product matching and retailer search allow any active user |
| Token revocation, refresh tokens and logout | **Planned** | Access tokens expire after 30 minutes and cannot be revoked early |

See [`docs/`](docs/README.md) for the detailed reference behind each row.

> [!IMPORTANT]
> User-owned endpoints require `Authorization: Bearer <token>`. Catalogue
> **reads** are public, but catalogue **writes** and retailer ingestion require a
> curator or admin bearer token. Do not expose write access publicly.

<a name="architecture"></a>

## 🏗️ Architecture

Full documentation: [docs/architecture/README.md](docs/architecture/README.md).

The backend follows a layered structure:

```text
HTTP request
    │
    ▼
API route          app/api/routes/     validate input, define the HTTP contract
    │
    ▼
Service            app/services/      business logic
    │
    ▼
Repository         app/repositories/  database access
    │
    ▼
SQLAlchemy model   app/models/        ORM entities
    │
    ▼
PostgreSQL
```

- **Routes** (`app/api/routes/`) register one router per resource in
  [`app/main.py`](backend/app/main.py).
- **Services** (`app/services/`) hold the business rules.
- **Cache** (`app/cache/`) provides the optional Redis cache: the `CacheService`
  protocol, `RedisCache`, `NullCache`, key builders and TTL constants.
- **Repositories** (`app/repositories/`) contain the queries.
- **Models** (`app/models/`) are SQLAlchemy ORM entities.
- **Schemas** (`app/schemas/`) are Pydantic request/response models.
- **Core** (`app/core/`) holds settings and domain exceptions.
- **DB** (`app/db/`) holds the async engine, session factory and declarative base.
- **Domain** (`app/domain/`) holds pure, framework-free logic: `Money`,
  normalization, matching, ingestion extraction, pricing statistics/comparison
  and the deterministic landed-cost calculator. It has no database, HTTP or
  cache dependency. See [docs/domain](docs/domain/README.md) and
  [docs/pricing](docs/pricing/README.md).
- **Intelligence support** (`app/fx/`, `app/customs/`, `app/shipping/`) holds
  directed FX resolution and snapshots, the versioned customs-rule registry and
  explicit logistics cost facts.

The Catalogue experience spans normalized product reads, pairwise matching,
retailer search/ingestion, persisted landed-cost estimates and owner-scoped
landed-cost insights. The landed-cost API is authenticated and owner-scoped;
calculations stay deterministic in Python, while PostgreSQL stores immutable
input and calculation snapshots.
Production Moroccan customs rules and FX rates are still empty, so estimates
are honestly returned as partial or unavailable.

### Repository structure

```text
ai-shopping-assistant/
├── compose.yaml                 # Docker Compose stack
├── .env.example                 # Environment variable template
├── README.md
├── backend/
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── .python-version          # Pinned to Python 3.12
│   ├── app/
│   │   ├── main.py             # FastAPI app and router registration
│   │   ├── api/
│   │   │   ├── dependencies.py
│   │   │   ├── exception_handlers.py
│   │   │   └── routes/         # One module per resource
│   │   ├── agents/             # Bounded LangGraph execution, LLM client, policies, redaction, 14 read-only tools
│   │   ├── cache/              # CacheService, RedisCache, NullCache, keys
│   │   ├── core/               # Settings and domain exceptions
│   │   ├── db/                 # Engine, session factory, declarative base
│   │   ├── domain/             # Pure logic (Money, normalization, matching, pricing, landed cost)
│   │   ├── fx/                 # Directed FX providers, snapshots and freshness
│   │   ├── customs/            # Versioned customs/tax rule registry
│   │   ├── shipping/           # Explicit shipping, insurance and delivery inputs
│   │   ├── integrations/       # Retailer adapter protocol and registry
│   │   ├── models/             # SQLAlchemy models
│   │   ├── repositories/       # Data access
│   │   ├── schemas/            # Pydantic schemas
│   │   └── services/           # Business logic
│   ├── migrations/
│   │   ├── env.py
│   │   └── versions/           # Alembic revisions
│   └── tests/                  # pytest suite; integration/ targets PostgreSQL + Redis
├── docs/                       # Architecture, database, API and security docs
└── frontend/                   # Expo app (five destinations, onboarding/auth, typed API client)
```

### Technology stack

| Layer | Technology |
| --- | --- |
| Runtime | Python 3.12, FastAPI, Uvicorn |
| Data | PostgreSQL 17, SQLAlchemy 2 (async), `asyncpg`, Alembic |
| Cache | Redis 7 (optional), redis-py asyncio (`redis.asyncio`) |
| Configuration | Pydantic Settings |
| AI agent | OpenAI SDK, LangGraph (bounded read-only tool execution) |
| Packaging | [uv](https://docs.astral.sh/uv/) (`uv.lock`) |
| Containers | Docker, Docker Compose |
| Quality | Ruff; pytest + pytest-asyncio (dev) |

Exact dependency constraints are in [`backend/pyproject.toml`](backend/pyproject.toml).

### Redis caching

Redis is an optional cache in front of PostgreSQL; it is never the source of
truth. Product, listing and retailer reads go through a service-layer
read-through cache:

- The `CacheService` protocol
  ([`backend/app/cache/service.py`](backend/app/cache/service.py)) defines
  `get`, `set(ttl=...)`, `delete` and `delete_prefix`.
- `RedisCache` serializes values as JSON and namespaces every key under
  `CACHE_KEY_PREFIX` (default `aisa`) plus a schema version (`v1`).
- `NullCache` implements the same interface as a no-op and is used when Redis is
  disabled, unconfigured or unreachable.
- Services convert ORM rows to Pydantic read schemas, store
  `model_dump(mode="json")` and rebuild them with `model_validate` on a hit. ORM
  instances are never cached.
- Keys include every parameter that changes the result: paging, `active_only`,
  the normalized and hashed search query, the limit, and product or listing ids.
- Entries expire through TTLs; the per-resource values live in
  [`backend/app/cache/keys.py`](backend/app/cache/keys.py).

| Resource | Operation | TTL |
| --- | --- | --- |
| Product | List | 60 seconds |
| Product | Individual item | 300 seconds |
| Listing | List | 60 seconds |
| Listing | Search | 60 seconds |
| Listing | By product | 60 seconds |
| Listing | Individual item | 120 seconds |
| Retailer | List | 300 seconds |

Writes invalidate the cache only after the database transaction commits:

- **Product** create/update/delete: product lists; update and delete also the
  product item.
- **Listing** create/update/delete: listing lists and searches, plus the
  affected product-listing entries; update and delete also the listing item.
  An update invalidates both the previous and the new product id.
- **Retailer** create/update/delete: retailer lists.

Prefix invalidation uses `SCAN` with batched `UNLINK`, never `KEYS`. Invalidation
happens only after a successful commit, and Redis errors are swallowed: a cache
failure never turns a committed write into an API error.

The Compose `redis` service runs `redis:7.4-alpine` with a `redis-cli ping`
health check, a 256 MB Redis `maxmemory` cap and the `allkeys-lru` eviction
policy. It has no volume, so cached data is disposable.

**Consistency model.** PostgreSQL is authoritative and Redis is disposable and
non-persistent. The cache is eventually consistent, not strongly consistent:

- A process crash between commit and invalidation can leave stale entries until
  their TTL expires.
- A concurrent reader that missed before a write can repopulate stale data after
  the invalidation, also until TTL expiry.
- There is no transactional outbox, generation counter, distributed lock or
  single-flight protection. This TTL-bounded trade-off is accepted at the
  current project scale.

<a name="installation"></a>

## 🚀 Installation

This is the fastest way to run the project: Docker Compose starts the backend,
PostgreSQL and Redis together. Unless a step says otherwise, **all commands in this
section run from the repository root** (the directory containing `compose.yaml`).

### Prerequisites

- [Git](https://git-scm.com/)
- [Docker](https://docs.docker.com/get-docker/) with Docker Compose v2
  (`docker compose`)

### 1. Clone the repository

```bash
git clone https://github.com/DevWizard82/ai-shopping-assistant.git
cd ai-shopping-assistant
```

### 2. Create the environment file

```bash
cp .env.example .env
```

`.env` is git-ignored. Never commit real credentials.

### 3. Configure the required variables

Edit `.env`. A working Docker configuration looks like this:

```dotenv
# Application
APP_NAME="AI Shopping Assistant"
APP_VERSION="0.1.0"
ENVIRONMENT=development
API_V1_PREFIX=/api/v1

# PostgreSQL
POSTGRES_USER=shopping_user
POSTGRES_PASSWORD=change_me_to_a_strong_password
POSTGRES_PASSWORD_URLENCODED=change_me_to_a_strong_password
POSTGRES_DB=shopping_assistant

# pgAdmin
PGADMIN_EMAIL=admin@example.com
PGADMIN_PASSWORD=change_me_to_a_strong_password

# Optional Redis cache (Compose injects redis://redis:6379/0 into the backend)
REDIS_URL=
CACHE_ENABLED=true
CACHE_KEY_PREFIX=aisa
CACHE_DEFAULT_TTL_SECONDS=300

# Agent execution (disabled until AGENT_ENABLED=true and OpenAI credentials are set)
OPENAI_API_KEY=
OPENAI_MODEL=
OPENAI_TIMEOUT_SECONDS=30
AGENT_ENABLED=false
AGENT_MAX_STEPS=8
AGENT_TOTAL_TIMEOUT_SECONDS=60
AGENT_MAX_CONCURRENT_RUNS_PER_USER=1
AGENT_RATE_LIMIT_REQUESTS=10
AGENT_RATE_LIMIT_WINDOW_SECONDS=60
AGENT_MAX_INPUT_CHARS=4000

# Google Sign-In (leave GOOGLE_CLIENT_IDS empty to disable it; see setup guide below)
GOOGLE_CLIENT_IDS=
GOOGLE_REQUIRE_NONCE=true
GOOGLE_JWKS_CACHE_TTL_SECONDS=21600
```

Notes:

- **`POSTGRES_PASSWORD_URLENCODED` is required by [`compose.yaml`](compose.yaml)**
  and is included in [`.env.example`](.env.example).
- It must be the **URL-encoded** form of `POSTGRES_PASSWORD`, because Compose embeds
  it in a `postgresql+asyncpg://` URL. Characters such as `@`, `:`, `/`, `#` and `%`
  must be encoded (for example, `@` becomes `%40`). A plain alphanumeric password is
  identical in both variables.
- `DATABASE_URL` can stay empty for this workflow: Compose builds it for the backend
  container from the PostgreSQL variables.
- `REDIS_URL` can also stay empty here: Compose passes
  `redis://redis:6379/0` to the backend container. Set it only when running the
  backend outside Docker (`redis://localhost:6379/0`).

### 4. Start the stack

```bash
docker compose up -d --build
```

Always pass `--build` when the backend code or dependencies changed. Without it,
Compose reuses the existing image and the container can keep running stale code.
To rebuild only the backend: `docker compose up -d --build backend`.

This starts:

| Service | Host address |
| --- | --- |
| `backend` | <http://localhost:8000> |
| `postgres` | `localhost:5433` |
| `redis` | `127.0.0.1:6379` |
| `pgadmin` (optional profile) | <http://localhost:5050> |

The backend waits for PostgreSQL to become healthy before starting. It does
**not** wait for Redis: if Redis is down, the backend starts with the no-op cache.

### 5. Understand startup migrations

In the Compose workflow, migrations run automatically. The `backend` service
overrides the image command with:

```yaml
command: >
  sh -c "alembic upgrade head &&
         uvicorn app.main:app --host 0.0.0.0 --port 8000"
```

Every container start applies pending migrations with `alembic upgrade head`, then
starts Uvicorn. The image's own `CMD` is only Uvicorn, so this automation comes from
Compose, not from the Dockerfile.

### 6. Verify the API

```bash
curl http://localhost:8000/api/v1/health
# {"status":"healthy","service":"AI Shopping Assistant API"}
```

There is no route at `/` itself. Useful URLs:

- Swagger UI: <http://localhost:8000/docs>
- ReDoc: <http://localhost:8000/redoc>
- OpenAPI schema: <http://localhost:8000/openapi.json>

### 7. Optional: start pgAdmin

pgAdmin runs under the `tools` Compose profile:

```bash
docker compose --profile tools up -d pgadmin
```

Open <http://localhost:5050> and log in with `PGADMIN_EMAIL` / `PGADMIN_PASSWORD`.
To connect to the database from pgAdmin, use host `postgres` and port `5432` (it
shares the Docker network with PostgreSQL).

<a name="local-development"></a>

## 💻 Local Development

For running the API without Docker. These commands run from the **`backend/`**
directory.

```bash
cd backend
```

### Prerequisites

- Python 3.12 (pinned in `backend/.python-version`)
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- A reachable PostgreSQL 17 instance
- Redis (optional; only needed to exercise caching locally)

### 1. Install dependencies

```bash
uv sync
```

This creates `.venv/` and installs runtime and dev dependencies from `pyproject.toml`
/ `uv.lock`.

### 2. Create the backend environment file

Pydantic Settings reads `.env` from the **current working directory**. When you run
Uvicorn from `backend/`, it reads `backend/.env`:

```bash
cp ../.env.example .env
```

Then set `DATABASE_URL`. If PostgreSQL is running from the root `compose.yaml`, it is
reachable on host port `5433`:

```dotenv
DATABASE_URL=postgresql+asyncpg://shopping_user:change_me_to_a_strong_password@localhost:5433/shopping_assistant
```

URL-encode special characters in the password inside this URL (for example, `@`
becomes `%40`).

To exercise caching against the Redis started by Compose, also set:

```dotenv
REDIS_URL=redis://localhost:6379/0
```

Without `REDIS_URL` the API runs normally with the no-op cache.

### 3. Apply migrations

```bash
uv run alembic upgrade head
```

### 4. Run the API

```bash
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The API is then available at <http://localhost:8000>, with docs at `/docs`.

### 5. Lint

```bash
uv run ruff check .
```

### 6. Tests

The backend has three test layers, all driven by pytest and pytest-asyncio:

| Layer | Markers | Database | What it verifies |
| --- | --- | --- | --- |
| Fast unit/API | none | in-memory SQLite, recreated per test | routing, validation, registration/login, JWT edge cases, password hashing, cross-user authorization, cache keys/service/lifecycle/dependency behavior |
| PostgreSQL integration | `integration`, `postgres` | dedicated PostgreSQL test database | real migrations, constraints, foreign-key actions, persistence, query/session lifecycle |
| Live Redis + PostgreSQL | `integration` | dedicated PostgreSQL test database + real Redis | cache hits/misses, TTLs, namespace isolation, post-commit invalidation, Redis-failure fallback |

The fast suite overrides the FastAPI database dependency with an isolated
in-memory SQLite database. It never touches your development or production data.
SQLite does not enforce foreign keys by default, so constraint and relationship
behaviour is covered by the PostgreSQL layer instead.

#### PostgreSQL and Redis test services

Integration tests need a **dedicated** PostgreSQL database. They never use the
development database: the test configuration refuses any URL whose database name
does not end in `_test`, and skips (or fails, if `-m integration` was requested)
when `TEST_DATABASE_URL` is not set. It never falls back to SQLite.

Create the database once on the existing PostgreSQL server (this does not touch
the development database or its Docker volume; skip it if it already exists):

```bash
docker exec ai-shopping-assistant-postgres-1 \
  createdb -U shopping_user shopping_assistant_test
```

Then export the connection URL (use the password from your local `.env`, with
special characters URL-encoded):

```bash
export TEST_DATABASE_URL="postgresql+asyncpg://shopping_user:<password>@localhost:5433/shopping_assistant_test"
```

Or derive it from your existing `.env` without printing the password (run from the
repository root; if `DATABASE_URL` has query parameters, set the URL explicitly):

```bash
set -a; . ./.env; set +a
export TEST_DATABASE_URL="${DATABASE_URL%/*}/shopping_assistant_test"
```

The live cache tests also need Redis. Start it from the repository root and point
`TEST_REDIS_URL` at it:

```bash
# repository root
docker compose up -d redis
export TEST_REDIS_URL="redis://localhost:6379/0"
```

Without `TEST_REDIS_URL` those tests are skipped. They use a randomized key
namespace and delete only their own keys; they never flush Redis.

Once per session the integration fixtures recreate the `public` schema and run
`alembic upgrade head`, so the tests always run against the current migration
head. Application tables are truncated before every test, which makes the suite
repeatable and independent of earlier runs. The test database is disposable:
never store data in it.

> [!WARNING]
> Do not point `TEST_DATABASE_URL` at `shopping_assistant`. Do not run
> `docker compose down -v`; it deletes the PostgreSQL volume.

#### Commands

All commands run from `backend/`:

```bash
# Fast unit/API tests only (no PostgreSQL required)
uv run pytest -m "not integration"

# Authentication, token, password-reset and Google Sign-In tests
uv run pytest tests/test_auth_api.py tests/test_auth_tokens_api.py \
  tests/test_jwt.py tests/test_security.py tests/test_password_reset.py \
  tests/test_password_reset_otp.py tests/test_google_auth.py

# PostgreSQL Google Sign-In integration tests
TEST_DATABASE_URL=... uv run pytest tests/integration/test_postgres_google_auth.py

# Authorization and ownership tests
uv run pytest tests/test_authorization.py tests/test_authorization_ownership.py

# PostgreSQL + live Redis integration tests (both URLs must be set)
uv run pytest -m integration

# Live Redis cache integration tests only
uv run pytest tests/integration/test_redis_integration.py

# Complete suite (integration tests run when the URLs are set)
uv run pytest
```

Without `TEST_DATABASE_URL`, a plain `uv run pytest` reports the integration
tests as skipped; `uv run pytest -m integration` fails loudly instead of running
anything against SQLite. Redis integration tests are skipped when
`TEST_REDIS_URL` is not set.

#### Known testing limitations

- The fast layer uses SQLite, so PostgreSQL-specific behaviour (foreign keys,
  `ON DELETE` actions, timezone-aware timestamps, numeric types) is only proven
  by the integration layer.
- The in-memory SQLite client and the `db_session` fixture share one connection
  (`StaticPool`); the PostgreSQL layer uses a real connection pool.
- Migration **upgrade** from an empty schema is tested. Downgrade paths are not.
- Case-insensitive email uniqueness is enforced by application lookups, not by a
  PostgreSQL functional unique index, so two concurrent registrations that
  differ only by letter case could still both succeed.
- A single default shipping profile is enforced by application logic, not by a
  partial unique index; concurrent requests could create two defaults.
- Integration tests share one test database and truncate it between tests, so
  they must run serially (do not use `pytest-xdist` for them).
- Cache integration tests verify TTL-bounded behavior; the concurrent-reader
  repopulation race and the crash-between-commit-and-invalidation window remain
  documented limitations rather than being eliminated.
- There is no CI service configured in this repository; the integration layer
  needs a running PostgreSQL instance (and Redis for the cache tests).

### 7. Frontend (Expo)

Requires Node.js and npm (verified with Node 24.22.0). From `frontend/`:

```bash
npm install
npm start          # Expo dev server
npm run web        # Expo Web (development server normally on :8081)
npm run android    # Android
npm run ios        # iOS
npm run lint       # expo lint
```

Frontend checks:

```bash
node --test src/lib/*.test.ts   # unit tests (Node type stripping)
npx tsc --noEmit               # TypeScript
npx expo export --platform web # web export validation
```

The app defaults to `http://localhost:8000/api/v1`. Override it with
`EXPO_PUBLIC_API_URL` or the API field on the Profile/Account screen. Expo Web on
`:8081` is allowed by the development CORS origin list; a physical device needs
the computer’s LAN address instead of `localhost`.

Google Sign-In client IDs come from `frontend/.env` (template:
`frontend/.env.example`). They are public OAuth client IDs, not secrets, and Expo
inlines `EXPO_PUBLIC_*` values at build time, so restart the dev server with
`npx expo start -c` (and rebuild native builds) after changing them. Without the
platform client ID the email/password screen still works and the Google button
shows a configuration notice instead of opening Google. See
[Google Sign-In setup](#google-sign-in-setup).

<a name="api-reference"></a>

## 📡 API Reference

Full reference: [docs/api/README.md](docs/api/README.md).

All routes are prefixed with `/api/v1` (the `API_V1_PREFIX` setting). Paths in the
tables below are relative to that prefix. Interactive documentation is generated by
the running application: [Swagger UI](http://localhost:8000/docs) ·
[ReDoc](http://localhost:8000/redoc) · [OpenAPI schema](http://localhost:8000/openapi.json).

- All path parameters (such as `{product_id}`) are **UUIDs**.
- List endpoints accept `skip` (default `0`) and `limit` (default `20`, max `100`)
  where noted.
- Request and response bodies are defined in [`backend/app/schemas/`](backend/app/schemas/)
  and shown in Swagger UI.
- User-owned endpoints require `Authorization: Bearer <access_token>` from
  `POST /auth/login`. Catalogue endpoints (products, retailers, listings, price
  history) and the auth endpoints remain public.
- A resource owned by another user is reported as **404**, the same as a missing
  resource, so the API does not reveal that it exists.

| Resource | Endpoints | Notes |
| --- | --- | --- |
| Health | `GET /health` | Returns `{"status":"healthy","service":"AI Shopping Assistant API"}` |
| Authentication | `POST /auth/register`<br>`POST /auth/login`<br>`POST /auth/password-reset/request`<br>`POST /auth/password-reset/verify`<br>`POST /auth/password-reset/complete`<br>`POST /auth/forgot-password` (legacy)<br>`POST /auth/reset-password` (legacy) | Register returns the public user; login returns a Bearer access token. The OTP flow emails a 6-digit code, returns a short-lived reset token after verification, then sets the new password. Legacy link endpoints remain for compatibility. |
| Products | `POST /products/`<br>`GET /products/`<br>`GET /products/{product_id}`<br>`PATCH /products/{product_id}`<br>`DELETE /products/{product_id}` | List supports `skip` / `limit` |
| Retailers | `POST /retailers/`<br>`GET /retailers/`<br>`GET /retailers/{retailer_id}`<br>`PATCH /retailers/{retailer_id}`<br>`DELETE /retailers/{retailer_id}` | List supports `skip` / `limit` |
| Listings | `POST /listings/`<br>`GET /listings/`<br>`GET /listings/search?q=`<br>`GET /listings/product/{product_id}`<br>`GET /listings/{listing_id}`<br>`PATCH /listings/{listing_id}`<br>`DELETE /listings/{listing_id}` | List supports `skip` / `limit`; search requires `q` and accepts `limit` |
| Users | `GET /users/{user_id}`<br>`PATCH /users/{user_id}`<br>`DELETE /users/{user_id}` | Bearer token required; only your own account is accessible |
| Shopping sessions | `POST /shopping-sessions/`<br>`GET /shopping-sessions/`<br>`GET /shopping-sessions/{session_id}`<br>`PATCH /shopping-sessions/{session_id}/status`<br>`DELETE /shopping-sessions/{session_id}` | Bearer token required; sessions belong to the authenticated user; list also supports `skip` / `limit`; status update requires `new_status` |
| Wishlist | `GET /wishlist/`<br>`POST /wishlist/`<br>`DELETE /wishlist/{item_id}` | Bearer token required; only your own items are accessible |
| Shipping profiles | `GET /shipping-profiles/`<br>`GET /shipping-profiles/default`<br>`POST /shipping-profiles/`<br>`PATCH /shipping-profiles/{profile_id}`<br>`PATCH /shipping-profiles/{profile_id}/default`<br>`DELETE /shipping-profiles/{profile_id}` | Bearer token required; only your own profiles are accessible |
| Price history | `POST /price-history/`<br>`GET /price-history/listing/{listing_id}`<br>`GET /price-history/{history_id}`<br>`DELETE /price-history/{history_id}` | |
| Search results | `POST /search-results/`<br>`GET /search-results/session/{session_id}`<br>`GET /search-results/{result_id}`<br>`DELETE /search-results/{result_id}` | Bearer token required; only results under your own shopping sessions are accessible |
| Agent runs | `POST /agent-runs/`<br>`GET /agent-runs/session/{session_id}`<br>`GET /agent-runs/{run_id}`<br>`GET /agent-runs/{run_id}/steps`<br>`POST /agent-runs/{run_id}/execute`<br>`DELETE /agent-runs/{run_id}` | Bearer token required; runs and steps are owner-scoped (`404` for missing or foreign runs). Execute atomically claims a pending run, runs the read-only agent, persists redacted steps/evidence, and returns `AgentExecutionRead` (`answer`, `evidence`, `product_ids`, `limitations`). `GET /agent-runs/{run_id}/steps` returns ordered persisted `AgentRunStepRead` records (`step_index ASC`). Errors: 401 auth, 404 foreign/missing, 409 invalid claim/conflict, 429 rate/concurrency limit, 502 provider failure, 503 disabled/misconfigured, 504 timeout. |

Example:

```bash
curl http://localhost:8000/api/v1/health
```

### Authentication example

```bash
# Register
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"you@example.com","password":"a-strong-password"}'

# Login and keep the access token
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"you@example.com","password":"a-strong-password"}' \
  | python -c "import json, sys; print(json.load(sys.stdin)['access_token'])")

# Call a protected endpoint
curl -H "Authorization: Bearer $TOKEN" \
  http://localhost:8000/api/v1/shopping-sessions/
```

<a name="database"></a>

## 🗄️ Database

Full reference: [docs/database/README.md](docs/database/README.md).

- **Engine:** PostgreSQL 17, accessed asynchronously with SQLAlchemy 2 and `asyncpg`.
- **Schema management:** Alembic, configured in
  [`backend/alembic.ini`](backend/alembic.ini). The URL comes from `DATABASE_URL`
  in [`backend/migrations/env.py`](backend/migrations/env.py).
- **Tables created by the initial migration:** `users`, `retailers`, `products`,
  `product_listings`, `price_history`, `shopping_sessions`, `search_results`,
  `wishlist_items`, `shipping_profiles`, `agent_runs`.

### Ports

| Service | Inside Docker | On the host |
| --- | --- | --- |
| PostgreSQL | `postgres:5432` | `localhost:5433` |
| Redis | `redis:6379` | `127.0.0.1:6379` |
| Backend | `backend:8000` | `localhost:8000` |
| pgAdmin | `pgadmin:80` | `localhost:5050` |

### Docker networking and PostgreSQL connectivity

The backend container connects to `postgres:5432`, **not** `localhost:5432`. Inside
a container, `localhost` refers to that same container, where no database runs.
`postgres` is the Compose service name, resolved by Docker's internal DNS on the
shared `shopping-network`. `localhost:5433` is only for clients running on your host
machine (for example, a locally started Uvicorn or `psql`).

Redis follows the same rule: the backend uses `redis:6379`, while a backend running
on your host uses `redis://localhost:6379/0` (the port is published on
`127.0.0.1` only).

### Common Alembic commands

Through Docker (run from the repository root):

```bash
docker compose exec backend alembic current
docker compose exec backend alembic upgrade head
docker compose exec backend alembic history
```

Locally (run from `backend/`):

```bash
uv run alembic current
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "describe change"
```

> Run `revision --autogenerate` locally, not in the container: the backend service has
> no bind mount, so a revision generated inside the container would be lost when the
> container is recreated.

### Connecting directly to PostgreSQL

From the repository root:

```bash
docker compose exec postgres psql -U shopping_user -d shopping_assistant
```

### Data persistence

PostgreSQL data lives in the named Docker volume `postgres_data`; pgAdmin data lives
in `pgadmin_data`. With the Compose project name `ai-shopping-assistant`, the actual
volume names are `ai-shopping-assistant_postgres_data` and
`ai-shopping-assistant_pgadmin_data`. They survive container restarts and
`docker compose down`.

Redis is a disposable cache and deliberately has **no volume**: its contents are
lost when the container is recreated, which is safe because PostgreSQL is the
source of truth.

```bash
# List the project's volumes
docker volume ls | grep ai-shopping-assistant

# Inspect the database volume
docker volume inspect ai-shopping-assistant_postgres_data
```

> [!WARNING]
> `docker compose down -v` deletes these volumes and all database data.

<a name="environment-variables"></a>

## 🔐 Environment Variables

The Docker Compose stack and the backend's Pydantic settings read these variables.
Values are documented in [`.env.example`](.env.example), which is the template for
your local `.env`.

| Variable | Read by | Purpose |
| --- | --- | --- |
| `APP_NAME` | Backend | Application title shown in the API docs |
| `APP_VERSION` | Backend | Application version |
| `ENVIRONMENT` | Backend | Environment name; `development` enables SQL echo logging and the CORS origin allowlist |
| `API_V1_PREFIX` | Backend | Base path for API routes (default `/api/v1`) |
| `AGENT_ENABLED` | Backend | Enables `POST /agent-runs/{run_id}/execute` (default `false`; returns `503` when disabled) |
| `OPENAI_API_KEY` | Backend | OpenAI API key for agent execution (required when `AGENT_ENABLED=true`) |
| `OPENAI_MODEL` | Backend | OpenAI model name for agent execution (required when `AGENT_ENABLED=true`) |
| `OPENAI_TIMEOUT_SECONDS` | Backend | Per-request OpenAI client timeout in seconds (default `30.0`) |
| `AGENT_MAX_STEPS` | Backend | Maximum LangGraph LLM steps per run (default `8`, range `1..50`) |
| `AGENT_TOTAL_TIMEOUT_SECONDS` | Backend | Total execution timeout per run in seconds (default `60.0`) |
| `AGENT_MAX_CONCURRENT_RUNS_PER_USER` | Backend | Atomic per-user concurrent running-run limit (default `1`, range `1..20`) |
| `AGENT_RATE_LIMIT_REQUESTS` | Backend | Max started runs per user in the rate-limit window (default `10`, range `1..500`) |
| `AGENT_RATE_LIMIT_WINDOW_SECONDS` | Backend | Sliding rate-limit window in seconds (default `60`, range `1..86400`) |
| `AGENT_MAX_INPUT_CHARS` | Backend | Maximum query characters passed to the agent graph (default `4000`, range `100..50000`) |
| `DATABASE_URL` | Backend | SQLAlchemy async database URL. **Required** (no default). Compose builds it for the container; set it for local development |
| `JWT_SECRET_KEY` | Backend | Secret used to sign access tokens. **Required**, at least 32 characters. Generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `JWT_ALGORITHM` | Backend | JWT signing algorithm: `HS256` (default), `HS384` or `HS512` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Backend | Access-token lifetime in minutes (default `30`) |
| `PASSWORD_RESET_EXPIRE_MINUTES` | Backend | Legacy reset-link lifetime in minutes (default `30`) |
| `PASSWORD_RESET_OTP_EXPIRE_MINUTES` | Backend | OTP lifetime in minutes (default `10`) |
| `PASSWORD_RESET_OTP_MAX_ATTEMPTS` | Backend | Maximum verification attempts per OTP (default `5`, range `1..20`) |
| `PASSWORD_RESET_OTP_RESEND_COOLDOWN_SECONDS` | Backend | Minimum seconds between OTP requests per account (default `60`) |
| `PASSWORD_RESET_OTP_MAX_REQUESTS_PER_ACCOUNT` | Backend | OTP requests per account within the request window (default `5`) |
| `PASSWORD_RESET_OTP_MAX_REQUESTS_PER_IP` | Backend | OTP requests per client IP hash within the request window (default `20`) |
| `PASSWORD_RESET_OTP_REQUEST_WINDOW_MINUTES` | Backend | Rate-limit window for OTP requests in minutes (default `60`) |
| `PASSWORD_RESET_OTP_RETENTION_HOURS` | Backend | Expired OTP cleanup threshold in hours (default `24`) |
| `FRONTEND_URL` | Backend | Frontend base URL used by the legacy reset-link email (default `http://localhost:8081`) |
| `SMTP_HOST` | Backend | SMTP host for delivery. Leave empty for log mode (no email sent); SMTP is required for real OTP delivery |
| `SMTP_PORT` | Backend | SMTP port (default `587`) |
| `SMTP_USER` / `SMTP_PASSWORD` | Backend | Optional SMTP credentials; never commit or expose them |
| `SMTP_FROM_EMAIL` | Backend | Sender address for reset emails (default `no-reply@shopai.ma`) |
| `SMTP_USE_TLS` | Backend | Enable STARTTLS for SMTP (default `true`) |
| `GOOGLE_CLIENT_IDS` | Backend | Comma-separated Google OAuth client IDs accepted as ID-token audiences (web, iOS, Android). Empty/blank disables the endpoint with `503` |
| `GOOGLE_REQUIRE_NONCE` | Backend | Require the ID-token `nonce` claim to match the request nonce (default `true`) |
| `GOOGLE_JWKS_CACHE_TTL_SECONDS` | Backend | Google signing-certificate cache lifetime in seconds (default `21600`, range `0..86400`) |
| `EXPO_PUBLIC_API_URL` | Frontend | API base URL (default `http://localhost:8000/api/v1`), inlined at build time |
| `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID` | Frontend | Web Google OAuth client ID (public, not a secret) |
| `EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID` | Frontend | iOS Google OAuth client ID (public, not a secret) |
| `EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID` | Frontend | Android Google OAuth client ID (public, not a secret) |
| `FX_MAX_AGE_SECONDS` | Backend | Maximum accepted exchange-rate age for landed-cost estimates (default `86400`); no universal freshness window exists |
| `REDIS_URL` | Backend / Compose | Optional Redis URL. Unset or empty disables caching. Compose injects `redis://redis:6379/0`; host runs use `redis://localhost:6379/0` |
| `CACHE_ENABLED` | Backend | Enables caching when `REDIS_URL` is set (default `true`) |
| `CACHE_KEY_PREFIX` | Backend | Namespace for every cache key (default `aisa`) |
| `CACHE_DEFAULT_TTL_SECONDS` | Backend | Default entry TTL when an operation passes none (default `300`) |
| `CACHE_SOCKET_TIMEOUT_SECONDS` | Backend | Redis socket timeout (default `1.0`) |
| `CACHE_SOCKET_CONNECT_TIMEOUT_SECONDS` | Backend | Redis connection timeout (default `1.0`) |
| `POSTGRES_USER` | Compose / PostgreSQL | PostgreSQL username (default `shopping_user`) |
| `POSTGRES_PASSWORD` | Compose / PostgreSQL | PostgreSQL password |
| `POSTGRES_PASSWORD_URLENCODED` | Compose | URL-encoded form of `POSTGRES_PASSWORD`, embedded in `DATABASE_URL` |
| `POSTGRES_DB` | Compose / PostgreSQL | Database name (default `shopping_assistant`) |
| `PGADMIN_EMAIL` | Compose | pgAdmin login email |
| `PGADMIN_PASSWORD` | Compose | pgAdmin login password |

Important details:

- `DATABASE_URL` has no default in `Settings`
  ([`backend/app/core/config.py`](backend/app/core/config.py)); the app fails to start
  without it.
- `JWT_SECRET_KEY` also has no default and must be at least 32 characters. Local runs
  read it from `.env`; Compose passes it from the root `.env`.
- `POSTGRES_PASSWORD_URLENCODED` must match the URL-encoded form of
  `POSTGRES_PASSWORD`.
- Redis is optional: with no `REDIS_URL`, the backend uses `NullCache` and every
  endpoint keeps working. The client also reads optional
  `CACHE_SOCKET_TIMEOUT_SECONDS` and `CACHE_SOCKET_CONNECT_TIMEOUT_SECONDS`
  (default `1.0` each).
- Password-reset OTPs are delivered only when `SMTP_HOST` and the SMTP settings
  are configured; in log mode the code is not logged and no mail is sent. The
  email service uses the same SMTP configuration as the legacy reset link. OTPs
  are stored only as keyed hashes, expire after
  `PASSWORD_RESET_OTP_EXPIRE_MINUTES`, allow at most
  `PASSWORD_RESET_OTP_MAX_ATTEMPTS` verification attempts, and are rate-limited
  per account, per IP and by resend cooldown. SMTP delivery failures leave no
  usable OTP and still return the generic anti-enumeration response.
- Google Sign-In is disabled until `GOOGLE_CLIENT_IDS` contains at least one real
  OAuth client ID; until then `POST /api/v1/auth/google` returns `503`. The
  frontend needs the matching platform variable (`EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID`,
  `..._IOS_...` or `..._ANDROID_...`) in `frontend/.env`. Never put a Google
  client secret in the frontend: the app uses the ID-token flow only, and the
  backend verifies tokens against Google's public certificates.
- `GOOGLE_REQUIRE_NONCE` defaults to `true` and the frontend always generates and
  sends a nonce; only set it to `false` for a non-browser/legacy client that
  cannot send one (doing so weakens replay binding). Google certificate refresh
  on an unknown key ID is throttled for 30 seconds; cache expiry/fetch failures
  return `503` rather than accepting an unverified token.
- Compose interpolates the whole file before applying profiles, so `PGADMIN_EMAIL`
  and `PGADMIN_PASSWORD` are required by any `docker compose` command, even when
  pgAdmin is not started.
- `.env` is git-ignored. Never commit real credentials.

<a name="google-sign-in-setup"></a>

## 🔑 Google Sign-In Setup

This is the mandatory manual Google Cloud Console step for the implemented
Google Sign-In flow. No client IDs, client secrets, or credentials are committed
to the repository. The backend verifies Google ID tokens; the frontend never
sends an email or name to `/auth/google` and never holds a client secret.

### 1. Create the Google Cloud project and consent screen

1. Open <https://console.cloud.google.com/> and create or select a project.
2. Go to **APIs & Services → OAuth consent screen**. Choose **External** (or
   **Internal** for a Google Workspace organization), set the app name, support
   email and developer contact, and add the `openid`, `email` and `profile`
   scopes (the Expo provider requests profile and email by default).
3. While the app is in **Testing**, add every Google account you will test with
   under **Test users**. Publish the app before letting arbitrary users sign in.
4. **APIs & Services → Credentials → Create credentials → OAuth client ID**.
   Create one client for each platform you run.

### 2. Create the OAuth clients and register exact URIs/origins

**Web application** (used by Expo Web and `npm run web` on port 8081):

- **Authorized JavaScript origins:** `http://localhost:8081` for development;
  add your production web origin (for example `https://app.example.com`).
- **Authorized redirect URIs:** `http://localhost:8081` for development; add the
  same production origin. Expo AuthSession uses the browser's current origin as
  the redirect URI (root path, no trailing slash, no `/callback` path). If your
  Expo web server uses another host or port, register that exact origin
  (scheme, host and port must match).

**iOS** (development/production build, not Expo Go):

- Choose your app identifier (for example `com.example.shopai`) and set it as
  `expo.ios.bundleIdentifier` in `frontend/app.json`. The current `app.json` has
  no bundle identifier, so this is required before a native build can use an iOS
  client ID.
- Create an **iOS** OAuth client with that bundle ID. Copy its client ID to
  `EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID`.
- Expo AuthSession's default native redirect is
  `<applicationId>:/oauthredirect`, so for that example it is
  `com.example.shopai:/oauthredirect`. Add the application ID to the Expo
  `scheme` (for example `"scheme": ["frontend", "com.example.shopai"]`) so the
  OS returns the browser redirect to the app, then create a development build
  (`npx expo prebuild` / `npx expo run:ios` or EAS Build). Rebuild after changing
  native identifiers; Expo Go does not use your bundle ID.

**Android** (development/production build, not Expo Go):

- Set `expo.android.package` in `frontend/app.json` (for example
  `com.example.shopai`) and register the SHA-1 fingerprint(s) of the certificate
  you sign with (debug and release certificates are different).
- Create an **Android** OAuth client with that package name and SHA-1. Copy its
  client ID to `EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID`.
- Its default native redirect is also
  `<applicationId>:/oauthredirect` (for example
  `com.example.shopai:/oauthredirect`); register the same scheme in the Expo
  config and rebuild. The exact native redirect/deep-link acceptance must be
  confirmed on a real build because iOS/Android OAuth clients bind the bundle
  ID/package and signing certificate rather than a web-style redirect list.

### 3. Configure the backend

In the repository-root `.env` (for Docker Compose) or `backend/.env` (local
Uvicorn):

```dotenv
GOOGLE_CLIENT_IDS=1234567890-web.apps.googleusercontent.com,1234567890-ios.apps.googleusercontent.com,1234567890-android.apps.googleusercontent.com
GOOGLE_REQUIRE_NONCE=true
GOOGLE_JWKS_CACHE_TTL_SECONDS=21600
GOOGLE_AUTH_RATE_LIMIT_REQUESTS=15
GOOGLE_AUTH_RATE_LIMIT_WINDOW_SECONDS=60
```

- `GOOGLE_CLIENT_IDS` is a comma-separated allowlist of every client ID whose
  tokens you accept (web, iOS and Android). Spaces around entries are ignored.
  Leave it empty only to disable Google Sign-In (`503` from `/auth/google`).
- `GOOGLE_REQUIRE_NONCE=true` is the default and matches the frontend, which
  always generates a random nonce. Do not disable it for the frontend.
- `GOOGLE_AUTH_RATE_LIMIT_REQUESTS` (default `15`) and
  `GOOGLE_AUTH_RATE_LIMIT_WINDOW_SECONDS` (default `60`) control per-IP rate
  limiting on `POST /api/v1/auth/google` (uses Redis when configured, with an
  in-memory fallback when Redis is unavailable).
- Ensure database migrations are up to date (`alembic upgrade head`, which runs
  automatically in Docker Compose) so `external_identities` and
  `consumed_oidc_nonces` exist.
- Restart the backend after changing `.env`. With Compose:
  `docker compose up -d --force-recreate backend`; with local Uvicorn stop and
  restart the process. A plain reload of the browser does not reload backend
  settings.

### 4. Configure the frontend

```bash
cd frontend
cp .env.example .env
```

```dotenv
EXPO_PUBLIC_API_URL=http://localhost:8000/api/v1
EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID=1234567890-web.apps.googleusercontent.com
EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID=1234567890-ios.apps.googleusercontent.com
EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID=1234567890-android.apps.googleusercontent.com
```

These are public OAuth client IDs, not secrets. Expo inlines `EXPO_PUBLIC_*`
values at build time: restart with `npx expo start -c` after editing
`frontend/.env`, and rebuild native binaries when native env values change.
Without the current platform's client ID, tapping Google shows a
"Google Sign-In is not configured ... Set EXPO_PUBLIC_GOOGLE_..._CLIENT_ID"
notice and never opens Google.

### 5. Verify the real flow

1. Start the backend (with `GOOGLE_CLIENT_IDS` set) and the frontend web app
   (`npm run web`, default <http://localhost:8081>).
2. Open `/sign-in`, tap **Continue with Google**, choose a test Google account,
   and approve the consent screen. The Google popup URL contains your web client
   ID, redirect URI `http://localhost:8081` and a random `nonce`. On web, Google
   redirects the popup back to the app origin, `WebBrowser.maybeCompleteAuthSession()`
   delivers the callback URL to the opener over a trusted same-origin message and
   Expo closes the popup automatically; the main window owns the auth state.
3. Frontend then calls `POST /api/v1/auth/google` with JSON
   `{"id_token":"<Google ID token>","nonce":"<same nonce>"}` and receives the
   normal application `Token` (`access_token` with `token_type: "bearer"`). The
   app stores this JWT through the existing `authStorage` path (SecureStore on
   native, memory on web), updates `AppContext`, and navigates to Home. The raw
   Google token is never logged.
4. Sign in again with the same Google account: the same user and external
   identity are reused (no duplicate account). Registering a password account
   with the same email first and then trying Google must return `409` with the
   "Google Sign-In does not link automatically" message; it must not auto-link.
5. Disable that user in the database and try again: the API returns `403`
   "This account is disabled." An account without a verified Google email is
   rejected with `403`.

### 6. Common Google/OAuth errors

| Symptom | Cause and fix |
| --- | --- |
| `redirect_uri_mismatch` | Registered redirect URI does not exactly match the browser origin (`http://localhost:8081`, no path or trailing slash) or native deep link. Fix the Web client Authorized redirect URIs and/or native scheme/application ID; ensure `http` vs `https`, `localhost` vs `127.0.0.1`, and port match. |
| `origin_mismatch` / popup blocked | Browser origin not in Authorized JavaScript origins or popup blocked. Add the exact origin and allow the popup for the app origin. |
| `invalid_client` / Google "Access blocked" | Wrong or missing client ID for the platform, app not published/account not a test user, or client ID deleted. Recreate/copy the correct ID and add test users while Testing. |
| `access_denied` or app says "Google Sign-In was cancelled." | User closed the popup or denied consent. Retry; no account is created. |
| Frontend notice `Google Sign-In is not configured for web/ios/android. Set EXPO_PUBLIC_GOOGLE_..._CLIENT_ID.` | Missing/empty frontend env or stale bundle. Add the platform client ID to `frontend/.env`, restart `npx expo start -c`, rebuild native apps. |
| Backend `503` "Google Sign-In is not configured on this server." | `GOOGLE_CLIENT_IDS` is empty on the running backend. Set it and restart the backend. |
| Backend `401` "Invalid or expired Google ID token." | Token expired or clock skew, wrong issuer, wrong audience (client ID missing from `GOOGLE_CLIENT_IDS`), bad signature, malformed/access token rather than ID token. Sync clocks and check the listed client IDs. |
| Backend `401` "Invalid Google ID token nonce." | Frontend did not send the same nonce that was put in the Google request (or backend `GOOGLE_REQUIRE_NONCE=true` with a legacy client that omits the nonce). Use the current frontend / rebuild and keep nonce enabled. |
| Backend `401` "Google ID token nonce has already been used." | The same ID token / nonce was replayed after already being accepted once. Initiate a fresh Google Sign-In flow so the frontend generates a new nonce. |
| Backend `429` "Too many Google sign-in attempts. Please try again later." | Per-IP rate limit on `POST /api/v1/auth/google` exceeded. Wait for the `Retry-After` interval (default window `60` s) before retrying. |
| Backend `403` "Google account email is missing or not verified." | Google account has no verified email claim. Use a Google account with a verified email; the backend never trusts an unverified email. |
| Backend `403` "This account is disabled." | The linked local user is inactive. Re-enable the user or use another account. |
| Backend `409` "An account with this email already exists. Sign in with your password; Google Sign-In does not link automatically." | A password account already uses that email. Sign in with the password; automatic linking is intentionally disabled. |
| Backend `503` "Google Sign-In is temporarily unavailable." | Google certificate fetch failed or timed out. Check outbound HTTPS access to `www.googleapis.com` / `oauth2.googleapis.com`, then retry; token verification never falls back to an unverified decode. |
| `Network request failed` / CORS message in frontend | Backend not running at `EXPO_PUBLIC_API_URL` or origin not allowed. Check the URL/health endpoint and the backend CORS development origins (`http://localhost:8081`). |
| `invalid_grant` during native code exchange | Authorization code expired/reused or PKCE redirect mismatch. Retry promptly, verify platform client ID and native redirect scheme, and sync device time. |

### 7. Platform status

| Platform | Current status | Notes |
| --- | --- | --- |
| **Expo Web** (`npm run web`) | Ready once configured | Uses `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID` and browser origin `http://localhost:8081` as redirect URI. |
| **Expo Go** | Not supported for native Google OAuth | Uses Expo Go's own bundle ID rather than a custom native identifier. |
| **Android dev build** | Not configured yet | `frontend/app.json` has no `expo.android.package` yet; must be added alongside an Android OAuth client and SHA-1 fingerprint. |
| **iOS dev build** | Not configured yet | `frontend/app.json` has no `expo.ios.bundleIdentifier` yet; must be added alongside an iOS OAuth client. |
| **Production deployment** | Requires production config | Requires HTTPS origin/redirect URI, published OAuth consent screen, production `GOOGLE_CLIENT_IDS`, and Redis for shared multi-worker rate limiting. |

<a name="docker-commands"></a>

## 🐳 Docker Commands

Run from the repository root.

```bash
# Build and start the backend, PostgreSQL and Redis in the background
docker compose up -d --build

# Show container status
docker compose ps

# Follow backend logs
docker compose logs -f backend

# Follow Redis logs
docker compose logs -f redis

# Check Redis health
docker compose exec redis redis-cli ping

# Follow all logs
docker compose logs -f

# Restart the backend
docker compose restart backend

# Rebuild the backend after code or dependency changes
docker compose up -d --build backend

# Open a shell in the backend container
docker compose exec backend sh

# Run Alembic inside the backend container
docker compose exec backend alembic current

# Start pgAdmin as well
docker compose --profile tools up -d pgadmin

# Stop containers (database volume is preserved)
docker compose down

# Stop containers and DELETE the database volumes
docker compose down -v
```

<a name="troubleshooting"></a>

## 🩺 Troubleshooting

**`Set POSTGRES_PASSWORD_URLENCODED in root .env`**
Add `POSTGRES_PASSWORD_URLENCODED` to `.env` as the URL-encoded form of
`POSTGRES_PASSWORD` (for example, `p@ss` becomes `p%40ss`).

**`Set POSTGRES_PASSWORD in root .env`**
Copy `.env.example` to `.env` and set a password.

**`Set PGADMIN_EMAIL` / `Set PGADMIN_PASSWORD`**
Compose requires both variables for every command, even if you never start pgAdmin.
Add them to `.env`.

**Backend exits with a database connection error**
- Check that PostgreSQL is healthy: `docker compose ps`.
- Inside Docker the host must be `postgres` and the port `5432` — not
  `localhost`.
- Make sure `POSTGRES_PASSWORD_URLENCODED` matches `POSTGRES_PASSWORD`.
- Read the logs: `docker compose logs backend`.

**`DATABASE_URL` validation error when running locally**
Pydantic Settings reads `.env` from the current working directory. Create
`backend/.env` with `DATABASE_URL` set, or export it in your shell before starting
Uvicorn.

**Port already in use (`8000`, `5433` or `5050`)**
Stop the conflicting service, or change the host-side port in `compose.yaml`.
Also make sure the Docker backend is stopped before starting a local Uvicorn on
port `8000`.

**Migration errors after changing the schema**
Inspect the current state and the backend logs:

```bash
docker compose exec backend alembic current
docker compose logs backend
```

Correct the underlying migration or schema issue in the code, then apply pending
migrations:

```bash
docker compose exec backend alembic upgrade head
```

> [!WARNING]
> `docker compose down -v` deletes the persistent volumes and all database data.
> It is not a routine reset step.

**Dependencies changed but the container still runs old code**
Rebuild: `docker compose up -d --build backend`.

**pgAdmin cannot reach the database**
From inside the Docker network, use host `postgres` and port `5432`. From your host
machine, use `localhost:5433`.

---

## License

No license has been declared at the repository root yet.
