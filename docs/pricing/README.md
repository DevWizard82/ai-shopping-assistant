# Pricing statistics domain

Status: **A4.3 domain implemented**. Not exposed through an API or frontend yet.

The package `backend/app/domain/pricing/` contains pure pricing primitives:

- `observation.py` — price sources and stable observation keys (A4.2).
- `statistics.py` — immutable observations, policy, confidence and exact
  statistics (A4.3).

It has no FastAPI, SQLAlchemy, Redis or network dependency.

## Observation input

`PriceObservation` is a frozen value object carrying:

- `listing_reference` (immutable listing identity);
- `observation_key`;
- `amount: Money` (exact Decimal and original currency);
- `observed_at` and `recorded_at` (timezone-aware);
- `source_kind`;
- optional availability and condition.

Negative prices, naive timestamps, non-`Money` amounts and blank keys are
rejected.

## Eligibility

`StatisticsPolicy` makes eligibility explicit:

| Policy field | Meaning |
| --- | --- |
| `as_of` | Required, timezone-aware reference time |
| `window_from` | Inclusive lower bound |
| `window_to` | Exclusive upper bound |
| `max_age` | Optional stale threshold; no universal default |
| `min_limited` | Minimum sample for `limited_data` (default 2) |
| `min_sufficient` | Minimum sample for `sufficient_data` (default 5) |
| `include_legacy` | Whether legacy observations may contribute |
| `result_scale` | Scale for mean/median (default 8) |
| `percentage_scale` | Scale for percentage difference (default 4) |
| `volatility_scale` | Scale for standard deviation (default 8) |

Exclusions are counted and returned:

- observations after `as_of`;
- observations before the window;
- observations at or after the window end;
- legacy observations when excluded by policy;
- duplicates.

`availability` and `condition` are preserved but not filtered: no verified
policy currently says which values should be excluded. Callers may pre-filter.

## Duplicate treatment

Observations are deduplicated by canonical observation key. A legacy duplicate
key of the form `<base>:legacy:<uuid>` shares the canonical `<base>` key with its
original row. The earliest deterministic row is kept and later rows are counted
as duplicates. Legacy duplicates therefore do not inflate the sample.

Repeated prices with distinct observation keys remain distinct observations.

## Statistics

For one currency:

- `minimum`, `maximum` — exact observed `Money` values;
- `price_range` — `maximum - minimum`;
- `latest` — observation with the greatest `(observed_at, recorded_at, key)`;
- `mean` — exact sum divided by count, quantized to `result_scale`;
- `median` — middle value, or the mean of the two middle values, quantized to
  `result_scale`;
- `percentage_difference_from_mean` — `(latest - mean) / mean × 100`, returned
  as percentage points quantized to `percentage_scale`; `None` when the
  historical sum is zero or fewer than two observations exist;
- `standard_deviation` — population standard deviation.

All derived rounding uses explicit `ROUND_HALF_UP` inside a local Decimal
context. Intermediate sums and ranges are not quantized. Mixed currencies raise
`MixedCurrencyError`; no FX conversion happens here.

## Confidence

Confidence is based only on eligible sample count:

| Condition | Confidence |
| --- | --- |
| `n < min_limited` | `insufficient_data` |
| `min_limited ≤ n < min_sufficient` | `limited_data` |
| `n ≥ min_sufficient` | `sufficient_data` |

A single observation is always insufficient. These labels are sample-size
heuristics, not statistical guarantees.

## Freshness

Freshness is separate from confidence:

- `latest_age = as_of - latest.observed_at`;
- `is_stale = max_age is not None and latest_age > max_age`.

No default maximum age exists. A stale result is labelled, not silently
discarded or treated as current.

## Volatility

`standard_deviation` is the **population** standard deviation:

```text
σ = sqrt( Σ(xᵢ - μ)² / n )
  = sqrt( n·Σxᵢ² - (Σxᵢ)² ) / (n · 10^S)
```

where values are converted to exact integers at a common decimal scale `S`.
The variance numerator is exact integer arithmetic. The square root uses a
local Decimal context with `ROUND_HALF_UP`, then quantizes to `volatility_scale`.
It is `None` for fewer than two observations.

