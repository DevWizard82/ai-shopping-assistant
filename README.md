# AI Shopping Assistant

An intelligent shopping assistant for the Moroccan market, built as a FastAPI
backend with a PostgreSQL database. This README covers the backend and its
infrastructure. The frontend (an Expo application under `frontend/`) is
documented separately.

---

## Implementation status

The backend is in early development (`0.1.0`). Everything below describes what
exists in the repository today.

| Area | Status |
| --- | --- |
| REST API for products, retailers, listings, users, shopping sessions, wishlist, shipping profiles, price history, search results and agent-run records | Implemented |
| PostgreSQL schema and Alembic migrations | Implemented (one initial migration) |
| Health check endpoint | Implemented |
| Docker Compose stack (backend + PostgreSQL + optional pgAdmin) | Implemented |
| Authentication and authorization | **Not implemented** — user registration is disabled |
| AI agent execution (LangGraph / OpenAI) | **Scaffolded only** — dependencies and data models exist, but no agent logic is implemented |
| Frontend | Exists under `frontend/`, documented later |

> The API has no authentication yet. Do not expose it publicly in this state.

---

## Technology stack

**Runtime**
- Python 3.12
- FastAPI + Uvicorn
- SQLAlchemy 2 (async) with `asyncpg`
- Alembic for database migrations
- Pydantic Settings for configuration
- OpenAI SDK and LangGraph (installed for planned agent features)

**Database**
- PostgreSQL 17

