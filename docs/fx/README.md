# Foreign exchange

Status: **A3.3 FX abstraction implemented**. No live exchange-rate provider and
no persistent FX history exist yet.

The package `backend/app/fx/` is application-level and framework-free. It wraps
the A3.2 landed-cost domain without changing `Money` or the calculator.

## Directed-rate semantics

Every rate is explicitly directed:

```text
1 base currency = rate quote currency
```

`ExchangeRate(base, quote, rate)` never infers the inverse. A provider asked for
`EUR/MAD` must return `EUR/MAD`; returning `MAD/EUR` is an invalid response.
Missing rates are never treated as `1:1`.

Rates are positive, finite `Decimal` values. Floats, zero, negative, NaN and
Infinity are rejected.

## Provider contract

```python
class ExchangeRateProvider(Protocol):
    async def get_rate(self, base: str, quote: str) -> ExchangeRate | None: ...
```

- Return an `ExchangeRate` for the exact directed pair.
- Return `None` when the pair is unavailable.
- Raise on provider failure; an unavailable pair must not look like a failure or
  vice versa.
- Preserve the source and observation timestamp when known.
- Never invert or invent a rate.

The async shape allows a future HTTP-backed provider without changing callers.

## Manual/static provider

`ManualExchangeRateProvider` is backed by the immutable
`ExchangeRates` set from the landed-cost domain.

```python
provider = ManualExchangeRateProvider(
    (
        ExchangeRate("EUR", "MAD", Decimal("10.8500"), source="manual"),
        ExchangeRate("USD", "MAD", Decimal("9.2000"), source="manual"),
    )
)
```

Configured rates are validated on construction. Duplicate directions are
rejected. `provider.rates` is immutable, and returned `ExchangeRate` objects are
frozen dataclasses. No production rates are shipped.

## Snapshots

`ExchangeRateSnapshot` captures the exact FX information used by a calculation:

| Field | Meaning |
| --- | --- |
| `base`, `quote` | Directed currency pair |
| `rate` | Exact `Decimal` |
| `source` | Rate source, when supplied |
| `observed_at` | Provider observation time, timezone-aware or `None` |
| `captured_at` | When this application captured the snapshot |
| `provider_id` | Provider identifier for reproducibility |
| `metadata` | Immutable ordered key/value tuple |

`to_exchange_rate()` reconstructs the A3.2 `ExchangeRate` without contacting the
provider. `to_dict()` and `to_json()` provide deterministic serialization with
the rate as a decimal string. Timestamps are ISO-8601 with offsets.

Snapshots are frozen dataclasses. No database model or migration exists yet.

## Freshness policy

`FreshnessPolicy(max_age=...)` has no default maximum age; the caller must choose
one from the source's update cadence.

- Missing observation timestamps are rejected by default
  (`on_missing_timestamp=TimestampPolicy.REJECT`).
- Future timestamps are rejected by default
  (`on_future_timestamp=TimestampPolicy.REJECT`).
- Both can be explicitly accepted.
- Comparisons require timezone-aware datetimes.
- A rate exactly at `max_age` is accepted; anything older is stale.
- Stale rates are never silently accepted.

`FreshnessDecision` reports `fresh`, `stale`, `missing_timestamp`,
`future_timestamp` or `invalid_timestamp`, plus `accepted`, `reason` and `age`.

The resolver takes an injectable clock; tests never depend on the real clock.

## Resolver and error behavior

`FxRateResolver.resolve(base, quote)`:

1. validates the requested currency pair;
2. asks the provider for the exact directed pair;
3. validates the returned object and pair;
4. applies the freshness policy at the injected current time;
5. returns an immutable snapshot, or raises.

| Error | Meaning |
| --- | --- |
| `ExchangeRateUnavailableError` | Provider returned `None` for the pair |
| `ExchangeRateProviderError` | Provider failed; unexpected exceptions are wrapped |
| `InvalidExchangeRateError` | Wrong pair, non-rate result, invalid rate data, or same-currency request |
| `ExchangeRateFreshnessError` | Freshness policy rejected the rate; carries the decision |
| `InvalidTimestampError` | The injected clock returned a naive timestamp |

Same-currency requests are rejected here because no FX rate is needed; the A3.2
calculator handles identical currencies directly.

## Future live provider

A live provider can implement the same protocol by fetching a directed quote,
returning `ExchangeRate` with `source` and `as_of`, and raising
`ExchangeRateProviderError` on transport failures. It must still avoid implicit
inversion and must go through the freshness policy and snapshot resolver.

## Limitations

- No live external FX API.
- No standalone FX history table; FX snapshots are embedded in persisted landed-cost estimates.
- No scheduled rate updates.
- No caching.
- No API route or frontend integration.
- No Moroccan customs exchange-rate source.
