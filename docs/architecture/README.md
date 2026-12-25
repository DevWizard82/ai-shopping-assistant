# Application architecture

Status: **Implemented** for the backend, database, infrastructure and the
Expo frontend MVP and the A5 bounded agent execution layer are implemented; some integrations remain partial.
Details are labeled throughout.

- [System overview](#system-overview)
- [Backend architecture](#backend-architecture)
- [Frontend/backend interaction](#frontendbackend-interaction)
- [Infrastructure architecture](#infrastructure-architecture)

---

## System overview

```mermaid
flowchart LR
    subgraph Client["Client"]
        Expo["Expo app<br/>5 tabs + typed API client"]
        Auth["JWT auth<br/>SecureStore native / memory web"]
        Expo --> Auth
    end

    subgraph Backend["FastAPI backend - backend/app"]
        Main["FastAPI app<br/>main.py"]
        Routes["API routes<br/>api/routes"]
        Schemas["Pydantic schemas<br/>schemas/"]
        Deps["Dependencies<br/>get_db, CurrentUser, CacheDep"]
        Security["Security<br/>JWT + Argon2id"]
        Handlers["Exception handlers"]
        Services["Services<br/>business logic + transactions"]
        Domain["Domain<br/>Money, normalization,<br/>matching, pricing,<br/>landed cost"]
        Repos["Repositories<br/>queries + flush"]
        Models["SQLAlchemy models<br/>models/"]
        Cache["CacheService<br/>RedisCache / NullCache"]
        Integrations["app/integrations<br/>ADAPTER REGISTRY"]
    end

    subgraph Data["Data stores"]
        PG[("PostgreSQL 17")]
        Redis[("Redis 7.4<br/>optional cache")]
    end

    subgraph External["External / AI"]
        LG["LangGraph<br/>SCAFFOLDED"]
        LLM["OpenAI API<br/>SCAFFOLDED"]
    end

    Expo -->|"JSON over HTTP"| Routes
    Main --> Routes
    Routes --> Schemas
    Routes --> Deps
    Deps --> Security
    Routes --> Services
    Services --> Repos
    Repos --> Models
    Models --> PG
    Services --> Cache
    Cache --> Redis
    Services -->|"normalization, matching, ingestion"| Domain
    Handlers -.->|"registered on"| Main
    Services -.->|"planned orchestration"| LG
    LG -.->|"planned"| LLM
    Integrations -->|"retailer adapter registry"| Services
```

**Reading the diagram:** solid arrows are dependencies that exist in the code;
dotted arrows are scaffolded or planned and are labeled as such. The Expo
frontend calls the FastAPI routes over JSON/HTTP, and the normalization, matching
and ingestion services use the framework-free domain layer.

Current responsibilities:

| Layer | Responsibility | Status |
| --- | --- | --- |
| Expo app | Five destinations (Home, Explore, Ask AI, My List, Profile), onboarding/auth screens, typed API client, JWT auth | Implemented (MVP) |
| API routes | HTTP contracts for the registered resource groups | Implemented |
| Pydantic schemas | Request validation and response serialization | Implemented |
| Services | Business rules, ownership checks, transactions, cache | Implemented |
| Domain | Pure, framework-free logic: `Money`, normalization value objects, identifiers, units, matching engines and ingestion extraction | Implemented |
| Repositories | SQLAlchemy queries and `flush`, no commits | Implemented |
| ORM models | 18 tables in `backend/app/models/__init__.py` | Implemented |
| PostgreSQL | Persistent source of truth | Implemented |
| Redis | Optional read-through cache for catalogue reads | Implemented (optional) |
| LangGraph / OpenAI | Bounded read-only agent execution, tool registry, persisted runs/steps, Ask AI endpoint and frontend integration | Implemented (A5 MVP) |
| Integrations | Retailer adapter protocol and registry; no production adapter registered | Scaffolded |

---

## Backend architecture

The backend lives in `backend/app/` and follows a layered
route → service → repository → ORM flow.

### Package organization

| Path | Responsibility |
| --- | --- |
| `main.py` | Creates the FastAPI app, runs the lifespan (Redis connection), registers routers and exception handlers |
| `api/routes/` | One module per resource; validates HTTP input and declares responses |
| `api/dependencies.py` | `get_db`, `get_current_user`/`CurrentUser`, `get_cache`/`CacheDep`, `HTTPBearer` |
| `api/exception_handlers.py` | Maps domain exceptions to HTTP status codes |
| `core/config.py` | Pydantic Settings loaded from environment / `.env` |
| `core/security.py` | Argon2id password hashing, JWT creation and decoding |
| `core/exceptions.py` | `NotFoundError`, `ConflictError`, `BusinessRuleError`, `UnauthorizedError`, `ForbiddenError` |
| `db/base.py` | SQLAlchemy `DeclarativeBase` |
| `db/session.py` | Async engine, session factory, `get_db` generator |
| `db/check.py` | Manual database connectivity helper (not used by the API) |
| `models/__init__.py` | All ORM entities and mixins |
| `schemas/` | Pydantic request/response models |
| `repositories/` | Data access per aggregate; `flush` only, never `commit` |
| `services/` | Business rules, ownership, cache, commit/rollback |
| `cache/` | `CacheService` protocol, `RedisCache`, `NullCache`, key builders, TTLs, client factory |
| `domain/` | Pure domain logic with no infrastructure imports (`Money`, normalization, identifiers, units) |
| `agents/` | Bounded LangGraph execution, OpenAI provider client, lifecycle/limits, redaction, and 14 read-only tools |
| `integrations/` | Retailer adapter protocol and registry; no production adapter registered |
| `migrations/` | Alembic environment and revisions |
| `tests/` | Fast SQLite suite plus PostgreSQL/Redis integration suite |

### Request lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as FastAPI route
    participant D as Dependencies
    participant S as Service
    participant K as CacheService
    participant Repo as Repository
    participant DB as PostgreSQL

    C->>R: HTTP request
    R->>D: resolve get_db / CurrentUser / CacheDep
    D->>DB: open AsyncSession
    D-->>R: AsyncSession, optional User, CacheService
    R->>S: call service method
    opt cached read
        S->>K: get(cache key)
        K-->>S: cached value or None
    end
    S->>Repo: query or persist
    Repo->>DB: SELECT / INSERT / UPDATE / DELETE
    DB-->>Repo: rows
    Repo-->>S: ORM entities
    opt cache miss on read
        S->>K: set(key, value, ttl)
    end
    opt write
        S->>DB: commit()
        S->>K: invalidate after commit
    end
    S-->>R: Pydantic read model
    R-->>C: JSON response
    Note over R,C: Domain exceptions map to 400 / 401 / 403 / 404 / 409
```

Notes:

- FastAPI resolves dependencies before the route body. `get_db` yields one
  `AsyncSession` per request; `CurrentUser` decodes the bearer token and loads the
  user; `CacheDep` returns `app.state.cache`.
- Services own the transaction boundary: they call `session.commit()` and
  `session.rollback()` on error. Repositories only `flush()`.
- Cache invalidation happens **after** a successful commit. Redis failures are
  swallowed and logged; they never turn a committed write into an HTTP error.
- Writes are synchronous with the request. There is no background worker, task
  queue or outbox.

### Dependency injection

FastAPI's `Depends` is the only container. Routes define small factory functions
such as `get_product_service(session, cache)`; shared dependencies live in
`api/dependencies.py`:

- `get_db` → `AsyncSession` from `AsyncSessionLocal`.
- `get_current_user` → validates `Authorization: Bearer <token>` and returns the
  active `User`.
- `get_cache` → the `CacheService` stored on `app.state` by the lifespan.

There is no service locator, global container or wiring module.

### Error handling

Domain exceptions are plain Python classes and are translated centrally:

| Exception | HTTP status | Notes |
| --- | --- | --- |
| `NotFoundError` | 404 | Also used for resources owned by another user, to avoid leaking existence |
| `ConflictError` | 409 | Duplicate retailer name, wishlist entry, listing external id, etc. |
| `BusinessRuleError` | 400 | Registered; rarely raised today |
| `UnauthorizedError` | 401 | Includes `WWW-Authenticate: Bearer` |
| `ForbiddenError` | 403 | Raised when a signed-in user lacks curator/admin access |
| `RequestValidationError` | 422 | FastAPI default for invalid bodies/params |
| `IntegrityError` | 409 | Caught inside services that translate it to `ConflictError` |

Unhandled exceptions produce FastAPI's default 500 response.

### Configuration

`Settings` (`core/config.py`) is a Pydantic Settings class loaded from the
environment and `.env`, cached with `lru_cache`. Required: `DATABASE_URL` and
`JWT_SECRET_KEY` (at least 32 characters). Optional: JWT algorithm/lifetime, Redis
URL, cache enable flag, key prefix, TTL and socket timeouts. See the environment
variable table in the [root README](../../README.md#environment-variables).

### Domain logic and infrastructure separation

Most business logic currently lives in the service layer, which knows about both
the database and the cache. `app/domain/` is the deliberate exception: it is
framework-free, has no I/O, and is used for logic that must stay deterministic
and independently testable. It contains A1 `Money` (exact `Decimal` arithmetic,
currency syntax validation, no implicit rounding) and the normalization package
(provenance, text keys, identifiers, exact unit conversion, attribute definitions
and validation, completeness reporting, multi-value interpretation and the
variant-signature view). The normalization, matching and ingestion services
import it. See [Domain documentation](../domain/README.md).

The matching subpackage (`app/domain/matching/`) provides the family engine
(`match_family`, frozen F1–F16), the variant engine (`match_variant`, V1–V21,
`VariantKey`) and product orchestration (`match_product`,
`ProductMatchResult`/`OverallRelation`). Policies, keys and results are
documented in [Matching documentation](../matching/README.md).
Candidate discovery and bounded matching are integrated into ingestion T2
(A2.8.1), and the normalized catalogue read projection exposes persisted
attributes and offers through `GET /products/{id}/normalized` and
`GET /products/{id}/offers` (A2.8.2).

The retailer-ingestion pipeline (adapter registry, ingestion saga, leases,
persistence and retailer API) is documented in
[Retailer ingestion](../ingestion/README.md).

The landed-cost slice spans `app/domain/landed_cost/` (deterministic calculator),
`app/fx/` (directed rates, snapshots and freshness), `app/customs/` (versioned
verified rules) and `app/shipping/` (explicit logistics facts).
`app/services/landed_cost.py` orchestrates them and persists immutable
`landed_cost_estimates` snapshots; `app/services/landed_cost_insight.py`
composes the owner-scoped A4.7/A4.8 target-only insight; and
`app/api/routes/landed_cost.py` exposes the authenticated API. See
[Landed cost](../landed-cost/README.md) and [Pricing statistics](../pricing/README.md).

---

## Frontend/backend interaction

### Implemented integration

The Expo Router app in `frontend/src` has five primary destinations - Home,
Explore, Ask AI, My List and Profile - plus onboarding and authentication
screens and a typed API client (`src/api/client.ts`, `endpoints.ts`,
`types.ts`) that calls the FastAPI catalogue, authentication, user-owned
resource, matching, retailer-integration and landed-cost endpoints over
JSON/HTTP.

- The API base URL defaults to `http://localhost:8000/api/v1` and can be
  overridden by `EXPO_PUBLIC_API_URL` or the Profile/Account screen.
- Requests attach a bearer token when authenticated; FastAPI `detail` errors
  become `ApiError`; a 401 logs the user out.
- `AppContext` holds token, user, API origin and health state.
- Native tokens use `expo-secure-store`; web tokens are memory-only, so a
  browser reload requires signing in again.
- The API origin must be explicitly trusted, and a token is bound to the origin
  it authenticated against; changing origin clears authentication first.
- The app calls normalization, matching, retailer-integration and landed-cost
  endpoints from the Explore/catalogue experience. Statistics and deal
  evaluation remain domain-level without dedicated API or UI workflows.

See [Frontend documentation](../frontend/README.md).

### Implemented interaction: catalogue load

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant App as Home / Explore screen
    participant C as API client
    participant API as FastAPI
    participant DB as PostgreSQL

    U->>App: open Home or Explore
    App->>C: GET /products/ (skip, limit)
    C->>API: HTTP request with optional Bearer token
    API->>DB: SELECT products
    DB-->>API: rows
    API-->>C: 200 list[ProductRead]
    C-->>App: typed products
    App-->>U: render catalogue and offers
```

For endpoint details see the [API documentation](../api/README.md).

---

## Infrastructure architecture

Defined by [`compose.yaml`](../../compose.yaml).

```mermaid
flowchart TB
    subgraph Host["Developer host"]
        H8000["localhost:8000"]
        H5433["localhost:5433"]
        H6379["127.0.0.1:6379"]
        H5050["localhost:5050"]
    end

    subgraph Net["shopping-network - bridge driver"]
        BE["backend<br/>uvicorn :8000"]
        PG[("postgres<br/>PostgreSQL 17 :5432")]
        RD[("redis<br/>Redis 7.4 :6379")]
        PGA["pgadmin<br/>:80 - tools profile"]
    end

    V1[("postgres_data volume")]
    V2[("pgadmin_data volume")]

    H8000 --> BE
    H5433 --> PG
    H6379 --> RD
    H5050 --> PGA
    BE -->|"asyncpg :5432"| PG
    BE -->|"redis://redis:6379/0"| RD
    PGA -->|"postgres:5432"| PG
    BE -.->|"depends_on: postgres healthy"| PG
    PGA -.->|"depends_on: postgres healthy"| PG
    PG --- V1
    PGA --- V2
```

### Services

| Service | Image / build | Internal address | Host address | Purpose |
| --- | --- | --- | --- | --- |
| `backend` | built from `backend/Dockerfile` | `backend:8000` | `localhost:8000` | Runs `alembic upgrade head` then Uvicorn |
| `postgres` | `postgres:17` | `postgres:5432` | `localhost:5433` | Persistent database |
| `redis` | `redis:7.4-alpine` | `redis:6379` | `127.0.0.1:6379` | Optional cache |
| `pgadmin` | `dpage/pgadmin4:latest` | `pgadmin:80` | `localhost:5050` | Optional database UI (`tools` profile) |

### Networks, volumes and health

- **Network:** one user-defined bridge network, `shopping-network`; all services
  join it, and Compose DNS resolves service names inside it.
- **Volumes:** `postgres_data` (database files) and `pgadmin_data` (pgAdmin
  state). Redis deliberately has **no volume** because it is disposable.
- **Health checks:** PostgreSQL uses `pg_isready`; Redis uses `redis-cli ping`.
  The backend and pgAdmin wait for PostgreSQL to be healthy. The backend does
  **not** wait for Redis: if Redis is unavailable it starts with `NullCache`.
- **Startup command:** the backend container overrides the image command with
  `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000`.

### Data store responsibilities

| Store | Responsibility | Source of truth? |
| --- | --- | --- |
| PostgreSQL | All application data: catalogue, listings, prices, sessions, users, wishlist, shipping profiles, search results, agent runs, normalization/ingestion records and landed-cost estimates | **Yes** |
| Redis | Read-through cache for product/listing/retailer reads; no persistence | No; disposable |

The backend inside Docker uses `postgres:5432` and `redis:6379`; a backend run on
the host uses `localhost:5433` and `redis://localhost:6379/0`. See the
[Database documentation](../database/README.md) for the schema and caching notes.