**Tooling**
- [uv](https://docs.astral.sh/uv/) for dependency management
- Docker and Docker Compose
- Ruff (linting), pytest and pytest-asyncio (dev dependencies)

See [`backend/pyproject.toml`](backend/pyproject.toml) for exact dependency
constraints.

---

## Architecture

The backend follows a layered structure:

```
Request → API route → Service → Repository → SQLAlchemy model → PostgreSQL
```

- **Routes** (`app/api/routes/`) validate input and define the HTTP contract.
- **Services** (`app/services/`) hold business logic.
- **Repositories** (`app/repositories/`) contain database access.
- **Models** (`app/models/`) are SQLAlchemy ORM entities.
- **Schemas** (`app/schemas/`) are Pydantic request/response models.
- **Core** (`app/core/`) holds configuration and domain exceptions.

### Repository structure

```
ai-shopping-assistant/
├── compose.yaml              # Docker Compose stack (run from the repo root)
├── .env.example              # Template for environment variables
├── README.md
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── .python-version
│   ├── alembic.ini
│   ├── app/
│   │   ├── main.py           # FastAPI application and router registration
│   │   ├── api/
│   │   │   ├── dependencies.py
│   │   │   ├── exception_handlers.py
│   │   │   └── routes/       # One module per resource
│   │   ├── core/            # Settings and exceptions
│   │   ├── db/              # Engine, session factory, declarative base
│   │   ├── models/          # SQLAlchemy models
│   │   ├── repositories/    # Data access
│   │   ├── schemas/         # Pydantic schemas
│   │   ├── services/        # Business logic
│   │   └── agents/          # Placeholder for agent logic (empty)
│   └── migrations/
│       ├── env.py
│       └── versions/        # Alembic revisions
└── frontend/                # Expo app (out of scope here)
```

---

## Prerequisites

For the Docker workflow:
- [Git](https://git-scm.com/)
- [Docker](https://docs.docker.com/get-docker/)
- Docker Compose v2 (`docker compose`, bundled with modern Docker)

For local development without Docker:
- Python 3.12
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- A running PostgreSQL 17 instance

---

## Installation with Docker

All commands in this section run from the **repository root** (the directory
containing `compose.yaml`).

### 1. Clone the repository

```bash
git clone https://github.com/DevWizard82/ai-shopping-assistant.git
cd ai-shopping-assistant
```

### 2. Create the environment file

```bash
cp .env.example .env
```

### 3. Configure environment variables

Edit `.env`. At minimum, set a strong PostgreSQL password and its URL-encoded
form:

```dotenv
POSTGRES_USER=shopping_user
POSTGRES_PASSWORD=change_me_to_a_strong_password
POSTGRES_PASSWORD_URLENCODED=change_me_to_a_strong_password
POSTGRES_DB=shopping_assistant

PGADMIN_EMAIL=admin@example.com
PGADMIN_PASSWORD=change_me_to_a_strong_password
```

`POSTGRES_PASSWORD_URLENCODED` must be the URL-encoded version of
`POSTGRES_PASSWORD`, because it is embedded in a `postgresql+asyncpg://` URL. If
the password contains characters such as `@`, `:`, `/`, `#` or `%`, encode it
(for example: `@` becomes `%40`). Plain alphanumeric passwords are identical in
both variables.

> **Note:** `POSTGRES_PASSWORD_URLENCODED` is required by `compose.yaml` but is
> not listed in `.env.example`. Add it manually.

See the [environment variable reference](#environment-variables) for all
variables.

### 4. Start the backend and PostgreSQL

```bash
docker compose up -d --build
```

This builds the backend image and starts:
- `backend` on port `8000`
- `postgres` on host port `5433` (container port `5432`)

The backend waits until PostgreSQL is healthy before starting.

### 5. Automatic database migrations

The backend container runs Alembic before starting the API:

```yaml
command: >
  sh -c "alembic upgrade head &&
         uvicorn app.main:app --host 0.0.0.0 --port 8000"
```

On every container start, `alembic upgrade head` applies any pending migrations,
then Uvicorn starts. You do not need to run migrations manually for a normal
Docker start.

### 6. Verify the API

- Base URL: <http://localhost:8000> (there is no route at `/` itself)
- Health check: <http://localhost:8000/api/v1/health>

```bash
curl http://localhost:8000/api/v1/health
# {"status":"healthy","service":"AI Shopping Assistant API"}
```

- Swagger UI: <http://localhost:8000/docs>
- ReDoc: <http://localhost:8000/redoc>

### 7. Optional: start pgAdmin

pgAdmin runs under the `tools` Compose profile:

```bash
docker compose --profile tools up -d pgadmin
```

Open <http://localhost:5050> and log in with `PGADMIN_EMAIL` /
`PGADMIN_PASSWORD`. To connect to the database from pgAdmin, use host
`postgres`, port `5432`, and the credentials from your `.env` (pgAdmin runs in
the same Docker network as PostgreSQL).

---

## Local development without Docker

These commands run from the **`backend/`** directory.

```bash
cd backend
```

### 1. Install Python 3.12 and uv

Install Python 3.12 (the version pinned in `.python-version`), then install uv:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. Synchronize dependencies

```bash
uv sync
```

This creates `.venv/` and installs runtime and dev dependencies from
`pyproject.toml` / `uv.lock`.

### 3. Configure the environment

The settings object reads `.env` from the **current working directory**, so when
running from `backend/`, create `backend/.env`:

```bash
cp ../.env.example .env
```

Set `DATABASE_URL` to point at your local PostgreSQL. If PostgreSQL is running
via the root `compose.yaml`, it is exposed on the host at port `5433`:

```dotenv
DATABASE_URL=postgresql+asyncpg://shopping_user:change_me_to_a_strong_password@localhost:5433/shopping_assistant
```

If you use a URL-unsafe password here, URL-encode it in `DATABASE_URL` as well.

### 4. Apply migrations

```bash
uv run alembic upgrade head
```

### 5. Run the API

```bash
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The API is available at <http://localhost:8000>, with docs at `/docs`.

### 6. Lint

```bash
uv run ruff check .
```

> Test tooling (`pytest`, `pytest-asyncio`) is installed as a dev dependency, but
> the repository does not contain a test suite yet.

---

## API

All routes are prefixed with `/api/v1`. Interactive documentation is generated
from the running application:
[Swagger UI](http://localhost:8000/docs) · [ReDoc](http://localhost:8000/redoc) ·
[OpenAPI schema](http://localhost:8000/openapi.json).

| Resource | Method and path | Notes |
| --- | --- | --- |
| Health | `GET /health` | Returns service status |
| Products | `POST /products/` · `GET /products/` · `GET /products/{product_id}` · `PATCH /products/{product_id}` · `DELETE /products/{product_id}` | |
| Retailers | `POST /retailers/` · `GET /retailers/` · `GET /retailers/{retailer_id}` · `PATCH /retailers/{retailer_id}` · `DELETE /retailers/{retailer_id}` | |
| Listings | `POST /listings/` · `GET /listings/` · `GET /listings/search?q=` · `GET /listings/product/{product_id}` · `GET /listings/{listing_id}` · `PATCH /listings/{listing_id}` · `DELETE /listings/{listing_id}` | List endpoints support `skip` / `limit` |
| Users | `POST /users/` · `GET /users/{user_id}` · `PATCH /users/{user_id}` · `DELETE /users/{user_id}` | `POST` is not enabled yet (registration is disabled) |
| Shopping sessions | `POST /shopping-sessions/` · `GET /shopping-sessions/` · `GET /shopping-sessions/{session_id}` · `PATCH /shopping-sessions/{session_id}/status` · `DELETE /shopping-sessions/{session_id}` | Requires a `user_id` query parameter |
| Wishlist | `GET /wishlist/` · `POST /wishlist/` · `DELETE /wishlist/{item_id}` | Requires a `user_id` query parameter |
| Shipping profiles | `GET /shipping-profiles/` · `GET /shipping-profiles/default` · `POST /shipping-profiles/` · `PATCH /shipping-profiles/{profile_id}` · `PATCH /shipping-profiles/{profile_id}/default` · `DELETE /shipping-profiles/{profile_id}` | Requires a `user_id` query parameter |
| Price history | `POST /price-history/` · `GET /price-history/listing/{listing_id}` · `GET /price-history/{history_id}` · `DELETE /price-history/{history_id}` | |
| Search results | `POST /search-results/` · `GET /search-results/session/{session_id}` · `GET /search-results/{result_id}` · `DELETE /search-results/{result_id}` | |
| Agent runs | `POST /agent-runs/` · `GET /agent-runs/session/{session_id}` · `GET /agent-runs/{run_id}` · `PATCH /agent-runs/{run_id}/execution` · `DELETE /agent-runs/{run_id}` | Stores run records; agent execution itself is not implemented |

Path parameters (such as `{product_id}`) are UUIDs. There is no authentication
on any endpoint yet.

---

## Database

- Engine: PostgreSQL 17, accessed asynchronously with SQLAlchemy and `asyncpg`.
- Schema management: Alembic, configured in `backend/alembic.ini`; the URL is
  taken from `DATABASE_URL` in `backend/migrations/env.py`.
- Tables created by the initial migration: `users`, `retailers`, `products`,
  `product_listings`, `price_history`, `shopping_sessions`, `search_results`,
  `wishlist_items`, `shipping_profiles`, `agent_runs`.

### Ports

| Service | Inside Docker | On the host |
| --- | --- | --- |
| PostgreSQL | `postgres:5432` | `localhost:5433` |
| Backend | `backend:8000` | `localhost:8000` |
| pgAdmin | `pgadmin:80` | `localhost:5050` |

The backend container connects to `postgres:5432`, **not** `localhost:5432`.
Inside a container, `localhost` refers to that same container, where no
database is running. `postgres` is the Compose service name, resolved by Docker's
internal DNS on the shared `shopping-network`. `localhost:5433` is only for
clients running on your host machine.

### Common Alembic commands

Run from `backend/` (local) or through the container:

```bash
# Docker
docker compose exec backend alembic current
docker compose exec backend alembic upgrade head
docker compose exec backend alembic revision --autogenerate -m "describe change"

# Local
uv run alembic current
uv run alembic upgrade head
```

### Connecting directly to PostgreSQL

```bash
docker compose exec postgres psql -U shopping_user -d shopping_assistant
```

---

## Environment variables

Based on [`.env.example`](.env.example). Values are read by the Docker Compose
stack and by the backend's Pydantic settings.

| Variable | Purpose |
| --- | --- |
| `APP_NAME` | Application title shown in the API docs |
| `APP_VERSION` | Application version |
| `ENVIRONMENT` | Environment name (`development` enables SQL echo logging) |
| `API_V1_PREFIX` | Base path for API routes (default `/api/v1`) |
| `OPENAI_API_KEY` | OpenAI key, reserved for agent features (not used by current code) |
| `DATABASE_URL` | SQLAlchemy async database URL. Set for local development; Docker Compose builds it from the PostgreSQL variables |
| `POSTGRES_USER` | PostgreSQL username |
| `POSTGRES_PASSWORD` | PostgreSQL password |
| `POSTGRES_PASSWORD_URLENCODED` | URL-encoded form of the password, used in `DATABASE_URL` by `compose.yaml` (not present in `.env.example`) |
| `POSTGRES_DB` | PostgreSQL database name |
| `PGADMIN_EMAIL` | pgAdmin login email |
| `PGADMIN_PASSWORD` | pgAdmin login password |

`DATABASE_URL` is required by the backend settings; Docker Compose supplies it
to the backend container automatically.

> `.env` is git-ignored. Never commit real credentials.

---

## Useful Docker commands

Run from the repository root.

```bash
# Build and start everything in the background
docker compose up -d --build

# Show container status
docker compose ps

# Follow backend logs
docker compose logs -f backend

# Follow all logs
docker compose logs -f

# Restart the backend
docker compose restart backend

# Rebuild the backend image after code or dependency changes
docker compose up -d --build backend

# Open a shell in the backend container
docker compose exec backend sh

# Run a command in the backend container (e.g. Alembic)
docker compose exec backend alembic current

# Start pgAdmin as well
docker compose --profile tools up -d pgadmin

# Stop containers (data is preserved)
docker compose down

# Stop containers and DELETE the database volume
docker compose down -v
```

---

## Data persistence

PostgreSQL data lives in the named Docker volume `postgres_data`; pgAdmin data
lives in `pgadmin_data`. They survive container restarts and
`docker compose down`.

```bash
# List volumes
docker volume ls | grep ai-shopping-assistant

# Inspect the database volume
docker volume inspect ai-shopping-assistant_postgres_data
```

⚠️ `docker compose down -v` deletes these volumes and all database data.

---

## Troubleshooting

**`Set POSTGRES_PASSWORD_URLENCODED in root .env`**
`compose.yaml` requires this variable. Add it to `.env` as the URL-encoded form
of `POSTGRES_PASSWORD`.

**`Set POSTGRES_PASSWORD in root .env`**
Copy `.env.example` to `.env` and set a password.

**Backend exits with a database connection error**
- Ensure `postgres` is healthy: `docker compose ps`.
- Inside Docker the host must be `postgres`, port `5432` — not `localhost`.
- Check that `POSTGRES_PASSWORD_URLENCODED` matches `POSTGRES_PASSWORD`.
- Read the logs: `docker compose logs backend`.

**`DATABASE_URL` validation error when running locally**
Create `backend/.env` (settings read `.env` from the working directory) and set
`DATABASE_URL`, or export it in your shell before starting Uvicorn.

**Port already in use (`8000`, `5433` or `5050`)**
Stop the conflicting service or change the host-side port mapping in
`compose.yaml`.

**Migration errors after changing the schema**
Inspect state with `docker compose exec backend alembic current`. If the local
volume holds an incompatible schema during early development, you can reset it
with `docker compose down -v` followed by `docker compose up -d --build`
(destroys data).

**Dependencies changed but the container still runs old code**
Rebuild: `docker compose up -d --build backend`.

**Duplicate keys in `.env`**
`.env.example` currently defines `ENVIRONMENT` and `OPENAI_API_KEY` twice.
Remove the duplicates to avoid confusion (the last value wins).

---

## License

No license has been declared at the repository root yet.