## Comparable offers (A4.4)

`Offer` is an immutable offer fact with product, listing and retailer ids,
original `Money`, availability, condition, observation time, source and an
optional directed `ExchangeRateSnapshot`.

`ComparisonPolicy` requires:

- a target product id and an explicit set of approved equivalent product ids;
- a target currency;
- an explicit `as_of` time;
- a maximum observation age;
- allowed condition and availability values;
- an FX `FreshnessPolicy`;
- a comparison scale and rounding mode.

An offer is comparable only when:

- its product is the target or explicitly approved as equivalent;
- its condition and availability are allowed (`unknown` is used when absent);
- its observation is not stale or in the future;
- its price is already in the target currency **or** it carries a valid,
  fresh, correctly directed FX snapshot.

Product equivalence is never inferred from titles, prices or similar fields.
Different variants remain different products unless the caller explicitly
approves equivalence.

### FX conversion and provenance

- Same currency: no FX snapshot is needed.
- Different currency: the snapshot must be exactly `original -> target`.
- Reverse rates, wrong pairs and stale snapshots are rejected, never inverted.
- The original `Money` is preserved.
- `exact_comparison_price` keeps full Decimal precision.
- `comparison_price` is quantized once at the comparison boundary.
- Every converted result retains the FX snapshot used.

### Ranking

Comparable offers are ranked by:

1. exact converted price ascending;
2. observation time descending (fresher first);
3. listing id ascending;
4. retailer id ascending;
5. offer key ascending.

The ranking is deterministic but **the cheapest offer is not claimed to be the
best deal**: shipping, customs, condition, warranty and landed cost may differ.

### Exclusion reasons

Structured reasons include `different_product`, `condition_not_allowed`,
`availability_not_allowed`, `stale_observation`, `future_observation`,
`fx_missing`, `fx_wrong_pair`, `fx_stale`, `fx_timestamp_missing`,
`fx_timestamp_future` and `fx_timestamp_invalid`.

## Deal evaluation (A4.5)

`evaluate_deal(target, statistics=..., comparison=..., policy=...)` produces a
`DealEvaluation` with a verdict and separate historical and market evidence.

### Verdicts

- `excellent_value`
- `good_value`
- `fair_value`
- `overpriced`
- `insufficient_evidence`

Discounts are fractions of the benchmark: `0.10` means the target is 10% below
it. Default policy thresholds are:

| Discount | Verdict |
| --- | --- |
| `>= 0.20` | `excellent_value` |
| `>= 0.10` | `good_value` |
| `>= -0.05` | `fair_value` |
| `< -0.05` | `overpriced` |

These thresholds are explicit policy defaults, not universal market truth.
They are configurable and validated as `excellent > good > fair`.

### Historical benchmark

Uses the A4.3 median as the primary benchmark and reports the mean discount too.
It requires:

- matching offer/statistics currency;
- confidence at least `minimum_history_confidence` (default `limited_data`);
- a non-stale series unless `allow_stale_history` is set;
- a non-zero median.

The one-observation case is rejected by the confidence requirement.

### Market benchmark

Uses A4.4 comparable offers. The target must itself be comparable. Competitors
exclude the target, and the cheapest competitor is the primary benchmark while
the competitor median is reported. Excluded offers never enter the benchmark.
At least `min_market_offers` competitors are required (default 1).

The market discount is `(cheapest_competitor - target_comparison) / cheapest`.
This is a listing-price comparison, not a landed-cost comparison.

### Evidence and warnings

Evidence keeps history and market results separate: availability, reason,
benchmarks, discounts, counts, confidence, staleness and FX snapshots used.
Structured warnings include:

- `historical_unavailable`
- `market_unavailable`
- `historical_stale`
- `benchmarks_disagree`

When both benchmarks are available, the **most conservative** verdict is
reported; disagreements are exposed rather than blended into a score.

### Landed-cost integration

