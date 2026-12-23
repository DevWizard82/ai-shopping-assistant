# Matching domain

Status: **Implemented** in `backend/app/domain/matching/` (A2.5), with unit and
integration tests. It is **not wired** into a service, route or database column.

The matching domain compares two product candidates and decides whether they are
the same family, the same variant, or the same product. It is deterministic,
category-agnostic and pure: no database, HTTP, cache or LLM imports.

- [Pipeline](#pipeline)
- [Family matching](#family-matching)
- [Variant matching](#variant-matching)
- [Product orchestration](#product-orchestration)
- [Domain contracts](#domain-contracts)
- [Public API examples](#public-api-examples)
- [Limitations](#limitations)

---

## Pipeline

```mermaid
flowchart LR
    C[MatchCandidate] --> F[match_family]
    P[MatchPolicy] --> F
    F --> FR[FamilyMatchResult]
    FR --> V[match_variant]
    C --> V
    P --> V
    V --> VR[VariantMatchResult]
    FR --> PR[match_product]
    VR --> PR
    PR --> R[ProductMatchResult]
```

A candidate is an `AttributeSet` (validated observations) plus
`VariantIdentifiers` (GTIN and MPN claims) and an optional per-candidate MPN
level. `MatchPolicy` carries every configurable rule; one policy is shared by
all stages.

## Family matching

```mermaid
sequenceDiagram
    participant Caller
    participant P as match_product
    participant F as match_family
    participant V as match_variant
    Caller->>P: left, right, policy
    P->>F: match family
    F-->>P: FamilyMatchResult
    alt family MATCH or POSSIBLE_MATCH
        P->>V: match variant within family
        V-->>P: VariantMatchResult
    else terminal family outcome
        Note over P: variant is None
    end
    P-->>Caller: ProductMatchResult
```

- `FamilyKey` is a diagnostic fingerprint of resolved `IDENTITY` attributes.
  It includes category, canonical token tuples, unresolved keys and its
  registry; GTIN and MPN never enter it. `is_complete` requires at least one
  component and no unresolved key.
- Shared GTIN is strong family evidence; a **different** GTIN is neutral at
  family level, because variants of one family have different GTINs.
- Shared manufacturer-scoped MPN is strong family support. A different MPN is
  only a weak negative at `FAMILY` level and neutral otherwise.
- Brand mismatch is decisive by default (`brand_mismatch_is_decisive`);
  model mismatch is not (`model_mismatch_is_decisive`).

The frozen F1–F16 rules are evaluated in order, first match wins:

| Rules | Meaning |
| --- | --- |
| F1 | Category mismatch → `NO_MATCH` |
| F2–F3 | GTIN support → `CONFLICT` with identity contradiction, else `MATCH` |
| F4–F6 | MPN support → `CONFLICT`, `MATCH` or `POSSIBLE_MATCH` |
| F7–F10 | Brand mismatch branches |
| F11–F13 | Model mismatch branches |
| F14–F16 | Brand/model support, single support, default `INSUFFICIENT_INFORMATION` |

## Variant matching

- `VariantKey` is a family-scoped fingerprint of resolved
  `VARIANT_DEFINING` attributes. It inherits registry identity from its
  `FamilyKey`, stores no identifiers, and `is_complete` is **structural
  completeness only** - not proof that the variant is identifiable.
- GTIN roles are compared in `UNIT → MULTIPACK → CASE` order. The first role
  present on both sides decides; a higher role blocks fallback even when
  negative or conflicting.
- A shared `UNIT` GTIN is decisive positive evidence. A shared `MULTIPACK` or
  `CASE` GTIN is strong, not decisive.
- A claim is **reliable** only when at least one supporting `Evidence` record is
  concrete (`EXPLICIT`, `EXTRACTED` or `MANUAL`). Unreliable claims never create
  positive or negative identity evidence.
- MPN identity is manufacturer-scoped. The shared authority level is the
  conservative minimum (`UNKNOWN < FAMILY < VARIANT`); only a shared
  `VARIANT`-level MPN can establish variant identity. Unscoped MPNs are ignored.
- Attribute discriminators come from `VariantDiscriminatorPolicy`: mandatory
  keys (registry defaults when `None`, explicitly none when `()`), optional
  keys and a threshold. `ATTR-` always beats threshold satisfaction.

The frozen V1–V21 rules are evaluated in order, first match wins:

| Rules | Meaning |
| --- | --- |
| V1–V4 | Attribute contradiction; conflicts with positive identifiers first |
| V5–V6 | GTIN positive: `CONFLICT` with variant MPN negative; `UNIT` → `MATCH`, other role → `POSSIBLE_MATCH` |
| V7–V11 | GTIN negative interactions |
| V12 | GTIN conflict plus attribute/MPN support → `POSSIBLE_MATCH` |
| V13–V17 | Variant-level MPN rules |
| V18–V21 | Attribute-based `MATCH`, optional downgrade, partial, default |

## Product orchestration

```mermaid
flowchart TB
    F{Family outcome}
    F -->|NO_MATCH| D[DIFFERENT_FAMILY]
    F -->|INSUFFICIENT_INFORMATION| U[UNCERTAIN]
    F -->|CONFLICT| X[CONFLICT]
    F -->|MATCH or POSSIBLE_MATCH| V{Variant outcome}
    V -->|CONFLICT| X
    V -->|MATCH| M{Family MATCH?}
    M -->|yes| S[SAME_PRODUCT]
    M -->|no| U
    V -->|NO_MATCH| N{Family MATCH?}
    N -->|yes| SF[SAME_FAMILY_DIFFERENT_VARIANT]
    N -->|no| U
    V -->|POSSIBLE_MATCH or INSUFFICIENT| U
```

```python
def match_product(left, right, *, policy=None) -> ProductMatchResult
```

- One policy instance is used for both stages.
- Family matching always runs first; variant matching runs only for family
  `MATCH` or `POSSIBLE_MATCH`.
- `ProductMatchResult.relation` is derived, never supplied.
- `POSSIBLE_MATCH` family plus variant `MATCH` is `UNCERTAIN`, not
  `SAME_PRODUCT`: a variant match cannot upgrade an unestablished family to
  product identity.

`OverallRelation` values: `SAME_PRODUCT`, `SAME_FAMILY_DIFFERENT_VARIANT`,
`DIFFERENT_FAMILY`, `UNCERTAIN`, `CONFLICT`.

## Domain contracts

- **Evidence reliability** follows the existing concrete-state aggregation:
  any concrete evidence record makes a claim reliable; mixed reliable and
  unreliable records are reliable.
- **Duplicate identical GTIN claims are rejected** by `VariantIdentifiers`
  construction for the same canonical GTIN and role; duplicate MPN claims are
  rejected for the same manufacturer scope and normalized value.
- **Multiple evidence records for one identifier** belong in that claim's
  `evidence` tuple, not in duplicate claims.
- **Multiple distinct GTIN claims for a role** produce conflict, never a
  positive signal.
- **Unscoped MPN claims** never establish variant identity.
- **`VariantKey` structural completeness** and **policy discriminator
  requirements** are distinct: a complete key can still be insufficient, and
  an incomplete key can still match through a reliable GTIN.
- **Unresolved attributes** are missing, unknown, ambiguous, conflicting or
  incomparable keys. Resolved contradictions are not unresolved.
- `MatchOutcome` distinguishes `MATCH`, `POSSIBLE_MATCH`, `NO_MATCH`,
  `INSUFFICIENT_INFORMATION` and `CONFLICT`; there is no numeric confidence
  score.

## Public API examples

These examples run against the current implementation.

```python
from app.domain.matching import (
    build_family_key,
    build_variant_key,
    match_family,
    match_product,
    match_variant,
)
from app.domain.matching.policy import MatchPolicy, VariantDiscriminatorPolicy
from app.domain.matching.signals import MatchCandidate
from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import AttributeKey, AttributeValue
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.values import Evidence, SourceKind, SourceRef

def observation(key: str, text: str) -> Evidence:
    return Evidence(
        value=AttributeValue(AttributeKey(key), (NormalizedText(text),)),
        state="explicit",
        source=SourceRef(kind=SourceKind.LISTING_TITLE, field="title"),
    )

attributes = AttributeSet.from_observations(
    SMARTPHONE_REGISTRY,
    (observation("brand", "Samsung"), observation("model", "Galaxy S25")),
)
candidate = MatchCandidate(attributes=attributes)

policy = MatchPolicy(
    brand_keys=(AttributeKey("brand"),),
    model_name_keys=(AttributeKey("model"),),
    variant=VariantDiscriminatorPolicy(
        mandatory_keys=(AttributeKey("storage"),)
    ),
)

family_key = build_family_key(attributes)
family = match_family(candidate, candidate, policy=policy)
variant_key = build_variant_key(attributes, family.left_family_key)
variant = match_variant(candidate, candidate, family=family, policy=policy)
product = match_product(candidate, candidate, policy=policy)
```

## API integration

Implemented in `backend/app/api/routes/normalization.py` and
`backend/app/api/routes/matching.py` (A2.6.5), with schemas in
`app/schemas/` and explicit mappers in `app/api/mappers/`.

| Method | Path | Authorization | Purpose |
| --- | --- | --- | --- |
| `POST` | `/api/v1/products/{product_id}/normalize` | `curator` or `admin` | Normalize one product and activate a generation |
| `POST` | `/api/v1/matching/product` | Any authenticated active user | Compare two persisted products |

The normalization endpoint accepts **no** client body: normalization version,
rules rank, recovery reason and downgrade controls are server-controlled.
The matching request is only:

```json
{"left_product_id": "…", "right_product_id": "…"}
```

Matching policy, thresholds and registries are resolved server-side from the
category; clients cannot supply or override them.

### Error status behavior

| Status | Cause |
| --- | --- |
| 401 | Missing or invalid token, or an inactive user |
| 403 | Normalization requested by a non-curator |
| 404 | Product not found |
| 409 | Normalization generation CAS conflict (safe observed/current context) |
| 422 | Unsupported category or request validation failure |
| 500 | Unexpected internal error, with no leaked details |

### Transactions and caching

- `NormalizationService` owns commit and rollback. The route does not open a
  second transaction.
- Product cache entries are invalidated only after a successful commit.
- Matching is read-only: it never commits, writes, or invalidates caches.

### Incomplete evidence

Sub-results use `MatchOutcome.INSUFFICIENT_INFORMATION`; the product-level
`OverallRelation` uses `UNCERTAIN`. There is no product-level
`INSUFFICIENT_INFORMATION` value. Incomplete evidence still returns HTTP 200.

### Identifier evidence batching

`ProductIdentifierRepository.load_active_many()` reconstructs identifiers for
several products with four bounded SELECTs: product generations, active claims,
active claim evidence, and active rejected observations.

### Rate limiting

No rate-limiting infrastructure exists in this repository. Both endpoints are
bounded per request, and matching requires authentication, but there is no
per-user quota. A future stage should add limits at the API/deployment layer
without changing the domain contracts.

### Recovery and downgrade

Rank downgrade authorization is internal to the service
(`RankDowngradeAuthorizer`). No endpoint or request field exposes it. A future
administrative recovery API would need explicit authorization and audit design
first.

### Catalogue write authorization

Existing catalogue write endpoints (products, retailers, listings, price
history) remain public for frontend compatibility. This is a known security
concern and is **not** changed here; it requires a coordinated frontend and
authorization redesign.

## Limitations

- No persistence for `FamilyKey` or `VariantKey`; both are diagnostic only.
- No listing matching (retailer SKU/ASIN remain listing-level).
- No candidate generation or blocking at catalogue scale.
- Conflicting identifier resolutions without retained claims cannot be
  distinguished from missing claims.
- Manufacturer and brand alias resolution is not implemented.
- Product revisions and regional editions rely on policy rather than a
  dedicated model.

See [Domain documentation](../domain/README.md) for normalization and
[Architecture](../architecture/README.md) for how the domain fits the
application.
