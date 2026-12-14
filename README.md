<div align="center">

<h1>AI Shopping Assistant</h1>

<p>
  <strong>Intelligent product discovery and price comparison for the Moroccan market.</strong><br>
  A FastAPI backend with PostgreSQL, packaged for Docker Compose.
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
  sessions, wishlists, shipping profiles, search results and agent-run records.
  The AI agent layer is scaffolded; authentication is not implemented yet.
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
profiles, search results and agent-run records, persisted in PostgreSQL.

The product goal is AI-assisted product discovery and price comparison. Today the
backend delivers the commerce data model and API; the OpenAI and LangGraph
dependencies, configuration and agent-related tables exist, but **no agent logic is
implemented yet**.

This README documents the backend and its infrastructure. The repository also
contains an Expo (React Native) frontend under [`frontend/`](frontend/); frontend
documentation will be added later.

<a name="features"></a>

## ✨ Features

### ✅ Implemented

- REST API for products, retailers, listings, users, shopping sessions, wishlist,
  shipping profiles, price history, search results and agent-run records.
- Async persistence with SQLAlchemy 2, `asyncpg` and PostgreSQL 17.
- Alembic migrations, including one initial migration that creates the full schema.
- Health check at `GET /api/v1/health`.
- Docker Compose stack for the backend and PostgreSQL, with an optional pgAdmin
  service.
- Auto-generated OpenAPI documentation at `/docs` and `/redoc`.

### 🧭 Planned or not yet implemented

- **Authentication and authorization** — user registration is disabled.
- **AI agent execution** (LangGraph / OpenAI) — dependencies and data models only.
- **Automated tests** — `pytest` and `pytest-asyncio` are installed, but the
  repository has no test suite yet.
- **Frontend documentation** — the Expo app exists; its docs are pending.

> [!WARNING]
> The API has no authentication yet. Do not expose it publicly in this state.

<a name="architecture"></a>

## 🏗️ Architecture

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
- **Repositories** (`app/repositories/`) contain the queries.
- **Models** (`app/models/`) are SQLAlchemy ORM entities.
- **Schemas** (`app/schemas/`) are Pydantic request/response models.
- **Core** (`app/core/`) holds settings and domain exceptions.
- **DB** (`app/db/`) holds the async engine, session factory and declarative base.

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
│   │   ├── agents/             # Placeholder (empty)
│   │   ├── core/               # Settings and domain exceptions
│   │   ├── db/                 # Engine, session factory, declarative base
│   │   ├── integrations/       # Placeholder (empty)
│   │   ├── models/             # SQLAlchemy models
│   │   ├── repositories/       # Data access
│   │   ├── schemas/            # Pydantic schemas
│   │   └── services/           # Business logic
│   ├── migrations/
│   │   ├── env.py
│   │   └── versions/           # Alembic revisions
│   └── tests/                  # Empty (no test suite yet)
└── frontend/                   # Expo app (documented later)
```

### Technology stack

| Layer | Technology |
| --- | --- |
| Runtime | Python 3.12, FastAPI, Uvicorn |
| Data | PostgreSQL 17, SQLAlchemy 2 (async), `asyncpg`, Alembic |
| Configuration | Pydantic Settings |
| AI (scaffolded) | OpenAI SDK, LangGraph |
| Packaging | [uv](https://docs.astral.sh/uv/) (`uv.lock`) |
| Containers | Docker, Docker Compose |
| Quality | Ruff; pytest + pytest-asyncio (dev) |

Exact dependency constraints are in [`backend/pyproject.toml`](backend/pyproject.toml).

<a name="installation"></a>

## 🚀 Installation

This is the fastest way to run the project: Docker Compose starts the backend and
PostgreSQL together. Unless a step says otherwise, **all commands in this section run
from the repository root** (the directory containing `compose.yaml`).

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

# Reserved for the planned AI agent (unused by the current code)
OPENAI_API_KEY=
```

Notes:

