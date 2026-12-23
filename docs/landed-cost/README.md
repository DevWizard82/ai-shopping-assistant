# Landed-cost domain

Status: **A3.2 deterministic core implemented**. This document describes the
policy-free calculation foundation in `backend/app/domain/landed_cost/`.

It does **not** mean the application can calculate real Moroccan import taxes.
No Moroccan customs duty, VAT, exemption or fee rate is implemented.

## Package layout

| Module | Contents |
| --- | --- |
| `components.py` | `CostStatus`, `CostComponent`, `RuleReference`, `MissingRequirement`, `CostLine` |
| `directives.py` | `CostDirective` |
| `exchange.py` | `ExchangeRate`, `ExchangeRates`, `MissingExchangeRateError` |
| `rounding.py` | `RoundingPolicy` |
| `results.py` | `EstimateStatus`, `LandedCostEstimate` |
| `calculator.py` | `LandedCostCalculator`, `CALCULATOR_VERSION` |

The package imports only the standard library and `app.domain.money.Money`. It
has no FastAPI, SQLAlchemy, Redis, network or provider dependency.

## Value objects

### Cost statuses

| Status | Meaning |
| --- | --- |
| `known` | An explicit amount or percentage result from resolved inputs |
| `estimated` | A resolved amount that depends on an estimate |
| `unknown` | Required information is missing; no amount is fabricated |
| `exempt` | A rule explicitly grants a zero charge |
| `not_applicable` | A rule determines the component does not apply |

`exempt` and `not_applicable` lines carry an explicit zero amount and an
explanation. `unknown` lines never carry an amount.

### Cost components

`item`, `international_shipping`, `insurance`, `customs_duty`, `import_vat`,
`other_taxes_fees`, `clearance_handling`, `domestic_delivery`.

### Cost directive

A `CostDirective` is a trusted instruction for one line:

- fixed amount (`amount`), or
- percentage (`rate`) over an explicit `basis` of already-calculated components;
- status, rule reference, explanation and provenance.

Exemptions and not-applicable results carry no amount or rate and require an
explanation. Negative amounts and rates are rejected.

### Exchange rates

`ExchangeRate(base, quote, rate)` means **`1 base = rate quote`**. Direction is
part of the value and is never inverted implicitly. `ExchangeRates` is an
immutable set of directed rates; a missing direction raises
`MissingExchangeRateError`.

### Rounding

`RoundingPolicy(scale=2, rounding=ROUND_HALF_UP)` is applied only at an explicit
boundary. `apply()` runs under a local Decimal context sized for the amount, so
it neither depends on nor mutates the caller's context.

## Calculation semantics

For each directive, in the supplied order:

1. Fixed amounts are converted to the display currency with an explicit rate.
2. Percentage charges sum their explicit basis components.
3. If any basis component is unknown, the percentage line is unknown.
4. If any basis component is estimated, the percentage line is estimated.
5. Exempt and not-applicable basis components contribute their explicit zero.
6. A zero percentage rate produces an explicit zero amount.

The item price is always the first line. It must be convertible to the display
currency for a total to be available.

## Complete, partial and unavailable

| Estimate status | Meaning | `total` |
| --- | --- | --- |
| `complete` | Every line is known, exempt or not applicable; no estimates | Quantized complete total |
| `partial` | At least one line is unknown or estimated | Quantized known-plus-estimated subtotal, explicitly not complete |
| `unavailable` | The item itself cannot be converted | `None` |

`known_subtotal` and `estimated_subtotal` are kept separately. An unknown
required component is excluded from the total and listed in `missing`; it is
never treated as zero. `is_complete` is true only for `complete`.

`exact_total` preserves full Decimal precision; `total` is the same value
quantized by the rounding policy.

## Precision and rounding

- Decimal arithmetic only; floats are rejected by `Money` and by landed-cost
  validation.
- Intermediate amounts are not quantized.
- `Money` addition, subtraction and rate multiplication are exact and do not
  read the ambient Decimal context.
- `RoundingPolicy` defaults to 2 decimal places and `ROUND_HALF_UP` for MAD
  display.
- Rates are stored as `Decimal` fractions (for example `0.20` for 20%), not as
  floats or formatted percentages.

## Illustrative example

These are **test fixtures**, not Moroccan rates:

```text
item:        EUR 100.00 × 10.8500 = MAD 1085.00
shipping:                         MAD   50.00
insurance:                        MAD   10.00
customs value:                    MAD 1145.00
duty at illustrative 10%:          MAD  114.50
VAT base:                         MAD 1259.50
VAT at illustrative 20%:           MAD  251.90
total:                            MAD 1511.40
```

## Application integration (A3.6)

- `POST /api/v1/landed-cost/estimates` calculates and persists an estimate for
  one listing.
- `GET /api/v1/landed-cost/estimates/{id}` returns the caller's estimate.
- `GET /api/v1/landed-cost/estimates?skip=&limit=` lists the caller's estimates.

Each `landed_cost_estimates` row stores the original item price, logistics
inputs, HS/origin/regime facts, as-of date, FX snapshots actually used, rule IDs
and versions, calculator version, rounding policy, all cost lines, missing
requirements and exact/quantized totals. The JSON snapshots are the authoritative
exact record; summary `NUMERIC` columns are query conveniences.

Historical estimates are never recomputed. Changing a listing price, FX rate or
rule does not alter a stored estimate. `calculator_version` records which A3.2
semantics produced it; if a future version cannot reproduce an old estimate, the
version field is the explicit signal rather than silently recomputing with newer
semantics.

The production customs registry is empty, so duty and VAT lines are `unknown`
and estimates are `partial` (or `unavailable` when the item cannot be
converted). See [Customs and tax rules](../customs-rules/README.md).

## Policy boundary

The calculator does not know about Morocco, HS codes, customs valuation,
preferential origin, import regimes or tax law. A later application layer must
resolve approved, versioned rules and supply them as directives. The public
frontend must never supply duty or VAT rates. The A3.4 registry and its legal
limitations are documented in [Customs and tax rules](../customs-rules/README.md).

## Limitations

- No Moroccan customs or tax rules.
- No live FX provider; only explicitly supplied directed rates. FX snapshots are
  embedded in each estimate, not kept in a separate rate-history table. The A3.3
  abstraction is documented in [Foreign exchange](../fx/README.md).
- No HS classification or product-origin model.
- The Expo frontend can create and reopen estimates and shows their persisted history; there is no dedicated estimate-review workflow beyond that.
- No live shipping-quote provider; explicit logistics cost inputs are documented
  in [Shipping and delivery costs](../shipping-costs/README.md).
