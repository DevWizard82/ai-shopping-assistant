# Retailer ingestion

Status: **Implemented** for the adapter contracts, persistence, leases,
ingestion orchestration and API (A2.7). The default adapter registry includes
the experimental UltraPC adapter; permission to automate collection remains
unconfirmed.

- [Architecture](#architecture)
- [Execution flow](#execution-flow)
- [Lease and recovery](#lease-and-recovery)
- [API contract](#api-contract)
- [Production limitations](#production-limitations)

---

## Architecture

```mermaid
flowchart LR
    API[API routes<br/>retailer_integration.py]
    RETAILER[(Retailer.adapter_slug)]
    REGISTRY[AdapterRegistry]
    ADAPTER[RetailerAdapter protocol]
    SERVICE[RetailerIntegrationService]
    INGEST[IngestionService]
    OBS[RetailerObservation]
    ATTEMPT[IngestionAttempt]
    DECISION[ListingIngestionDecision]
    NORM[NormalizationService]
    CATALOGUE[(ProductListing / PriceHistory)]

    API --> SERVICE
    API -.-> RETAILER
    SERVICE --> RETAILER
    SERVICE --> REGISTRY
    REGISTRY --> ADAPTER
    SERVICE --> ADAPTER
    SERVICE --> INGEST
    INGEST --> OBS
    INGEST --> ATTEMPT
    INGEST --> DECISION
    INGEST --> NORM
    INGEST --> CATALOGUE
```

When ingestion creates a listing or changes its price/currency, it also records a
`PriceHistory` observation with the extraction's `observed_at`, the retailer
observation id, source provenance and a stable observation key. Repeated
processing of the same observation is deduplicated.

- **`RetailerAdapter`** (`app/integrations/retailer/base.py`): `slug`,
  async `search(criteria, *, limit)` and async `fetch(hit)`. Adapters do I/O and
  source-specific parsing only.
- **`AdapterRegistry`** (`registry.py`): immutable slug-to-adapter mapping,
  populated in application code. The default registry includes UltraPC.
- **`Retailer.adapter_slug`**: persisted association; clients never supply it.
- The database migration seeds an active UltraPC retailer only when neither an
  `ultrapc` adapter mapping nor an UltraPC-named retailer already exists. An
  existing disabled retailer is left disabled.
- **`RetailerIntegrationService`**: resolves the retailer and adapter, runs
  search, or fetches selected hits and hands each extraction to ingestion.
- **`IngestionService`**: writes observations, claims attempts under leases,
  associates listings, records decisions and invokes normalization.
- **Persistence**: `retailer_observations` (distinct fetched content),
  `ingestion_attempts` (processing per processor version) and
  `listing_ingestion_decisions` (one outcome per attempt).
- Matching is **not** invoked by ingestion yet (candidate discovery is a later
  capability).

## Execution flow

### 1. Retailer search

`POST /retailers/{retailer_id}/search`

1. Load the retailer and its `adapter_slug`; resolve the adapter.
2. Validate `SearchCriteria` and the limit.
3. Call `adapter.search`.
4. Deduplicate by canonical URL.
5. Return hits.

No observation, attempt, decision, listing or price row is written.

### 2. Retailer ingestion

`POST /retailers/{retailer_id}/ingest`

1. Validate the category and deduplicate selected hits (maximum 10).
2. For each hit, independently call `adapter.fetch`.
3. Pass each `RetailerExtraction` to `IngestionService.ingest`, which runs the
   T1-T5 saga:
   - **T1:** record the observation and claim the attempt.
   - **T2:** lock the attempt, resolve listing identity (SKU then URL key),
     create a provisional product when needed, update price/history, record the
     decision and advance the stage.
   - **T3:** normalize in `NormalizationService`'s own transaction.
   - **T4:** matching is deferred; no candidate discovery exists.
   - **T5:** finalize under the ownership predicate.
4. Return per-hit results and a summary.

A fetch or ingestion failure marks only that item failed. The batch is not
atomic and is not claimed to be.

## Lease and recovery

- Attempts move `pending → processing → succeeded|failed`; `succeeded` is
  terminal for an observation and processor version, and `failed` is retried
  explicitly.
- A claim assigns a fresh worker token, a lease and a monotonically increasing
  claim generation. Only an expired `processing` lease or an explicitly
  retried failed attempt can be reclaimed.
- Renew, stage advancement and finish require the full ownership predicate:
  id, token, generation, `processing`, and an unexpired lease.
- Stage order is `association → normalization → finalization → done`.
- `NormalizationService` owns its transaction. A stale worker may lose a
  duplicate normalization race, but the product-generation CAS and rank guard
  protect product state; the stale worker cannot advance the stage or finalize.
- Ingesting the same retailer content again is idempotent through observation
  identity and attempt uniqueness.

## API contract

Both endpoints require a bearer token.

| Method | Path | Authorization |
| --- | --- | --- |
| `POST` | `/api/v1/retailers/{retailer_id}/search` | Any active authenticated user |
| `POST` | `/api/v1/retailers/{retailer_id}/ingest` | Curator or admin |

Search request:

```json
{"query": "Samsung Galaxy S25", "category": "electronics.smartphone", "brand": "Samsung", "limit": 20}
```

Search response:

```json
{"hits": [{"url": "https://…", "retailer_sku": "SKU-1"}]}
```

Ingest request:

```json
{
  "hits": [{"url": "https://…", "retailer_sku": "SKU-1"}],
  "category": "electronics.smartphone"
}
```

Ingest response:

```json
{
  "retailer_id": "…",
  "adapter_slug": "fixture",
  "items": [
    {
      "url": "https://…",
      "status": "succeeded",
      "listing_id": "…",
      "product_id": "…",
      "decision": "provisional",
      "normalized": true,
      "matched": false,
      "error": null
    }
  ],
  "summary": {"total": 1, "succeeded": 1, "failed": 0, "in_progress": 0}
}
```

Internal observation and attempt identifiers, worker tokens, leases, raw
adapter payloads and exception traces are deliberately not exposed. Listing and
product ids are retained because they are actionable catalogue references.

Error mapping:

| Status | Cause |
| --- | --- |
| 401 | Missing/invalid token, inactive user |
| 403 | Non-curator on ingestion |
| 404 | Retailer not found |
| 422 | Unsupported/missing adapter, invalid category or request |
| 502 | Adapter search failure (detail redacted) |

Per-hit fetch or ingestion failures appear as `failed` items in a 200 response.

## Candidate discovery (A2.8.1.1)

Status: repository implemented; **not yet integrated** into ingestion.

`ProductCandidateRepository.discover(gtins=..., mpns=...)` retrieves existing
active catalogue products from persisted identifier claims:

- GTIN: valid canonical claims.
- MPN: valid canonical claims with a known manufacturer scope; unscoped MPNs
  are never used for retrieval.
- Candidates are deduplicated by product id and keep their retrieval provenance
  (GTIN before MPN).
- Retrieval is bounded to 20 discovered candidates; 5 is the later matching
  evaluation cap. More than 20 returns `overflowed=True` and
  `is_complete=False` - a truncated set is never presented as complete.
- Attribute-based retrieval is deliberately not implemented.
- Retrieval is **not** a matching decision.

## Extraction candidate builder (A2.8.1.2)

Status: implemented; **not integrated**.

`build_extraction_candidate(extraction, registry)` converts a
`RetailerExtraction` into an in-memory `MatchCandidate`:

- `AttributeSet` from brand and interpreted model attributes;
- `VariantIdentifiers` from GTIN/MPN claims (invalid GTINs become rejected
  observations; MPN scope uses the extracted brand).

It is pure (no database access, no matching decision) and reuses the same
attribute interpreter as the normalization service. Candidate discovery exists
from A2.8.1.1; candidate matching and ingestion integration are **not**
implemented.

## Candidate matching policy (A2.8.1.3)

Status: implemented; **not integrated** into ingestion.

`CandidateMatchingService.decide(extraction_candidate, discovery, policy=None)`
evaluates a bounded candidate set with the pure `match_product()` engine and
returns an immutable `CandidateMatchDecision`. It never writes products or
listings.

Limits:

- Discovery overflow → `needs_review`.
- More than five **complete** candidates → `needs_review` without evaluating a
  subset.
- Exactly five or fewer → every candidate is evaluated.

Association policy:

| Evaluation results | Decision |
| --- | --- |
| No candidates | `provisional` |
| All `NO_MATCH` | `provisional` |
| Exactly one `MATCH`, all others `NO_MATCH` | `matched` |
| More than one `MATCH` | `needs_review` |
| One `MATCH` plus any `POSSIBLE`/`CONFLICT`/`INSUFFICIENT` | `needs_review` |
| No `MATCH` but any `POSSIBLE`/`CONFLICT`/`INSUFFICIENT` | `needs_review` |
| Overflow or more than five candidates | `needs_review` |

`MATCH` means the explicit `OverallRelation.SAME_PRODUCT`. `DIFFERENT_FAMILY`
and `SAME_FAMILY_DIFFERENT_VARIANT` are definite non-product results and count
as `NO_MATCH`. `POSSIBLE_MATCH` sub-outcomes map to `POSSIBLE`; `CONFLICT` maps
to `CONFLICT`; remaining `UNCERTAIN` results map to `INSUFFICIENT`.

No listing association or product merge occurs in this stage.

### T2 integration (A2.8.1.4)

Status: implemented inside T2 association; A2.8.1 is not complete.

Within T2, identity precedence is:

1. existing retailer SKU;
2. existing canonical URL key;
3. candidate discovery plus bounded matching;
4. provisional product creation.

Candidate matching runs only when neither SKU nor URL resolves a listing.
`ProductCandidateRepository` retrieves identifiers, `build_extraction_candidate`
builds the in-memory candidate, and `CandidateMatchingService` applies the
policy above with the category’s server-side registry and policy.

| Candidate decision | Effect |
| --- | --- |
| `matched` | The listing is attached to the authorized existing product; no provisional product is created |
| `provisional` | A provisional product is created/reused and the listing is associated with it |
| `needs_review` | A provisional product is created/reused; the listing is **never** attached to a discovered candidate |

The existing decision records `attached`, `provisional` or `needs_review`, with a
bounded `signals.candidate` summary: decision, matched product id (only when
matched), overflow flag, and up to five evaluated candidate ids with their
classification, relation and family/variant outcomes. Raw payloads,
credentials, worker tokens, leases, extraction objects and traces are never
stored there.

Association, listing creation and decision persistence stay in the T2
transaction under the attempt row lock and ownership predicate. The lease is
rechecked before commit; failures roll the whole T2 transaction back. No new
saga stage is introduced.

## Production limitations

- UltraPC is registered as an experimental adapter; permission to automate
  collection remains **unconfirmed**.
- Search and ingestion require a supported configured adapter on the retailer.
- There is no background queue, worker or scheduler; ingestion is synchronous
  and capped at 10 unique hits per request.
- There is no explicit ingestion retry endpoint.
- Rate limiting is not implemented.
- Real retailer integration requires a separate legal, terms-of-service and
  robots-policy review before an adapter is enabled.
- Matching within ingestion awaits candidate discovery.

See [Matching](../matching/README.md) for the frozen matching pipeline and
[Domain](../domain/README.md) for normalization contracts.
