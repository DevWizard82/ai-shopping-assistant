# Database

Status: **Implemented**. PostgreSQL 17 is the persistent source of truth;
SQLAlchemy 2 (async, `asyncpg`) maps the schema and Alembic manages it.

- [Complete ERD](#complete-erd)
- [Relationships](#relationships)
- [Table reference](#table-reference)
- [Design and consistency](#design-and-consistency)
- [Verification](#verification)

The authoritative definitions are
[`backend/app/models/__init__.py`](../../backend/app/models/__init__.py) and the
Alembic revisions under [`backend/migrations/versions/`](../../backend/migrations/versions/).

---

## Complete ERD

All 10 ORM entities are shown. `alembic_version` is managed by Alembic and is not
an application model, so it is omitted. Types are PostgreSQL types; comments
carry lengths, nullability, defaults and key details.

```mermaid
erDiagram
    USERS {
        uuid id PK
        varchar email UK "255, not null, unique index"
        varchar hashed_password "255, nullable"
        varchar full_name "150, nullable"
        boolean is_active "not null, ORM default true"
        timestamptz created_at "not null, server default now()"
        timestamptz updated_at "not null, server default now()"
    }

    RETAILERS {
        uuid id PK
        varchar name UK "150, not null"
        varchar website_url "500, nullable"
        varchar country_code "2, nullable"
        boolean is_active "not null, ORM default true"
        timestamptz created_at "not null, server default now()"
        timestamptz updated_at "not null, server default now()"
    }

    PRODUCTS {
        uuid id PK
        varchar name "300, not null"
        varchar brand "150, nullable"
        varchar model_number "150, nullable"
        varchar category "150, nullable"
        text description "nullable"
        json attributes "not null, ORM default dict"
        timestamptz created_at "not null, server default now()"
        timestamptz updated_at "not null, server default now()"
    }

    PRODUCT_LISTINGS {
        uuid id PK
        uuid product_id FK "not null, index"
        uuid retailer_id FK "not null, index"
        varchar external_id "255, nullable"
        varchar title "500, not null"
        varchar url "1000, not null"
        numeric price "12,2, not null"
        varchar currency "3, not null, ORM default MAD"
        varchar seller_name "200, nullable"
        varchar availability "50, not null, ORM default unknown"
        varchar condition "50, not null, ORM default new"
        timestamptz last_checked_at "nullable"
        timestamptz created_at "not null, server default now()"
        timestamptz updated_at "not null, server default now()"
    }

    PRICE_HISTORY {
        uuid id PK
        uuid listing_id FK "not null, index"
        numeric price "12,2, not null"
        varchar currency "3, not null"
        timestamptz recorded_at "not null, server default now(), index"
    }

    SHOPPING_SESSIONS {
        uuid id PK
        uuid user_id FK "nullable, index"
        text query "not null"
        numeric budget_min "12,2, nullable"
        numeric budget_max "12,2, nullable"
        varchar currency "3, not null, ORM default MAD"
        json preferences "not null, ORM default dict"
        varchar status "50, not null, ORM default pending"
        timestamptz created_at "not null, server default now()"
        timestamptz updated_at "not null, server default now()"
    }

    SEARCH_RESULTS {
        uuid id PK
        uuid session_id FK "not null, index"
        uuid listing_id FK "nullable, index"
        integer rank "nullable"
        float relevance_score "nullable"
        text notes "nullable"
        numeric captured_price "12,2, nullable"
        varchar captured_currency "3, nullable"
    }

    WISHLIST_ITEMS {
        uuid id PK
        uuid user_id FK "not null, index"
        uuid product_id FK "not null, index"
        timestamptz created_at "not null, server default now()"
        timestamptz updated_at "not null, server default now()"
    }

    SHIPPING_PROFILES {
        uuid id PK
        uuid user_id FK "not null, index"
        varchar country_code "2, not null, ORM default MA"
        varchar city "150, not null"
        varchar postal_code "20, nullable"
        varchar preferred_currency "3, not null, ORM default MAD"
        boolean is_default "not null, ORM default false"
        timestamptz created_at "not null, server default now()"
        timestamptz updated_at "not null, server default now()"
    }

    AGENT_RUNS {
        uuid id PK
        uuid session_id FK "nullable, index"
        varchar agent_name "100, not null"
        varchar status "50, not null, ORM default pending"
        json input_data "not null, ORM default dict"
        json output_data "nullable"
        text error_message "nullable"
        varchar model_name "100, nullable"
        integer prompt_tokens "nullable"
        integer completion_tokens "nullable"
        timestamptz started_at "nullable"
        timestamptz finished_at "nullable"
    }

    USERS |o--o{ SHOPPING_SESSIONS : "user_id ON DELETE SET NULL"
    USERS ||--o{ WISHLIST_ITEMS : "user_id ON DELETE CASCADE"
    USERS ||--o{ SHIPPING_PROFILES : "user_id ON DELETE CASCADE"
    RETAILERS ||--o{ PRODUCT_LISTINGS : "retailer_id ON DELETE RESTRICT"
    PRODUCTS ||--o{ PRODUCT_LISTINGS : "product_id ON DELETE RESTRICT"
    PRODUCTS ||--o{ WISHLIST_ITEMS : "product_id ON DELETE CASCADE"
    PRODUCT_LISTINGS ||--o{ PRICE_HISTORY : "listing_id ON DELETE CASCADE"
    PRODUCT_LISTINGS |o--o{ SEARCH_RESULTS : "listing_id ON DELETE SET NULL"
    SHOPPING_SESSIONS ||--o{ SEARCH_RESULTS : "session_id ON DELETE CASCADE"
    SHOPPING_SESSIONS ||--o{ AGENT_RUNS : "session_id ON DELETE CASCADE"
```

There are **no one-to-one relationships** and no association table without a
payload. `wishlist_items` is the closest to a many-to-many join between users and
products, but it has its own id and timestamps. `search_results` joins sessions and
listings with ranking payload.

---

## Relationships

| Parent | Child | FK column | Nullable | `ON DELETE` | ORM cascade | Cardinality |
| --- | --- | --- | --- | --- | --- | --- |
| `users` | `shopping_sessions` | `user_id` | yes | `SET NULL` | delete-orphan | one user → many sessions; a session may have no user |
| `users` | `wishlist_items` | `user_id` | no | `CASCADE` | delete-orphan | one user → many wishlist items |
| `users` | `shipping_profiles` | `user_id` | no | `CASCADE` | delete-orphan | one user → many profiles |
| `retailers` | `product_listings` | `retailer_id` | no | `RESTRICT` | none | one retailer → many listings |
| `products` | `product_listings` | `product_id` | no | `RESTRICT` | none | one product → many listings |
| `products` | `wishlist_items` | `product_id` | no | `CASCADE` | none | one product → many wishlist items |
| `product_listings` | `price_history` | `listing_id` | no | `CASCADE` | delete-orphan | one listing → many price points |
| `product_listings` | `search_results` | `listing_id` | yes | `SET NULL` | none | one listing → many results; a result may have no listing |
| `shopping_sessions` | `search_results` | `session_id` | no | `CASCADE` | delete-orphan | one session → many results |
| `shopping_sessions` | `agent_runs` | `session_id` | yes | `CASCADE` | delete-orphan | one session → many runs; a run may have no session |

`RESTRICT` means a product or retailer with listings cannot be deleted through
the database; the API surfaces this as a conflict where the service translates
`IntegrityError`. Note that the `agent_runs` ORM cascade applies when a session is
deleted through the ORM; the database also has `ON DELETE CASCADE`.

**ORM cascade vs database action:** deleting a user through the API deletes their
shopping sessions too, because `User.shopping_sessions` is configured with
`cascade="all, delete-orphan"`. The database's `ON DELETE SET NULL` would only
apply to a delete that bypasses the ORM (for example raw SQL). In turn, deleting a
session deletes its search results and agent runs.

---

## Table reference

### `users`

Purpose: account and authentication record.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `email` | varchar(255) | no | — | Unique index `ix_users_email` |
| `hashed_password` | varchar(255) | yes | — | Argon2id hash; nullable for accounts without a password |
| `full_name` | varchar(150) | yes | — | |
| `is_active` | boolean | no | ORM `true` | Inactive users cannot authenticate |
| `created_at` | timestamptz | no | `now()` | |
| `updated_at` | timestamptz | no | `now()` | ORM `onupdate=now()` |

Relationships: has many shopping sessions, wishlist items, shipping profiles.
Indexes: PK, unique email index. Notes: email case-insensitive uniqueness is
enforced by application lookups, not a functional unique index.

### `retailers`

Purpose: a merchant or marketplace.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `name` | varchar(150) | no | — | Unique |
| `website_url` | varchar(500) | yes | — | |
| `country_code` | varchar(2) | yes | — | Free-form 2-letter code; no check constraint |
| `is_active` | boolean | no | ORM `true` | List endpoints filter on it |
| `created_at` / `updated_at` | timestamptz | no | `now()` | |

Relationships: has many product listings. Indexes: PK, unique name.

### `products`

Purpose: canonical product record; listings point at it.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `name` | varchar(300) | no | — | |
| `brand` | varchar(150) | yes | — | Free text |
| `model_number` | varchar(150) | yes | — | Free text; no normalization |
| `category` | varchar(150) | yes | — | Free text |
| `description` | text | yes | — | |
| `attributes` | json | no | ORM `{}` | Schemaless; no index or documented shape |
| `created_at` / `updated_at` | timestamptz | no | `now()` | |

Relationships: has many listings and wishlist items. Indexes: PK only. There is
no GTIN/EAN column and no full-text index.

### `product_listings`

Purpose: one offer of a product at a retailer, with its price and currency.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `product_id` | uuid | no | — | FK → `products.id`, `RESTRICT`, indexed |
| `retailer_id` | uuid | no | — | FK → `retailers.id`, `RESTRICT`, indexed |
| `external_id` | varchar(255) | yes | — | Retailer's own id |
| `title` | varchar(500) | no | — | Retailer title; may differ from product name |
| `url` | varchar(1000) | no | — | |
| `price` | numeric(12,2) | no | — | Original currency |
| `currency` | varchar(3) | no | ORM `MAD` | Free-form 3-letter code |
| `seller_name` | varchar(200) | yes | — | |
| `availability` | varchar(50) | no | ORM `unknown` | Free-form status |
| `condition` | varchar(50) | no | ORM `new` | Free-form condition |
| `last_checked_at` | timestamptz | yes | — | Not updated automatically by price recording |
| `created_at` / `updated_at` | timestamptz | no | `now()` | |

Constraints: `uq_listing_retailer_external_id` on (`retailer_id`, `external_id`).
Because `external_id` is nullable and PostgreSQL treats NULLs as distinct, a
retailer can have several listings with a NULL external id.
Relationships: belongs to product and retailer; has many price history rows and
search results. Indexes: PK, `product_id`, `retailer_id`, the unique pair.

### `price_history`

Purpose: append-only observed price points per listing.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `listing_id` | uuid | no | — | FK → `product_listings.id`, `CASCADE`, indexed |
| `price` | numeric(12,2) | no | — | |
| `currency` | varchar(3) | no | — | No FK or check |
| `recorded_at` | timestamptz | no | `now()` | Indexed for range queries |

No timestamps beyond `recorded_at`. Relationships: belongs to a listing. Indexes:
PK, `listing_id`, `recorded_at`. Recording a price does not update
`product_listings.price` or `last_checked_at`.

### `shopping_sessions`

Purpose: one user's shopping intent, budget and preferences.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `user_id` | uuid | yes | — | FK → `users.id`, `SET NULL`, indexed |
| `query` | text | no | — | Free text |
| `budget_min` / `budget_max` | numeric(12,2) | yes | — | Validated in the Pydantic schema (`min <= max`) |
| `currency` | varchar(3) | no | ORM `MAD` | |
| `preferences` | json | no | ORM `{}` | Schemaless |
| `status` | varchar(50) | no | ORM `pending` | Free-form; no enum or check |
| `created_at` / `updated_at` | timestamptz | no | `now()` | |

Relationships: optional user; has many search results and agent runs. Indexes: PK,
`user_id`.

### `search_results`

Purpose: a ranked offer captured for a shopping session.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `session_id` | uuid | no | — | FK → `shopping_sessions.id`, `CASCADE`, indexed |
| `listing_id` | uuid | yes | — | FK → `product_listings.id`, `SET NULL`, indexed |
| `rank` | integer | yes | — | |
| `relevance_score` | float | yes | — | 0..1 validated by the schema |
| `notes` | text | yes | — | |
| `captured_price` | numeric(12,2) | yes | — | Snapshot at capture time |
| `captured_currency` | varchar(3) | yes | — | Snapshot at capture time |

Constraint: `uq_search_result_session_listing` on (`session_id`, `listing_id`).
Since `listing_id` is nullable, multiple listing-less rows per session are
allowed. No timestamps. Relationships: belongs to a session and optionally a
listing. Indexes: PK, `session_id`, `listing_id`.

### `wishlist_items`

Purpose: a user's saved product; association table with payload.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `user_id` | uuid | no | — | FK → `users.id`, `CASCADE`, indexed |
| `product_id` | uuid | no | — | FK → `products.id`, `CASCADE`, indexed |
| `created_at` / `updated_at` | timestamptz | no | `now()` | Added by revision `b1f4c7a29d10` |

Constraint: `uq_wishlist_user_product` on (`user_id`, `product_id`). Indexes: PK,
both FKs, the unique pair.

### `shipping_profiles`

Purpose: a user's delivery address and preferred currency. It is **not** a
shipping carrier, fee or method.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `user_id` | uuid | no | — | FK → `users.id`, `CASCADE`, indexed |
| `country_code` | varchar(2) | no | ORM `MA` | |
| `city` | varchar(150) | no | — | |
| `postal_code` | varchar(20) | yes | — | |
| `preferred_currency` | varchar(3) | no | ORM `MAD` | |
| `is_default` | boolean | no | ORM `false` | Uniqueness enforced only in the service |
| `created_at` / `updated_at` | timestamptz | no | `now()` | |

Relationships: belongs to a user. Indexes: PK, `user_id`. There is no partial
unique index guaranteeing one default per user.

### `agent_runs`

Purpose: audit record of an (intended) AI agent execution.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `session_id` | uuid | yes | — | FK → `shopping_sessions.id`, `CASCADE`, indexed |
| `agent_name` | varchar(100) | no | — | |
| `status` | varchar(50) | no | ORM `pending` | Free-form |
| `input_data` | json | no | ORM `{}` | |
| `output_data` | json | yes | — | |
| `error_message` | text | yes | — | |
| `model_name` | varchar(100) | yes | — | |
| `prompt_tokens` / `completion_tokens` | integer | yes | — | |
| `started_at` / `finished_at` | timestamptz | yes | — | |

Relationships: optional session. Indexes: PK, `session_id`. The table exists but
no agent execution code writes to it automatically; it is populated through the
CRUD API only.

---

## Design and consistency

### PostgreSQL as source of truth

PostgreSQL holds all durable state. Redis is an optional, non-persistent cache
with no volume, so losing it only costs a cache miss. There is no write path that
treats Redis as authoritative.

### SQLAlchemy representation

- One module, `backend/app/models/__init__.py`, defines all entities on
  `Base` (`DeclarativeBase`), using typed `Mapped[...]` columns.
- `UUIDMixin` gives a UUID primary key with a Python-side `uuid4` default;
  `TimestampMixin` adds timezone-aware `created_at`/`updated_at` with
  `server_default=now()`.
- **Python-side defaults** (`default=True`, `default="MAD"`, `default=dict`, …)
  are applied by the ORM on insert. They are not database server defaults, so raw
  SQL inserts must supply those values. Only timestamps use `server_default`.
- Relationships use `back_populates`; delete-orphan cascades are declared where
  the parent owns the children.

### Alembic

- `backend/migrations/env.py` imports `app.models` and reads `DATABASE_URL`.
- Revisions: `af73c2d9369c` (initial 10-table schema) → `b1f4c7a29d10` (wishlist
  timestamps). Head: `b1f4c7a29d10`.
- Compose runs `alembic upgrade head` on every backend start.
- `compare_type=True` is enabled. Downgrade paths exist but are not covered by
  the test suite.

### Repository layer

Repositories take an `AsyncSession`, build `select()` statements, and `flush()`
when persisting. They never commit. Services own the unit of work: commit on
success, rollback on error.

### Redis and reads

Products, listings and retailers use a read-through cache with TTLs (60–300 s)
and post-commit prefix invalidation via `SCAN` + `UNLINK`. Other resources are not
cached. The model is eventually consistent: a crash between commit and
invalidation, or a concurrent reader repopulating a stale value, can serve stale
data until the TTL expires. See the caching section of the
[root README](../../README.md#architecture).

### Consistency decisions

- Foreign keys encode ownership and lifecycle: `CASCADE` for owned children,
  `SET NULL` for optional references, `RESTRICT` for catalogue parents that must
  not disappear under listings.
- Unique constraints protect retailer names, wishlist pairs, listing external
  ids and session/listing result pairs.
- Known gaps: nullable columns inside unique constraints, application-only
  uniqueness for `users.email` (case) and `shipping_profiles.is_default`, and
  schemaless JSON (`attributes`, `preferences`, `input_data`) with no validation
  at the database level.

---

## Verification

Checked against the ORM models and both Alembic revisions:

- 10 ORM models ↔ 10 application tables: `users`, `retailers`, `products`,
  `product_listings`, `price_history`, `shopping_sessions`, `search_results`,
  `wishlist_items`, `shipping_profiles`, `agent_runs`.
- Every FK, `ON DELETE` action, unique constraint and index in this document
  comes from the model definitions and the migrations.
- The only schema change after the initial migration is the wishlist timestamp
  pair, which matches `TimestampMixin` on `WishlistItem`.
- **No model/migration discrepancies found at head.** The distinction worth
  remembering is not a discrepancy but a design fact: ORM-side defaults are not
  present as database defaults.