Landed cost is **not** part of A4.5. There is no safe common comparison snapshot:
A3 estimates are owner-scoped, may be partial or unavailable, and
`OfferComparison` carries no landed-cost field. Integrating them would require
an A3/A4 contract change, so it is deferred and documented rather than
approximated.

## Estimate comparability (A4.7)

`assess_estimate_comparability(estimate, target, policy)` is a pure contract
that checks whether one A3 estimate reference could support a target-only
landed-cost insight for one A4 offer. It does not load estimates, query the
database or authorize anyone.

`LandedCostEstimateReference` carries the facts needed by the caller:

- estimate and owner ids;
- listing/product ids;
- A3 status, line statuses, customs status, exact and display totals;
- display currency, creation time and as-of date;
- FX snapshots and rule references;
- optional quantity, destination, import regime, HS code and origin.

`TargetOfferContext` carries the A4 `Offer`, requester id and the same optional
scenario facts.

`ComparabilityPolicy` requires an explicit evaluation time, an estimate
`FreshnessPolicy`, an FX `FreshnessPolicy`, and booleans deciding whether
quantity, destination, regime, HS code and origin are required.

### Rejection reasons

Typed reasons include:

- `owner_mismatch`
- `listing_missing`, `listing_mismatch`
- `product_missing`, `product_mismatch`
- `quantity_missing`, `quantity_mismatch`
- `destination_missing`, `destination_mismatch`
- `regime_missing`, `regime_mismatch`
- `hs_missing`, `hs_mismatch`
- `origin_missing`, `origin_mismatch`
- `currency_unsupported`
- `estimate_not_complete`, `total_missing`
- `unknown_line`, `estimated_line`
- `customs_unresolved`
- `estimate_stale`, `estimate_future_timestamp`, `estimate_invalid_timestamp`
- `fx_missing_timestamp`, `fx_stale`, `fx_future_timestamp`, `fx_invalid_timestamp`

A result is `comparable` only when there are no reasons; `rejected` always has
at least one.

### Unknowns and completeness

Missing quantity is **unknown**, not inferred from matching listing ids. The
same applies to destination and other scenario fields: they are `None` until a
caller supplies them, and are rejected only when the policy requires them.

Comparable estimates require:

- `EstimateStatus.COMPLETE`;
- non-null exact and display totals;
- no `unknown` or `estimated` lines;
- resolved customs status;
- MAD display currency;
- required identity/scenario matches;
- fresh estimate and FX snapshots.

`exempt` and `not_applicable` lines are accepted as explicit resolved outcomes.

### Ownership boundary

Owner id is compared as context only. The pure domain function never decides
whether the requester may read the estimate. The application/service layer must
still perform the existing owner check. There is no admin bypass or shared
estimate access.

### FX

The estimate total is already MAD and is never reconverted. FX snapshots are
retained only as provenance, and their observation timestamps are checked
against the evaluation policy. No provider is called and no rate is inverted.

### Why competitor landed-cost comparison is not enabled

Competitor estimates are private to their owners. Current estimates also do not
establish quantity, destination or a shared import scenario, and production
FX/customs data may be empty. This contract therefore supports a future
**target-only** insight, not a landed-cost market ranking.

## Target-only landed-cost insight (A4.8)

`build_landed_cost_insight(target, estimate, policy)` turns an
already-authorized A4.7 comparison into a `LandedCostInsight`.

It returns:

- `available` only when the estimate is complete and comparable;
- `unavailable` with an explicit absence reason otherwise:
  - `estimate_not_provided`;
  - `comparability_rejected`.

A rejected insight keeps the complete `EstimateComparability` result,
including every typed reason. It does not collapse causes into one message.

Available insights carry:

- target offer key, listing id and product id;
- estimate id and estimate listing/product ids;
- original listing price and currency;
- exact MAD landed-cost total and display-rounded MAD total;
- estimate creation time and as-of date;
- FX snapshots and rule references;
- an exact `difference_from_listing_price` only when both sides are MAD.

The difference is a cost difference, **not** savings, discount, profit or
competitor advantage. The insight does not compare against competitor prices or
claim that landed cost is the final checkout amount or a customs declaration.

### Ownership boundary

