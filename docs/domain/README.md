# Normalization domain

Status: **Implemented** in `backend/app/domain/normalization/` (A2.2 text and
provenance, A2.3 identifiers and units). It is **not wired** into any service,
route or database column yet.

This package is pure: standard library only, no database, cache, HTTP or LLM
imports. Every public object is a frozen slotted dataclass.

- [Provenance](#provenance)
- [Text](#text)
- [Identifiers](#identifiers)
- [GTIN claims and conflicts](#gtin-claims-and-conflicts)
- [Units and conversion](#units-and-conversion)
- [Limitations](#limitations)

---

## Provenance

| Object | Meaning |
| --- | --- |
| `ValueState` | `EXPLICIT`, `EXTRACTED`, `MANUAL`, `MISSING`, `UNKNOWN`, `AMBIGUOUS`, `CONFLICTING` |
| `SourceKind` | `PRODUCT_FIELD`, `LISTING_TITLE`, `LISTING_FIELD`, `MANUAL` |
| `SourceRef` | Where a value came from: kind, field, optional listing UUID, optional text span |
| `Evidence[T]` | One source claiming one value, with its state and `SourceRef` |
| `Provenanced[T]` | All evidence for one attribute plus the resolved value and state |

- A `SourceRef` text span is a half-open `[start, end)` in **Python character
  offsets** (Unicode code points), not byte offsets.
- `SourceRef` belongs exclusively to `Evidence`. Value objects never embed one.
- `Evidence.value` must be **deeply immutable**: `None`, `bool`/`int`, `str`,
  `Decimal`, `UUID`, an `Enum` member with an allowed value, a tuple or frozenset
  of allowed values, or a frozen dataclass whose fields are allowed. Hashability
  alone is not enough; arbitrary hashable-but-mutable objects are rejected.
- `Provenanced` applies `MANUAL > EXPLICIT > EXTRACTED`. A unique highest-priority
  value is selected. A tie at the highest priority yields `CONFLICTING` with no
  value. Lower-priority disagreements keep the selected value but still yield
  `CONFLICTING`; `disagreements` and `alternatives` expose the losing evidence.
- When `Provenanced.value` is set and the state is `CONFLICTING`, the value won on
  precedence and downstream code must inspect the state. When the value is
  `None`, no value could be selected.
- `CONCRETE_STATES` (explicit, extracted, manual) are the only evidence states
  that carry claims. `UNKNOWN` and `AMBIGUOUS` evidence is retained but never
  treated as a competing value. `MISSING` means no evidence at all.

## Text

`NormalizedText` keeps three representations:

| Field | Content |
| --- | --- |
| `original` | The exact input string, untouched |
| `display` | NFKC, NBSP/zero-width cleanup, collapsed whitespace, conservative punctuation spacing; case and accents preserved |
| `match_key` | casefolded, accent-folded, tokenized comparison key |

The match key is a **candidate-search aid, never proof of identity**. Notable
rules:

- `+` becomes the token `plus`: `iPhone 15+` and `iPhone 15 Plus` share a key,
  `iPhone 15` does not.
- Decimal numbers stay whole (`6.7` is never `6 7` or `67`); a French decimal
  comma is treated as a decimal point.
- Letter/digit runs are split consistently: `S25` and `S 25` both become `s 25`;
  `256GB` and `256 GB` both become `256 gb`.
- Only documented French/English retail noise words are removed, and only from
  the match key. Words that can change a model or brand (`plus`, `pro`, `max`,
  `ultra`, `new` in "New Balance") are kept.

## Identifiers

| Type | Owner | Identity (equality) | Metadata (not compared) |
| --- | --- | --- | --- |
| `Gtin` | Variant | Canonical 14-digit GTIN | `original`, `source_format` |
| `Mpn` | Variant | `normalized` + `manufacturer_key` | `original` |
| `Asin` | Listing | `value` + `marketplace_domain` | `original` |
| `RetailerSku` | Listing | `value` + `retailer_id` | `original` |
| `InvalidIdentifier` | — | Rejected attempt, never identity | — |

- GTIN-8, UPC-A, EAN-13 and GTIN-14 are validated with the GS1 Mod-10 check
  digit and canonicalized to GTIN-14 by zero-padding. Different notations of the
  same code are equal.
- MPNs are never globally unique. `Mpn.is_match_eligible` requires a
  manufacturer scope; `identity_key` is the structured tuple
  `("mpn", manufacturer, normalized)` or `None`. Eligibility is a scoped signal,
  not proof of identity.
- ASINs are validated by format only; no lookup proves the product exists.
  Marketplace scope is part of equality.
- Retailer SKUs are opaque: only surrounding whitespace is trimmed. Internal
  whitespace, case and punctuation are preserved. Retailer-specific rules belong
  to an adapter outside the domain.
- `ProductListing.external_id` stays untyped and is never inferred to be an
  ASIN or SKU.

## GTIN claims and conflicts

`VariantIdentifiers` represents a multi-valued identifier set:

- `gtin_claims`: one `GtinClaim` per distinct `(GTIN, role)`; each claim keeps
  every supporting `Evidence`.
- `mpn_claims`: one `MpnClaim` per distinct `(manufacturer scope, normalized)`.
- `candidates`: `AMBIGUOUS` evidence for uncommitted readings of a span.
- `rejected`: `UNKNOWN` evidence for invalid identifiers.
- `gtin_conflicts`: derived only when different GTINs share the **same known
  role** (`unit`, `multipack`, `case`). No GTIN is chosen as a winner.

Distinct GTINs are not automatically a conflict. Unit and multipack GTINs
coexist; unknown-role GTINs coexist without a conflict because there is no basis
for saying they describe the same slot. Family/variant/packaging resolution is
deferred to A2.5.

## Units and conversion

| Dimension | Base unit | Supported units |
| --- | --- | --- |
| `DATA` | byte | `B`, `KB`, `MB`, `GB`, `TB`, `KiB`, `MiB`, `GiB`, `TiB` |
| `LENGTH` | millimetre | `mm`, `cm`, `m`, `in` |

- Factors are exact rationals: decimal data units are powers of 10, binary units
  powers of 2, and `1 in = 127/5 mm` (`25.4 mm`).
- `GB ≠ GiB` and `TB ≠ TiB`. They are never relabeled.
- `parse_unit` resolves aliases (`o`, `Ko`, `Mo`, `Go`, `To`, `Kio`, `Mio`,
  `Gio`, `Tio`, plus lowercase French octet forms). `"` and `″` become inches
  only with an explicit `LENGTH` dimension; otherwise they are `UNKNOWN`. `Mb`,
  `Gb`, `Tb` and other lowercase-`b` bit symbols are never bytes (`K`, `M`, `G`,
  `T` alone are also `UNKNOWN`).
- `Quantity` requires a finite `Decimal` amount; floats, `NaN` and infinities are
  rejected. Zero and negative amounts are allowed at this primitive level.
  `original_unit` is preserved but excluded from equality and hashing.
- `Quantity.to()` uses exact rational arithmetic. A terminating result is
  returned exactly. A non-terminating result (for example `mm → in`) raises
  `InexactConversionError` unless `precision` is supplied.
- `precision` means **decimal places**, from 0 to 30 inclusive. Explicit
  precision on a terminating conversion is ignored: the exact result is kept.
- `ConversionResult` records `exact`, and for rounded results both `precision`
  and `rounding` (`HALF_UP`, `HALF_EVEN`, `DOWN`, `UP`). Inconsistent results
  cannot be constructed.
- Conversion never reads or modifies the ambient decimal context.

## Limitations

- No category attribute registry or specification extraction (A2.4).
- No family/variant resolution or product matching (A2.5).
- No persistence, schema columns, services or API endpoints (A2.6).
- Bit units, mass units and full-text quantity parsing are not implemented;
  `parse_unit` resolves a single unit token.
- Brand alias resolution, color vocabularies and GTIN role assignment need
  curated data from later stages.

See [Architecture](../architecture/README.md) for how the domain fits the
application and [Database](../database/README.md) for the current schema.
