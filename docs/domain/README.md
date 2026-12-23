# Normalization domain

Status: **Implemented** in `backend/app/domain/normalization/` (A2.2 text and
provenance, A2.3 identifiers and units, A2.4 attributes, completeness,
interpretation and variant view). It is **not wired** into any service, route or
database column yet.

This package is pure: standard library only, no database, cache, HTTP or LLM
imports. Every public object is a frozen slotted dataclass.

- [Provenance](#provenance)
- [Text](#text)
- [Identifiers](#identifiers)
- [GTIN claims and conflicts](#gtin-claims-and-conflicts)
- [Units and conversion](#units-and-conversion)
- [Attributes](#attributes)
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

## Attributes

The A2.4 attribute layer builds on the provenance and unit primitives. It remains
pure domain code.

### Values and definitions

| Object | Meaning |
| --- | --- |
| `AttributeKey` | Dotted lowercase key such as `storage` or `display.refresh_rate` |
| `AttributeValue` | One key, a non-empty tuple of canonical scalars, plus `raw_text` and `is_complete` metadata |
| `InvalidAttributeValue` | A rejected observation: key, raw text and reason. It is never a canonical value |
| `AttributeObservation` | `AttributeValue \| InvalidAttributeValue` |
| `AttributeMeasure` | Exact measurement for `MASS`, `FREQUENCY`, `ELECTRIC_CHARGE` or `POWER` |
| `AttributeUnit` | Units for `AttributeMeasure` only; disjoint from A2.3 `Unit` |
| `CategoricalValue` | Controlled-vocabulary term plus the original spelling |
| `Version`, `OperatingSystem`, `DisplayResolution` | Structured immutable values |
| `AttributeDefinition` | Kind, role, allowed scalar types and units, canonical unit, vocabulary, cardinality, completeness flag and numeric bounds |
| `AttributeRegistry` | Immutable category-scoped collection of definitions |
| `Vocabulary` | Immutable term set with explicit aliases; it may be open |
| `validate_attribute(value, definition)` | Returns `AttributeValidation`; it validates but never canonicalizes |

- Evidence state and payload type are independent. A concrete `AttributeValue` must
  validate; uncertain `AttributeValue` evidence is retained but never selected.
  `AttributeSet` limits `InvalidAttributeValue` evidence to `UNKNOWN` or
  `AMBIGUOUS`.
- `AttributeMeasure` uses exact rational factors (`g`/`kg`, `Hz`/`kHz`/`MHz`/`GHz`,
  `mAh`/`Ah`, `W`/`kW`) and never parses DATA or LENGTH tokens. Those remain A2.3
  `Quantity`.
- Definitions are category data. The generic engine names no category; the
  smartphone registry is one initial registry.

### AttributeSet

- `AttributeSet` is constructed with an `AttributeRegistry` (which participates in
  equality and hashing) and a tuple of entries.
- `from_observations()` groups evidence by payload key and resolves each group with
  the existing `Provenanced` implementation.
- Entries are unique, sorted by key and registry-validated. Evidence is sorted
  deterministically with explicit typed keys.
- It retains invalid, unknown, ambiguous and conflicting observations. It does not
  canonicalize, convert units or rewrite stored text.
- Access: `get`, `require`, `keys`, `valid_values`, `invalid_observations`.

### Completeness

- `build_completeness_report(attribute_set, policy=None)` returns an immutable
  `CompletenessReport`.
- `CompletenessPolicy` extends the registry-required keys, or replaces them with
  `ignore_registry_required=True`.
- `AttributeDiagnostics` keeps independent flags: selected value, resolution
  state, invalid payloads, `UNKNOWN` evidence, `AMBIGUOUS` evidence and
  `CONFLICTING` state.
- A required key is complete only with a selected `AttributeValue`, a concrete
  state and none of those flags. Optional keys never affect `is_complete`.
- An incomplete product is a report, not a construction failure.

### Multi-value interpretation

- `interpret_multi_value(left, right, key)` compares the selected values of two
  `AttributeSet`s as sets, using the definition from their registry.
- `SetRelation` is the structural fact (equal, subset, superset, overlap,
  disjoint). `MultiValueRelation` is the interpretation label, and
  `SemanticCompatibility` is a separate assessment.
- Single-valued attributes ignore `is_complete`: equal values are compatible,
  unequal values are contradictory.
- Multi-valued attributes use completeness: a subset with an incomplete smaller
  set is possibly compatible; with a complete smaller set it is a contradiction.
  Overlap and disjoint are contradictory when at least one side is complete and
  unresolved when both are incomplete.
- Missing, `UNKNOWN`, `AMBIGUOUS` or `CONFLICTING` observations are unresolved; a
  conflicting side is never compared even if it retained a value. Observations
  are never unioned and `Provenanced.state` is never rewritten.

### Variant signature view

- `build_variant_signature_view(attribute_set)` groups every registered key by
  `AttributeDefinition.role`.
- Each `VariantAttribute` exposes the key, role, original `Provenanced` record,
  selected value, state, invalid/unknown/ambiguous/conflict flags and evidence
  count.
- Groups are deterministic. The view does not decide identity or sufficiency;
  A2.5 owns matching.

### Normalized catalogue read projection

`GET /products/{id}/normalized` reconstructs the `AttributeSet` through
`AttributeEvidenceRepository.load_active()` and projects every registered key:
present entries keep their exact `ValueState`, while keys with no evidence are
reported as `missing`. Candidates are bounded distinct canonical values drawn
from valid evidence payloads; evidence records, sources and hashes are never
exposed. Identifier scalars are surfaced through the separate identifiers
section instead of the attribute list.

## Limitations

- No retailer-text extraction pipeline yet; observations must be supplied by a
  caller.
- Product matching is implemented in `app/domain/matching/`; see
  [Matching documentation](../matching/README.md). Normalization itself does not
  perform matching.
- Persistence and API wiring for normalization and matching exist under A2.6;
  see [Matching documentation](../matching/README.md). Retailer ingestion and
  the AI agent layer remain unimplemented.
- No canonicalization stage: `AttributeSet` does not convert values to canonical
  units, so equivalent measurements in different units remain distinct.
- No `VOLUME` dimension; bit units are unsupported and `parse_unit` resolves a
  single unit token.
- Brand alias resolution, color vocabularies and GTIN role assignment still need
  curated data from later stages.

See [Architecture](../architecture/README.md) for how the domain fits the
application and [Database](../database/README.md) for the current schema.