The pure domain contract receives an already-loaded estimate reference. It does
not query the database or authorize the requester. The application layer must
perform the existing owner check before building it.

### Currency and precision

Only MAD landed-cost totals are supported. The total is never reconverted.
`exact_total` and `display_total` remain distinct, and the listing price keeps
its original currency. If the listing currency differs from MAD, the insight
warns and omits the difference.

### A4.5 isolation

`DealEvaluation`, `DealVerdict` and `evaluate_deal()` are unchanged. The insight
is an independent optional result and cannot alter price, market or historical
evidence.

A4.8 itself is domain-only; API integration is documented in A4.9 and frontend integration in A4.10. Competitor landed-cost comparison is not implemented.

## Owner-scoped insight API (A4.9)

`POST /api/v1/landed-cost/insights` composes the A4.7/A4.8 domain for an
authenticated user.

Request:

```json
{"estimate_id": "…", "target_listing_id": "…"}
```

The service:

1. loads the estimate with the existing owner-scoped repository;
2. returns 404 for another user’s estimate or an unknown id;
3. resolves the target listing from persisted catalogue data;
4. maps estimate snapshots and listing facts into domain references;
5. applies a server-controlled policy;
6. calls `build_landed_cost_insight()`;
7. returns the typed insight without persisting it.

Policy in A4.9:

- evaluation time: server clock (`datetime.now(UTC)`, injectable in tests);
- estimate and FX maximum age: `FX_MAX_AGE_SECONDS` (default 24 hours);
- quantity is **not** required because A3 does not model it; it stays unknown;
- destination, import regime, HS code and origin **are** required;
- target scenario values come from the persisted estimate snapshot;
- target offer price, currency, availability and condition come from the
  persisted listing, never the client.

The endpoint is authenticated and owner-scoped. Admin has no bypass. It does not
call FX/customs/shipping providers, recalculate the estimate, mutate snapshots or
cache private data in public catalogue responses. A4.5 deal evaluation is not
modified or recomputed.

## Frontend insight panel (A4.10)

The Catalogue → Offers listing card exposes **Landed-Cost Insight** for signed-in
users. The panel:

- loads the caller’s saved estimates (bounded to 50) but requests nothing
  automatically;
- lets the user select one estimate and explicitly press **Request insight**;
- calls `POST /landed-cost/insights` with only `estimate_id` and
  `target_listing_id`;
- ignores stale responses when the selection changes (request gate);
- shows loading, error/retry, available and unavailable states;
- renders every comparability rejection reason and structured warning;
- shows exact and display-rounded MAD totals separately;
- labels the listing-price difference as a cost difference, not savings;
- preserves FX and customs-rule provenance;
- clears private estimates and results on sign-out.

The panel is deliberately separate from deal evaluation. It displays no zero
total for unavailable evidence and makes no competitor landed-cost comparison.

It states that the result uses the saved estimate’s recorded assumptions,
quantity is not modelled by A3, scenario context may be missing or incompatible,
FX/customs configuration may prevent completeness, and the result is not a final
purchase price or customs declaration.

Manual verification steps:

1. Sign in and open Catalogue → Offers.
2. Press **Landed-Cost Insight**, select a saved estimate, press **Request
   insight**.
3. Verify available totals are labelled exact vs display-rounded, or every
   rejection reason is shown when unavailable.
4. Sign out and confirm the private totals and estimate list disappear.

## Limitations

- No API or frontend exposure yet.
- No trend classification.
- Deal verdicts are threshold-based heuristics, not a guarantee of value.
- Statistics are single-currency; comparison converts only through explicitly supplied directed FX snapshots.
- Offer comparison and deal evaluation do not include shipping, customs or landed cost; they use converted listing prices only.
- The target-only insight API and frontend panel exist, but there is no competitor landed-cost ranking.
- A3 estimates do not model quantity, and destination is optional; missing required context rejects comparability.
- No warranty, return-policy or seller-reputation evidence.
- Confidence is sample-size based, not a statistical significance claim.
- Availability/condition filtering is left to the caller.
- Legacy duplicates are preserved in storage but collapsed for statistics.