- **`POSTGRES_PASSWORD_URLENCODED` is required by [`compose.yaml`](compose.yaml)**
  but is **not** defined in [`.env.example`](.env.example) yet. Add it manually.
- It must be the **URL-encoded** form of `POSTGRES_PASSWORD`, because Compose embeds
  it in a `postgresql+asyncpg://` URL. Characters such as `@`, `:`, `/`, `#` and `%`
  must be encoded (for example, `@` becomes `%40`). A plain alphanumeric password is
  identical in both variables.
- `.env.example` currently defines `ENVIRONMENT` and `OPENAI_API_KEY` twice. Remove
  the duplicates; the last value wins.
- `DATABASE_URL` can stay empty for this workflow: Compose builds it for the backend
  container from the PostgreSQL variables.

### 4. Start the stack

```bash
docker compose up -d --build
```

This starts:

| Service | Host address |
| --- | --- |
| `backend` | <http://localhost:8000> |
| `postgres` | `localhost:5433` |
| `pgadmin` (optional profile) | <http://localhost:5050> |

The backend waits for PostgreSQL to become healthy before starting.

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

`pytest` and `pytest-asyncio` are installed as dev dependencies, but there is no test
suite in the repository yet.

<a name="api-reference"></a>

## 📡 API Reference

All routes are prefixed with `/api/v1` (the `API_V1_PREFIX` setting). Paths in the
tables below are relative to that prefix. Interactive documentation is generated by
the running application: [Swagger UI](http://localhost:8000/docs) ·
[ReDoc](http://localhost:8000/redoc) · [OpenAPI schema](http://localhost:8000/openapi.json).

- All path parameters (such as `{product_id}`) are **UUIDs**.
- List endpoints accept `skip` (default `0`) and `limit` (default `20`, max `100`)
  where noted.
- Request and response bodies are defined in [`backend/app/schemas/`](backend/app/schemas/)
  and shown in Swagger UI.
- There is **no authentication** on any endpoint yet.

| Resource | Endpoints | Notes |
| --- | --- | --- |
| Health | `GET /health` | Returns `{"status":"healthy","service":"AI Shopping Assistant API"}` |
| Products | `POST /products/`<br>`GET /products/`<br>`GET /products/{product_id}`<br>`PATCH /products/{product_id}`<br>`DELETE /products/{product_id}` | List supports `skip` / `limit` |
| Retailers | `POST /retailers/`<br>`GET /retailers/`<br>`GET /retailers/{retailer_id}`<br>`PATCH /retailers/{retailer_id}`<br>`DELETE /retailers/{retailer_id}` | List supports `skip` / `limit` |
| Listings | `POST /listings/`<br>`GET /listings/`<br>`GET /listings/search?q=`<br>`GET /listings/product/{product_id}`<br>`GET /listings/{listing_id}`<br>`PATCH /listings/{listing_id}`<br>`DELETE /listings/{listing_id}` | List supports `skip` / `limit`; search requires `q` and accepts `limit` |
| Users | `POST /users/`<br>`GET /users/{user_id}`<br>`PATCH /users/{user_id}`<br>`DELETE /users/{user_id}` | `POST` is registered but raises `NotImplementedError` (registration disabled) |
| Shopping sessions | `POST /shopping-sessions/`<br>`GET /shopping-sessions/`<br>`GET /shopping-sessions/{session_id}`<br>`PATCH /shopping-sessions/{session_id}/status`<br>`DELETE /shopping-sessions/{session_id}` | `user_id` query parameter required; list also supports `skip` / `limit`; status update requires `new_status` |
| Wishlist | `GET /wishlist/`<br>`POST /wishlist/`<br>`DELETE /wishlist/{item_id}` | `user_id` query parameter required |
| Shipping profiles | `GET /shipping-profiles/`<br>`GET /shipping-profiles/default`<br>`POST /shipping-profiles/`<br>`PATCH /shipping-profiles/{profile_id}`<br>`PATCH /shipping-profiles/{profile_id}/default`<br>`DELETE /shipping-profiles/{profile_id}` | `user_id` query parameter required |
| Price history | `POST /price-history/`<br>`GET /price-history/listing/{listing_id}`<br>`GET /price-history/{history_id}`<br>`DELETE /price-history/{history_id}` | |
| Search results | `POST /search-results/`<br>`GET /search-results/session/{session_id}`<br>`GET /search-results/{result_id}`<br>`DELETE /search-results/{result_id}` | |
| Agent runs | `POST /agent-runs/`<br>`GET /agent-runs/session/{session_id}`<br>`GET /agent-runs/{run_id}`<br>`PATCH /agent-runs/{run_id}/execution`<br>`DELETE /agent-runs/{run_id}` | Stores run records; agent execution itself is not implemented |

Example:

```bash
curl http://localhost:8000/api/v1/health
```

<a name="database"></a>

## 🗄️ Database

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
| Backend | `backend:8000` | `localhost:8000` |
| pgAdmin | `pgadmin:80` | `localhost:5050` |

### Docker networking and PostgreSQL connectivity

The backend container connects to `postgres:5432`, **not** `localhost:5432`. Inside
a container, `localhost` refers to that same container, where no database runs.
`postgres` is the Compose service name, resolved by Docker's internal DNS on the
shared `shopping-network`. `localhost:5433` is only for clients running on your host
machine (for example, a locally started Uvicorn or `psql`).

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
| `ENVIRONMENT` | Backend | Environment name; `development` enables SQL echo logging |
| `API_V1_PREFIX` | Backend | Base path for API routes (default `/api/v1`) |
| `OPENAI_API_KEY` | Reserved | OpenAI key for planned agent features; unused by current code |
| `DATABASE_URL` | Backend | SQLAlchemy async database URL. **Required** (no default). Compose builds it for the container; set it for local development |
| `POSTGRES_USER` | Compose / PostgreSQL | PostgreSQL username (default `shopping_user`) |
| `POSTGRES_PASSWORD` | Compose / PostgreSQL | PostgreSQL password |
| `POSTGRES_PASSWORD_URLENCODED` | Compose | URL-encoded password embedded in `DATABASE_URL`; **required, not in `.env.example`** |
| `POSTGRES_DB` | Compose / PostgreSQL | Database name (default `shopping_assistant`) |
| `PGADMIN_EMAIL` | Compose | pgAdmin login email |
| `PGADMIN_PASSWORD` | Compose | pgAdmin login password |

Important details:

- `DATABASE_URL` has no default in `Settings`
  ([`backend/app/core/config.py`](backend/app/core/config.py)); the app fails to start
  without it.
- `POSTGRES_PASSWORD_URLENCODED` must match the URL-encoded form of
  `POSTGRES_PASSWORD`.
- Compose interpolates the whole file before applying profiles, so `PGADMIN_EMAIL`
  and `PGADMIN_PASSWORD` are required by any `docker compose` command, even when
  pgAdmin is not started.
- `.env` is git-ignored. Never commit real credentials.

<a name="docker-commands"></a>

## 🐳 Docker Commands

Run from the repository root.

```bash
# Build and start the backend and PostgreSQL in the background
docker compose up -d --build

# Show container status
docker compose ps

# Follow backend logs
docker compose logs -f backend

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
Inspect the current state:

```bash
docker compose exec backend alembic current
```

During early development, an incompatible local volume can be reset with
`docker compose down -v` followed by `docker compose up -d --build` (this destroys
data).

**Dependencies changed but the container still runs old code**
Rebuild: `docker compose up -d --build backend`.

**Duplicate keys in `.env`**
`.env.example` currently defines `ENVIRONMENT` and `OPENAI_API_KEY` twice. Remove
the duplicates to avoid confusion (the last value wins).

**pgAdmin cannot reach the database**
From inside the Docker network, use host `postgres` and port `5432`. From your host
machine, use `localhost:5433`.

---

## License

No license has been declared at the repository root yet.
