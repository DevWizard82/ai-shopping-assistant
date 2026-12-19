# Application architecture

Status: **Implemented** for the backend, database and infrastructure described
here; the Expo frontend is **Scaffolded** and the AI agent layer is
**Scaffolded**. Details are labeled throughout.

- [System overview](#system-overview)
- [Backend architecture](#backend-architecture)
- [Frontend/backend interaction](#frontendbackend-interaction)
- [Infrastructure architecture](#infrastructure-architecture)

---

## System overview

```mermaid
flowchart LR
    subgraph Client["Client"]
        Expo["Expo / React Native app<br/>Home + Explore tabs"]
        NoApi["API client<br/>NOT IMPLEMENTED"]
        Expo -.-> NoApi
    end

    subgraph Backend["FastAPI backend - backend/app"]
        Main["FastAPI app<br/>main.py"]
        Routes["API routes<br/>api/routes"]
        Schemas["Pydantic schemas<br/>schemas/"]
        Deps["Dependencies<br/>get_db, CurrentUser, CacheDep"]
        Security["Security<br/>JWT + Argon2id"]
        Handlers["Exception handlers"]
        Services["Services<br/>business logic + transactions"]
        Domain["Domain<br/>Money and normalization"]
        Repos["Repositories<br/>queries + flush"]
        Models["SQLAlchemy models<br/>models/"]
        Cache["CacheService<br/>RedisCache / NullCache"]
    end

    subgraph Data["Data stores"]
        PG[("PostgreSQL 17")]
        Redis[("Redis 7.4<br/>optional cache")]
    end

    subgraph External["External / AI"]
        LG["LangGraph<br/>SCAFFOLDED"]
        LLM["OpenAI API<br/>SCAFFOLDED"]
        Integrations["app/integrations<br/>EMPTY"]
    end

    NoApi -.->|"no HTTP calls exist today"| Routes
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
    Services -.->|"domain not wired yet"| Domain
    Handlers -.->|"registered on"| Main
    Services -.->|"planned orchestration"| LG
    LG -.->|"planned"| LLM
    Integrations -.->|"planned providers"| Services
```

**Reading the diagram:** solid arrows are dependencies that exist in the code;
dotted arrows are scaffolded or planned and are labeled as such. The frontend
currently makes no HTTP requests to the backend. `app/domain/money.py` exists and
is tested, but no service imports it yet.

Current responsibilities:

| Layer | Responsibility | Status |
| --- | --- | --- |
| Expo app | Two starter tab screens, theming, no shopping UI | Scaffolded |
| API routes | HTTP contracts for 12 resource groups | Implemented |
| Pydantic schemas | Request validation and response serialization | Implemented |
| Services | Business rules, ownership checks, transactions, cache | Implemented |
| Domain | Pure, framework-free logic: `Money`, normalization value objects, identifiers and units | Implemented (not wired) |
| Repositories | SQLAlchemy queries and `flush`, no commits | Implemented |
| ORM models | 10 tables in `backend/app/models/__init__.py` | Implemented |
| PostgreSQL | Persistent source of truth | Implemented |
| Redis | Optional read-through cache for catalogue reads | Implemented (optional) |
| LangGraph / OpenAI | Dependencies and an `agent_runs` table only | Scaffolded |
| Integrations | Empty package | Scaffolded |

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
| `agents/`, `integrations/` | Empty placeholder packages |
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
| `ForbiddenError` | 403 | Registered; no route raises it yet because there are no roles |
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
variant-signature view). None of it is imported by a service yet. See
[Domain documentation](../domain/README.md).

The matching subpackage (`app/domain/matching/`) adds the family matching engine,
`match_family`, with the frozen F1–F16 decision precedence and a
`FamilyMatchResult` that requires both `FamilyKey` values. Variant matching and
`VariantKey` are not implemented.

---

## Frontend/backend interaction

### Current state: no integration

The Expo app is the stock starter template:

- It has two tab screens, `src/app/index.tsx` (Home) and `src/app/explore.tsx`
  (Explore), plus `src/app/_layout.tsx` for the tab navigator.
- It has **no API client**, no `fetch` calls, no base URL configuration, no
  authentication storage and no shopping screens.
- It does not call the FastAPI backend at all.

See [Frontend documentation](../frontend/README.md) for the full structure.

### Illustrative planned workflow (NOT implemented)

The sequence below shows how a future integration could look. It is a design
sketch, not a description of current behavior.

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant App as Expo screen
    participant API as FastAPI
    participant DB as PostgreSQL

    U->>App: enter a shopping query
    Note over App,API: PLANNED - no API client exists today
    App-->>API: POST /api/v1/shopping-sessions
    API->>DB: persist ShoppingSession
    API-->>App: 201 ShoppingSessionRead
    App-->>U: render the session
    Note over App,API: Authentication would use a Bearer token
```

For a real (backend-only) interaction, see the [API documentation](../api/README.md).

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
    BE -->|"postgresql+asyncpg://postgres:5432"| PG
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
| PostgreSQL | All application data: catalogue, listings, prices, sessions, users, wishlist, shipping profiles, search results, agent runs | **Yes** |
| Redis | Read-through cache for product/listing/retailer reads; no persistence | No; disposable |

The backend inside Docker uses `postgres:5432` and `redis:6379`; a backend run on
the host uses `localhost:5433` and `redis://localhost:6379/0`. See the
[Database documentation](../database/README.md) for the schema and caching notes.
