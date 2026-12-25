# AI Shopping Assistant documentation

Technical reference for the **AI Shopping Assistant** repository. It describes
what the code actually does today, not what the project intends to become.

The source code is the ultimate source of truth. If a document and the code
disagree, the code wins; please open a documentation fix.

## Status labels

Every feature in these documents carries one of these labels:

| Label | Meaning |
| --- | --- |
| **Implemented** | Code exists, is wired into the application, and is covered by tests. |
| **Partial** | Code exists for part of the feature; the limits are stated. |
| **Scaffolded** | Files, tables, dependencies or placeholder screens exist, but the feature does not work. |
| **Planned** | Design or intent only; no implementation. |

Examples of the distinction: bounded read-only A5 agent execution via LangGraph
and OpenAI is wired behind `AGENT_ENABLED=false` (**Implemented (MVP)**); Redis
is in Compose and caching works for three resources (**Implemented**, optional);
live customs rules and production retailer adapters are still absent (**Scaffolded**).

## Documents

| Document | Contents |
| --- | --- |
| [Architecture](architecture/README.md) | System overview, backend layering and request lifecycle, frontend/backend interaction, Docker infrastructure |
| [Domain](domain/README.md) | Normalization value objects, provenance, text, identifiers, units and conversion |
| [Matching](matching/README.md) | Family, variant and product matching pipeline, keys, outcomes and API examples |
| [Retailer ingestion](ingestion/README.md) | Adapters, ingestion saga, leases, persistence and retailer API |
| [Landed cost](landed-cost/README.md) | Deterministic landed-cost value objects, statuses, rounding and the boundary before Moroccan customs policy |
| [Foreign exchange](fx/README.md) | Directed-rate provider contract, manual provider, immutable snapshots, freshness policy and resolver errors |
| [Customs and tax rules](customs-rules/README.md) | Versioned rule registry, provenance, effective dates, resolver outcomes and verified-source limitations |
| [Shipping and delivery costs](shipping-costs/README.md) | Explicit shipping, insurance and domestic-delivery inputs, shipment context and A3.2 directive mapping |
| [Pricing statistics](pricing/README.md) | Exact Decimal price statistics, observation eligibility, duplicate treatment, confidence, time windows, freshness and volatility |
| [Database](database/README.md) | Complete ERD, per-table reference, schema design and consistency notes |
| [API](api/README.md) | Every registered endpoint, authentication, request/response schemas, errors |
| [Security](security/README.md) | Authentication, authorization, ownership rules, secrets and limitations |
| [Frontend](frontend/README.md) | Expo app structure, screens, theming and current integration status |

## Repository at a glance

```text
ai-shopping-assistant/
├── backend/          FastAPI + SQLAlchemy + Alembic (Python 3.12)
├── frontend/         Expo / React Native frontend
├── docs/             This documentation
├── compose.yaml      backend + PostgreSQL + Redis (+ optional pgAdmin)
└── README.md         Entry point, installation and workflows
```

Start with the root [README](../README.md) to install and run the project, then
use these documents for the details.
