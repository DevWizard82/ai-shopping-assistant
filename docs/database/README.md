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

All 21 ORM entities are shown. `alembic_version` is managed by Alembic and is
not an application model, so it is omitted. Types are PostgreSQL types;
comments carry lengths, nullability, defaults and key details. The per-table
reference below lists every column, constraint and index.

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
        varchar role "20, not null, server default user"
    }

    PASSWORD_RESET_OTPS {
        uuid id PK
        uuid user_id FK "not null, index"
        varchar otp_hash "64, not null"
        timestamptz expires_at "not null, index"
        timestamptz used_at "nullable"
        integer attempts "not null, server default 0, CHECK >= 0"
        varchar requester_ip_hash "64, nullable, index"
        timestamptz created_at "not null, server default now()"
    }

    EXTERNAL_IDENTITIES {
        uuid id PK
        uuid user_id FK "not null, index"
        varchar provider "32, not null, CHECK not blank, UK with subject"
        varchar subject "255, not null, CHECK not blank, UK with provider"
        varchar email "255, nullable"
        boolean email_verified "not null, server default false"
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
        varchar adapter_slug "50, nullable"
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
        varchar status "20, not null, server default active"
        text normalized_name "nullable"
        varchar normalized_brand "150, nullable"
        varchar manufacturer "150, nullable"
        varchar normalization_version "20, nullable"
        bigint normalization_rules_rank "not null, default 0"
        bigint normalization_generation "not null, default 0"
        timestamptz normalized_at "nullable"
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
        varchar url_key "64, nullable"
    }

    PRICE_HISTORY {
        uuid id PK
        uuid listing_id FK "nullable, SET NULL, index"
        uuid listing_reference "not null, immutable original listing id"
        numeric price "12,2, not null"
        varchar currency "3, not null"
        timestamptz observed_at "not null, index"
        timestamptz recorded_at "not null, server default now(), index"
        varchar source_kind "30, not null"
        varchar source_reference "255, nullable"
        uuid retailer_observation_id FK "nullable, SET NULL"
        varchar availability "50, nullable"
        varchar condition "50, nullable"
        varchar observation_key UK "200, not null"
        uuid product_id "snapshot, no FK"
        uuid retailer_id "snapshot, no FK"
        varchar product_name "300, nullable"
        varchar retailer_name "150, nullable"
        varchar listing_title "500, nullable"
        varchar listing_url "1000, nullable"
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

    PRODUCT_ATTRIBUTE_EVIDENCE {
        uuid id PK
        uuid product_id FK "not null"
        varchar attribute_key "150, not null"
        uuid listing_id FK "nullable"
        varchar payload_kind "20, not null"
        varchar state "20, not null"
        varchar source_kind "30, not null"
        varchar source_field "150, not null"
        integer text_span_start "nullable"
        integer text_span_end "nullable"
        jsonb raw_text "not null"
        jsonb canonical_values "nullable"
        boolean is_complete "nullable"
        text invalid_reason "nullable"
        varchar codec_version "10, not null"
        varchar normalization_version "20, not null"
        bigint last_generation "nullable"
        varchar evidence_hash "64, not null"
        timestamptz observed_at "not null"
        timestamptz superseded_at "nullable"
    }

    PRODUCT_IDENTIFIERS {
        uuid id PK
        uuid product_id FK "not null"
        varchar scheme "20, not null"
        varchar value "64, not null"
        varchar original_value "255, not null"
        varchar role "20, nullable"
        varchar manufacturer_scope "150, nullable"
        boolean is_valid "not null"
        varchar normalization_version "20, not null"
        bigint last_generation "nullable"
        timestamptz created_at "not null"
        timestamptz updated_at "not null"
    }

    PRODUCT_IDENTIFIER_EVIDENCE {
        uuid id PK
        uuid identifier_id FK "not null"
        varchar state "20, not null"
        varchar source_kind "30, not null"
        varchar source_field "150, not null"
        uuid listing_id FK "nullable"
        integer text_span_start "nullable"
        integer text_span_end "nullable"
        text raw_text "nullable"
        varchar codec_version "10, not null"
        varchar evidence_hash "64, not null"
        bigint generation "nullable"
        timestamptz observed_at "not null"
        timestamptz superseded_at "nullable"
    }

    PRODUCT_IDENTIFIER_OBSERVATIONS {
        uuid id PK
        uuid product_id FK "not null"
        uuid listing_id FK "nullable"
        varchar scheme "20, not null"
        varchar original_value "255, not null"
        text reason "not null"
        varchar source_kind "30, not null"
        varchar source_field "150, not null"
        integer text_span_start "nullable"
        integer text_span_end "nullable"
        varchar normalization_version "20, not null"
        bigint generation "not null"
        varchar observation_hash "64, not null"
        timestamptz observed_at "not null"
    }

    RETAILER_OBSERVATIONS {
        uuid id PK
        uuid retailer_id FK "not null"
        varchar source_kind "30, not null"
        varchar source_url "1000, not null"
        varchar url_key "64, not null"
        varchar retailer_external_id "255, nullable"
        timestamptz observed_at "not null"
        timestamptz fetched_at "not null"
        timestamptz last_seen_at "not null"
        varchar status "20, not null"
        varchar content_hash "64, not null"
        jsonb raw_payload "nullable"
        integer payload_size_bytes "not null"
        timestamptz raw_payload_expires_at "nullable"
        text extraction_error "nullable"
    }

    INGESTION_ATTEMPTS {
        uuid id PK
        uuid observation_id FK "not null"
        varchar processor_version "50, not null"
        varchar status "20, not null"
        jsonb extracted "nullable"
        jsonb field_status "nullable"
        varchar content_fingerprint "64, nullable"
        text error "nullable"
        timestamptz started_at "nullable"
        timestamptz finished_at "nullable"
        timestamptz created_at "not null"
        timestamptz updated_at "not null"
        varchar worker_token "64, nullable"
        timestamptz lease_expires_at "nullable"
        bigint claim_generation "not null"
        varchar stage "20, not null"
        boolean normalization_completed "not null"
    }

    LISTING_INGESTION_DECISIONS {
        uuid id PK
        uuid attempt_id FK "not null, unique"
        uuid listing_id FK "nullable"
        uuid product_id FK "nullable"
        varchar outcome "30, not null"
        varchar family_outcome "30, nullable"
        varchar variant_outcome "30, nullable"
        varchar relation "40, nullable"
        text explanation "nullable"
        jsonb signals "not null"
        timestamptz created_at "not null"
        timestamptz updated_at "not null"
    }

    LANDED_COST_ESTIMATES {
        uuid id PK
        uuid user_id FK "not null, index"
        uuid listing_id FK "nullable, index"
        varchar status "20, not null, CHECK complete, partial or unavailable"
        varchar display_currency "3, not null, ORM default MAD"
        numeric item_price_amount "not null"
        varchar item_price_currency "3, not null"
        numeric known_subtotal_amount "nullable"
        numeric estimated_subtotal_amount "nullable"
        numeric exact_total_amount "nullable"
        numeric total_amount "nullable"
        varchar calculator_version "20, not null"
        integer rounding_scale "not null"
        varchar rounding_mode "30, not null"
        jsonb input_snapshot "not null"
        jsonb calculation_snapshot "not null"
        timestamptz created_at "not null, server default now()"
        timestamptz updated_at "not null, server default now()"
    }

    AGENT_RUN_STEPS {
        uuid id PK
        uuid run_id FK "not null, index"
        integer step_index "not null, CHECK >= 0, unique per run"
        varchar kind "20, not null, CHECK llm or tool"
        varchar tool_name "100, nullable"
        varchar tool_call_id "200, nullable"
        varchar status "20, not null, ORM default pending"
        json arguments "nullable"
        json result_summary "nullable"
        json error "nullable"
        integer latency_ms "nullable, CHECK >= 0"
        integer input_tokens "nullable, CHECK >= 0"
        integer output_tokens "nullable, CHECK >= 0"
        timestamptz created_at "not null, server default now()"
    }

    USERS |o--o{ SHOPPING_SESSIONS : "user_id ON DELETE SET NULL"
    USERS ||--o{ PASSWORD_RESET_OTPS : "user_id ON DELETE CASCADE"
    USERS ||--o{ EXTERNAL_IDENTITIES : "user_id ON DELETE CASCADE"
    USERS ||--o{ WISHLIST_ITEMS : "user_id ON DELETE CASCADE"
    USERS ||--o{ SHIPPING_PROFILES : "user_id ON DELETE CASCADE"
    RETAILERS ||--o{ PRODUCT_LISTINGS : "retailer_id ON DELETE RESTRICT"
    PRODUCTS ||--o{ PRODUCT_LISTINGS : "product_id ON DELETE RESTRICT"
    PRODUCTS ||--o{ WISHLIST_ITEMS : "product_id ON DELETE CASCADE"
    PRODUCT_LISTINGS |o--o{ PRICE_HISTORY : "listing_id ON DELETE SET NULL"
    RETAILER_OBSERVATIONS |o--o{ PRICE_HISTORY : "retailer_observation_id ON DELETE SET NULL"
    PRODUCT_LISTINGS |o--o{ SEARCH_RESULTS : "listing_id ON DELETE SET NULL"
    SHOPPING_SESSIONS ||--o{ SEARCH_RESULTS : "session_id ON DELETE CASCADE"
    SHOPPING_SESSIONS ||--o{ AGENT_RUNS : "session_id ON DELETE CASCADE"
    AGENT_RUNS ||--o{ AGENT_RUN_STEPS : "run_id ON DELETE CASCADE"
    PRODUCTS ||--o{ PRODUCT_ATTRIBUTE_EVIDENCE : "product_id ON DELETE CASCADE"
    PRODUCT_LISTINGS |o--o{ PRODUCT_ATTRIBUTE_EVIDENCE : "listing_id ON DELETE SET NULL"
    PRODUCTS ||--o{ PRODUCT_IDENTIFIERS : "product_id ON DELETE CASCADE"
    PRODUCT_IDENTIFIERS ||--o{ PRODUCT_IDENTIFIER_EVIDENCE : "identifier_id ON DELETE CASCADE"
    PRODUCT_LISTINGS |o--o{ PRODUCT_IDENTIFIER_EVIDENCE : "listing_id ON DELETE SET NULL"
    PRODUCTS ||--o{ PRODUCT_IDENTIFIER_OBSERVATIONS : "product_id ON DELETE CASCADE"
    PRODUCT_LISTINGS |o--o{ PRODUCT_IDENTIFIER_OBSERVATIONS : "listing_id ON DELETE SET NULL"
    RETAILERS ||--o{ RETAILER_OBSERVATIONS : "retailer_id ON DELETE RESTRICT"
    RETAILER_OBSERVATIONS ||--o{ INGESTION_ATTEMPTS : "observation_id ON DELETE CASCADE"
    INGESTION_ATTEMPTS ||--o| LISTING_INGESTION_DECISIONS : "attempt_id unique ON DELETE CASCADE"
    PRODUCT_LISTINGS |o--o{ LISTING_INGESTION_DECISIONS : "listing_id ON DELETE SET NULL"
    PRODUCTS |o--o{ LISTING_INGESTION_DECISIONS : "product_id ON DELETE SET NULL"
    USERS ||--o{ LANDED_COST_ESTIMATES : "user_id ON DELETE CASCADE"
    PRODUCT_LISTINGS |o--o{ LANDED_COST_ESTIMATES : "listing_id ON DELETE SET NULL"
```

The only **one-to-one** relationship is `ingestion_attempts` →
`listing_ingestion_decisions`, enforced by the unique `attempt_id`. There is no
payload-free association table: `wishlist_items` is the closest to a
many-to-many join between users and products, but it has its own id and
timestamps. `search_results` joins sessions and listings with ranking payload.

---

## Relationships

| Parent | Child | FK column | Nullable | `ON DELETE` | ORM cascade | Cardinality |
| --- | --- | --- | --- | --- | --- | --- |
| `users` | `shopping_sessions` | `user_id` | yes | `SET NULL` | delete-orphan | one user → many sessions; a session may have no user |
| `users` | `password_reset_otps` | `user_id` | no | `CASCADE` | delete-orphan | one user → many password-reset OTP challenges |
| `users` | `external_identities` | `user_id` | no | `CASCADE` | delete-orphan | one user → many linked external identities (unique provider+subject) |
| `users` | `wishlist_items` | `user_id` | no | `CASCADE` | delete-orphan | one user → many wishlist items |
| `users` | `shipping_profiles` | `user_id` | no | `CASCADE` | delete-orphan | one user → many profiles |
| `retailers` | `product_listings` | `retailer_id` | no | `RESTRICT` | none | one retailer → many listings |
| `products` | `product_listings` | `product_id` | no | `RESTRICT` | none | one product → many listings |
| `products` | `wishlist_items` | `product_id` | no | `CASCADE` | none | one product → many wishlist items |
| `product_listings` | `price_history` | `listing_id` | yes | `SET NULL` | passive | one listing → many price points; history survives listing deletion |
| `retailer_observations` | `price_history` | `retailer_observation_id` | yes | `SET NULL` | none | optional provenance link; history survives observation cleanup |
| `product_listings` | `search_results` | `listing_id` | yes | `SET NULL` | none | one listing → many results; a result may have no listing |
| `shopping_sessions` | `search_results` | `session_id` | no | `CASCADE` | delete-orphan | one session → many results |
| `shopping_sessions` | `agent_runs` | `session_id` | yes | `CASCADE` | delete-orphan | one session → many runs; a run may have no session |
| `users` | `landed_cost_estimates` | `user_id` | no | `CASCADE` | none | one user → many estimates |
| `product_listings` | `landed_cost_estimates` | `listing_id` | yes | `SET NULL` | none | one listing → many estimates; an estimate survives listing deletion |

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

### Normalization and ingestion relationships

Verified from the A2.6-A2.7 models and migrations:

| Parent | Child | FK | Nullable | ON DELETE | ORM cascade |
| --- | --- | --- | --- | --- | --- |
| products | product_attribute_evidence | product_id | no | CASCADE | delete-orphan |
| product_listings | product_attribute_evidence | listing_id | yes | SET NULL | - |
| products | product_identifiers | product_id | no | CASCADE | delete-orphan |
| product_identifiers | product_identifier_evidence | identifier_id | no | CASCADE | delete-orphan |
| product_listings | product_identifier_evidence | listing_id | yes | SET NULL | - |
| products | product_identifier_observations | product_id | no | CASCADE | - |
| product_listings | product_identifier_observations | listing_id | yes | SET NULL | - |
| retailers | retailer_observations | retailer_id | no | RESTRICT | - |
| retailer_observations | ingestion_attempts | observation_id | no | CASCADE | - |
| ingestion_attempts | listing_ingestion_decisions | attempt_id | no | CASCADE | - |
| product_listings | listing_ingestion_decisions | listing_id | yes | SET NULL | - |
| products | listing_ingestion_decisions | product_id | yes | SET NULL | - |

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

Relationships: has many shopping sessions, wishlist items, shipping profiles,
password-reset OTP challenges and external identities.
Indexes: PK, unique email index. Notes: email case-insensitive uniqueness is
enforced by application lookups, not a functional unique index.

### `password_reset_otps`

Purpose: short-lived, single-use password-reset OTP challenges.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `user_id` | uuid | no | — | FK → `users.id`, `ON DELETE CASCADE` |
| `otp_hash` | varchar(64) | no | — | Keyed HMAC-SHA256 of user id + OTP; never plaintext |
| `expires_at` | timestamptz | no | — | Indexed (`ix_password_reset_otps_expires_at`) |
| `used_at` | timestamptz | yes | — | Set atomically on completion or when superseded |
| `attempts` | integer | no | `0` | CHECK `attempts >= 0`; incremented atomically per verification |
| `requester_ip_hash` | varchar(64) | yes | — | Keyed HMAC-SHA256 of requester IP, never raw IP |
| `created_at` | timestamptz | no | `now()` | Used for cooldown and sliding request windows |

Indexes: PK, `ix_password_reset_otps_user_created (user_id, created_at)`,
`ix_password_reset_otps_ip_created (requester_ip_hash, created_at)`,
`ix_password_reset_otps_expires_at (expires_at)`. No `updated_at`.
Relationships: many OTP rows belong to one user. OTP deletion is owned by the
user (`CASCADE`, `delete-orphan`). Expired rows older than the configured
retention are deleted opportunistically on request; there is no scheduled job.

### `external_identities`

Purpose: external OIDC identity link (currently Google) to a local user. Added
in revision `n5e6f7a8b9c0`.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `user_id` | uuid | no | — | FK → `users.id`, `ON DELETE CASCADE`, indexed |
| `provider` | varchar(32) | no | — | Provider key, e.g. `google`; CHECK non-blank |
| `subject` | varchar(255) | no | — | Provider-issued stable subject (`sub`); CHECK non-blank |
| `email` | varchar(255) | yes | — | Last verified provider email (informational) |
| `email_verified` | boolean | no | database `false` | Verified email flag at last login |
| `created_at` | timestamptz | no | `now()` | |
| `updated_at` | timestamptz | no | `now()` | ORM `onupdate=now()` |

Constraints/indexes: PK; unique
`uq_external_identities_provider_subject (provider, subject)`; non-blank checks
on `provider` and `subject`; `ix_external_identities_user_id (user_id)`.
Relationships: many external identities belong to one user; deleted with the
user through `ON DELETE CASCADE` and ORM `delete-orphan`. The provider+subject
pair is the stable login key; email is not unique and is not used to auto-link
existing password accounts.

### `consumed_oidc_nonces`

Purpose: one-time server-side replay protection for verified OIDC ID-token
nonces (currently Google). Added in revision `o6f7a8b9c0d1`.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `provider` | varchar(32) | no | — | Provider key, e.g. `google`; CHECK non-blank |
| `nonce_hash` | varchar(64) | no | — | Keyed HMAC-SHA256 hex digest of `provider` + `nonce`; CHECK length = 64 |
| `expires_at` | timestamptz | no | — | Verified ID-token `exp` timestamp; indexed for expiry cleanup |
| `created_at` | timestamptz | no | `now()` | |

Constraints/indexes: PK; unique
`uq_consumed_oidc_nonces_provider_nonce_hash (provider, nonce_hash)`; non-blank
check on `provider`; exact-length check on `nonce_hash`;
`ix_consumed_oidc_nonces_expires_at (expires_at)`. Expired rows (`expires_at <= now`)
are deleted automatically during subsequent nonce consumption so records do not
accumulate indefinitely.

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

Purpose: attributable, deduplicated price observations with immutable identity
snapshots. Rows survive listing deletion.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `listing_id` | uuid | yes | — | Live FK → `product_listings.id`, `SET NULL`, indexed |
| `listing_reference` | uuid | no | — | Immutable original listing id; not a FK |
| `price` | numeric(12,2) | no | — | Exact stored price |
| `currency` | varchar(3) | no | — | Original currency |
| `observed_at` | timestamptz | no | — | Retailer observation time, indexed |
| `recorded_at` | timestamptz | no | `now()` | Persistence time, indexed |
| `source_kind` | varchar(30) | no | — | `legacy`, `retailer_ingestion`, `listing_update`, `manual` |
| `source_reference` | varchar(255) | yes | — | Observation id or other bounded source |
| `retailer_observation_id` | uuid | yes | — | FK → `retailer_observations.id`, `SET NULL` |
| `availability` / `condition` | varchar(50) | yes | — | Values at observation time |
| `observation_key` | varchar(200) | no | — | Unique stable dedupe key |
| `product_id` / `retailer_id` | uuid | yes | — | Snapshot values, deliberately no FK |
| `product_name` / `retailer_name` | varchar | yes | — | Snapshot labels |
| `listing_title` / `listing_url` | varchar | yes | — | Snapshot listing identity |

Indexes: PK, `listing_id`, `observed_at`, `recorded_at`, unique
`observation_key`, and composite `(listing_reference, observed_at)` for history
queries. Legacy rows were backfilled with `observed_at = recorded_at` and
`source_kind = legacy`; duplicate legacy rows were preserved with distinct keys.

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

Purpose: audit record of an AI agent execution.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `session_id` | uuid | yes | — | FK → `shopping_sessions.id`, `CASCADE`, indexed |
| `agent_name` | varchar(100) | no | — | |
| `status` | varchar(50) | no | ORM `pending` | CHECK `pending\|running\|completed\|failed\|cancelled` |
| `input_data` | json | no | ORM `{}` | |
| `output_data` | json | yes | — | Final answer, redacted `evidence`, `product_ids`, `limitations` |
| `error_message` | text | yes | — | Sanitized failure/cancellation/timeout reason |
| `model_name` | varchar(100) | yes | — | |
| `prompt_tokens` / `completion_tokens` | integer | yes | — | |
| `started_at` / `finished_at` | timestamptz | yes | — | `started_at` indexed (`ix_agent_runs_started_at`) |

Relationships: optional `ShoppingSession`, has many `AgentRunStep` (`CASCADE`,
`delete-orphan`). Indexes: PK, `session_id`, `started_at`. Populated by the
`/agent-runs/` API and updated atomically by `AgentExecutionService`.

### `agent_run_steps`

Purpose: ordered audit trail of LLM and tool steps within an `agent_runs` row.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `run_id` | uuid | no | — | FK → `agent_runs.id`, `CASCADE`, indexed |
| `step_index` | integer | no | — | CHECK `step_index >= 0`; unique `(run_id, step_index)` |
| `kind` | varchar(20) | no | — | CHECK `llm\|tool` |
| `tool_name` | varchar(100) | yes | — | Set for `tool` steps |
| `tool_call_id` | varchar(200) | yes | — | Provider tool-call identifier |
| `status` | varchar(20) | no | ORM `pending` | CHECK `pending\|running\|completed\|failed` |
| `arguments` | jsonb / json | yes | — | Redacted via `redact_json` before persistence |
| `result_summary` | jsonb / json | yes | — | Redacted tool/LLM summary |
| `error` | jsonb / json | yes | — | Redacted structured error envelope |
| `latency_ms` | integer | yes | — | CHECK `latency_ms IS NULL OR latency_ms >= 0` |
| `input_tokens` / `output_tokens` | integer | yes | — | CHECK `>= 0` when non-null |
| `created_at` | timestamptz | no | `now()` | |

Indexes: PK, `ix_agent_run_steps_run_id`, `ix_agent_run_steps_run_step (run_id, step_index)`,
and unique constraint `uq_agent_run_steps_run_step`.

### `landed_cost_estimates`

Purpose: immutable landed-cost calculation record with reproducible snapshots.

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | uuid | no | ORM `uuid4` | PK |
| `user_id` | uuid | no | — | FK → `users.id`, `CASCADE`, indexed |
| `listing_id` | uuid | yes | — | FK → `product_listings.id`, `SET NULL`, indexed |
| `status` | varchar(20) | no | — | CHECK `complete|partial|unavailable` |
| `display_currency` | varchar(3) | no | ORM `MAD` | |
| `item_price_amount` / `item_price_currency` | numeric / varchar(3) | no | — | Original listing price |
| `known_subtotal_amount` | numeric | yes | — | Summary; JSON snapshot is authoritative |
| `estimated_subtotal_amount` | numeric | yes | — | Summary; JSON snapshot is authoritative |
| `exact_total_amount` | numeric | yes | — | Unrounded total; JSON snapshot is authoritative |
| `total_amount` | numeric | yes | — | Quantized display total |
| `calculator_version` | varchar(20) | no | — | A3.2 calculator version |
| `rounding_scale` / `rounding_mode` | integer / varchar(30) | no | — | Display rounding policy |
| `input_snapshot` | jsonb | no | — | Listing facts, logistics inputs, regime, HS/origin, as-of date |
| `calculation_snapshot` | jsonb | no | — | Exact decimal strings, lines, missing requirements, FX snapshots, rule references, customs resolution |
| `created_at` / `updated_at` | timestamptz | no | `now()` | |

Indexes: PK, `user_id`, `listing_id`, `(user_id, created_at)` for owner-scoped
history. PostgreSQL `NUMERIC` is used without a fixed scale; monetary text in the
JSON snapshot is the canonical exact value. `listing_id` becomes null if the
listing is deleted, while the snapshot keeps the original listing and product
identifiers.

---

### Changed columns on existing tables

- `users.role`: `varchar(20)`, not null, default `user`; CHECK `user|curator|admin`.
- `retailers.adapter_slug`: `varchar(50)`, nullable; application registry slug (no FK).
- `products.status`: `varchar(20)`, not null, default `active`; CHECK `active|provisional`.
- `products.normalized_*`, `manufacturer`, `normalization_version`, `normalization_rules_rank`, `normalization_generation`, `normalized_at`: derived normalization summary.
- `product_listings.url_key`: `varchar(64)`, nullable; partial unique `(retailer_id, url_key) WHERE external_id IS NULL`.

### `product_attribute_evidence`

Purpose: append-only provenance for attribute observations. Columns: product/listing references, attribute key, payload kind, evidence state, source kind/field/span, `raw_text` (JSON array for valid, string for invalid), `canonical_values`, `is_complete` or `invalid_reason`, codec/normalization versions, `last_generation`, `evidence_hash`, timestamps, `superseded_at`. Unique `(product_id, evidence_hash)`. Not a canonical attribute table: `AttributeSet` is reconstructed at read time.

### `product_identifiers`

Purpose: GTIN/MPN claims. Columns: product, scheme, canonical value, original value, GTIN role or MPN manufacturer scope, syntax validity, normalization version, `last_generation`. Partial unique indexes per scheme/role/scope. No cross-product uniqueness, so conflicting claims remain storable.

### `product_identifier_evidence`

Purpose: append-only evidence for a claim. Columns: claim reference, state, source, listing, span, raw text, codec version, evidence hash, generation, timestamps, manual `superseded_at`. Unique `(identifier_id, evidence_hash)`.

### `product_identifier_observations`

Purpose: rejected identifier observations (never claims). Columns: product/listing, scheme, original value, reason, source, span, normalization version, generation, observation hash. Unique `(product_id, observation_hash)`.

### `retailer_observations`

Purpose: distinct fetched retailer content. Columns: retailer, source kind/url, `url_key`, retailer external id, observed/fetched/last-seen timestamps, status, `content_hash`, bounded `raw_payload`, payload size, payload expiry, safe extraction error. Unique `(retailer_id, content_hash)`.

### `ingestion_attempts`

Purpose: one processing attempt per observation and processor version. Columns: observation, processor version, status, extracted/field-status JSON, content fingerprint, error, timestamps, worker token, lease expiry, claim generation, saga stage, normalization-completed flag. Unique `(observation_id, processor_version)`.

### `listing_ingestion_decisions`

Purpose: the single association decision per attempt. Columns: attempt (unique), listing/product references, outcome, family/variant outcomes, relation, explanation, bounded `signals` JSON, timestamps.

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
- Revision chain: `af73c2d9369c` (initial catalogue) → `b1f4c7a29d10`
  (wishlist timestamps) → `c3f8a1d92b47` (normalization persistence) →
  `d4a7b2c9e1f3` (rejected identifier observations) → `e5b8c1d4f2a6`
  (user role) → `f6c2d9a1b4e8` (retailer ingestion persistence) →
  `g7d3e0b2c5f9` (ingestion attempt leases) → `h8e4f1c3d6a2`
  (normalization completion) → `i9f5a2d7c4b1` (retailer adapter slug) →
  `j1a2b3c4d5e6` (landed-cost estimates) → `k2b3c4d5e6f7`
  (price-observation integrity) → `l3c4d5e6f7a8` (agent run steps) →
  `m4d5e6f7a8b9` (password-reset OTP challenges).
  Head: `m4d5e6f7a8b9`.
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

Checked against the ORM models and the Alembic head:

- 21 ORM model classes ↔ 21 application tables at head `n5e6f7a8b9c0`: the
  original 10 (`users`, `retailers`, `products`, `product_listings`,
  `price_history`, `shopping_sessions`, `search_results`, `wishlist_items`,
  `shipping_profiles`, `agent_runs`), `agent_run_steps`, nine
  normalization/ingestion tables, `landed_cost_estimates`,
  `password_reset_otps` and `external_identities`.
- Every FK, `ON DELETE` action, unique constraint and index in this document
  comes from the model definitions and the migrations.
- Later revisions add the wishlist timestamps, the A2.6 normalization tables,
  the A2.7 ingestion tables, the user role and the retailer adapter slug,
  product/listing identity columns, the landed-cost estimate table, agent run
  steps, price-observation integrity, password-reset OTP challenges and external
  identities. They are additive except for constraint extensions.
- **No model/migration discrepancies found at head.** The A2.6-A2.7 tables and the extended columns above are included in the complete ERD; the earlier two-revision description now refers to the original catalogue schema only. The distinction worth
  remembering is not a discrepancy but a design fact: ORM-side defaults are not
  present as database defaults.
