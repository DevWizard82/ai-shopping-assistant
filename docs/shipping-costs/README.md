# Shipping, insurance and delivery costs

Status: **A3.5 explicit cost inputs implemented**. No live carrier or insurer
integration exists.

`backend/app/shipping/` provides validated logistics facts that convert into
A3.2 `CostDirective` objects. It does not decide customs valuation, duty bases
or VAT bases.

## Cost input model

`CostInput` is a frozen dataclass:

| Field | Meaning |
| --- | --- |
| `component` | `international_shipping`, `insurance` or `domestic_delivery` |
| `status` | `known`, `estimated`, `unknown`, `exempt` or `not_applicable` |
| `amount` | Original `Money` amount and currency, or `None` |
| `source` | Provenance such as a carrier or broker |
| `quote_reference` | Optional quote/provider identifier |
| `observed_at` | Timezone-aware quote observation time, or `None` |
| `shipment` | Optional `ShipmentContext` |
| `explanation` | Human-readable note |

Validation:

- only the three logistics components are accepted;
- amounts must be `Money`, non-negative, never floats;
- `known`/`estimated` require an amount;
- `unknown`/`exempt`/`not_applicable` must not carry an amount and require an
  explanation;
- timestamps must be timezone-aware;
- the original currency is preserved until FX conversion.

Unknown is never converted to zero.

## Shipment context

`ShipmentContext` carries:

- origin and destination country codes;
- optional origin/destination postal codes;
- optional shipment date.

It deliberately has no retailer-country, dispatch-country or product-origin
field: those are different facts and none substitutes for another. Package
weight and dimensions are omitted until a real quote contract requires them.

## Provider abstraction decision

No shipping/insurance provider protocol is introduced in A3.5.

Reasons:

- no live carrier or insurer integration is in scope;
- the explicit `CostInput` already carries amount, currency, source, quote
  reference, timestamp and conditions;
- a manual provider would only wrap the same tuple and add no behavior;
- a provider contract without a real external source would be speculative
  infrastructure.

A future carrier integration can implement a provider that returns a quote
which is then represented as a `CostInput`; it must distinguish provider
failure from no available quote and must never fall back to zero.

## A3.2 directive integration

`to_cost_directives()` maps:

| Input component | A3.2 component |
| --- | --- |
| `international_shipping` | `INTERNATIONAL_SHIPPING` |
| `insurance` | `INSURANCE` |
| `domestic_delivery` | `DOMESTIC_DELIVERY` |

Known and estimated statuses are preserved. Source and quote reference are
carried in directive provenance. Exempt and not-applicable inputs become explicit statuses. Generated directives never carry a rate or a basis.

Duplicate components are rejected.

## FX integration

Amounts stay in their original currency. Conversion happens only through the
existing A3.3 `ExchangeRates`/FX resolver when the A3.2 calculator runs. There is
no implicit `1:1` fallback and no currency conversion inside `CostInput`.

## Separation from customs valuation

Shipping, insurance and delivery are **facts**. Whether a fact enters the
customs value, duty base or VAT base is decided by verified A3.4 rules and
explicit A3.2 bases. This package never infers that decision.

## Limitations

- No live shipping, insurance or delivery provider.
- No persisted quotes or provider history.
- No automatic address validation or logistics management.
- No customs valuation or tax rules.
- No API route or frontend integration.
