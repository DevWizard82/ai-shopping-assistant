# Customs and tax rule registry

Status: **A3.4 registry infrastructure implemented**. No production calculation
rule is active. The calculator remains an estimate, **not** a customs
declaration or a legal guarantee.

## Architecture

`backend/app/customs/` is framework-free:

| Module | Contents |
| --- | --- |
| `rules.py` | `CustomsRule`, `CalculationSpec`, `SourceReference`, `RuleQuery`, `RuleResolution`, statuses, errors |
| `registry.py` | `CustomsRuleRegistry` storage and verified-rule resolution |
| `data.py` | Production rule data; deliberately empty |
| `__init__.py` | Public exports |

The registry produces trusted A3.2 `CostDirective` objects. It does not
classify products, fetch legal data, persist anything, or expose an API.

## Rule identity and lifecycle

A rule is identified by `rule_id` plus `version`. Both are immutable once the
`CustomsRule` is constructed.

```text
draft ──> verified ──> superseded
   │          │
   └──────────┴──────> withdrawn
```

- `draft`: exists for review, never usable for calculation.
- `verified`: usable only when effective and all conditions match.
- `superseded`: historical, never usable.
- `withdrawn`: historical, never usable.

A correction creates a **new version**; the registry never rewrites an older
version. A verified rule must carry an explicit `CalculationSpec`.

## Provenance

Every rule requires a `SourceReference` with:

- official title;
- absolute HTTP(S) URL;
- publisher;
- retrieval date;
- optional publication date, provision/article and notes.

`retrieved_at` cannot precede `published_at`. Test fixtures use
`example.invalid` and are not production sources.

## Effective dates

`effective_from` is inclusive and `effective_until` is exclusive:

```text
effective_from <= as_of < effective_until
```

`effective_until=None` means open-ended. An end date must be after the start.

## Scenario matching

`RuleQuery` carries only explicit facts:

- jurisdiction (default `MA`);
- `import_regime` (`personal` or `commercial`, required);
- `as_of` date;
- optional exact HS classification;
- optional country of origin;
- optional component filter.

Matching is exact:

- HS code must equal the rule’s reference exactly; prefixes are not expanded.
- A rule with an origin condition matches only an equal provided origin.
- A rule with an import-regime condition matches only that regime.
- Empty origin conditions mean the rule states no origin condition, not that
  every origin is legally equivalent.

The resolver **raises** `MissingClassificationError` when a verified,
otherwise applicable rule needs an HS code and the query has none.

It **raises** `AmbiguousRuleError` when two verified rules apply to the same
cost component.

It **raises** `RuleDependencyError` when percentage bases form a cycle.

Otherwise it returns either resolved directives or an explicit unsupported
outcome with reasons. It never falls back to a different rule.

## Generated directives

Only verified, effective, matching rules with a calculation generate
directives.

- Percentage: explicit `rate` and explicit `basis` components.
- Fixed amount: explicit `Money` amount.
- Exempt / not applicable: explicit status and explanation.

Every directive keeps a `RuleReference(rule_id, version, source_url)` and a
provenance string containing the publisher, title and provision. Percentage
directives are ordered after the components they use as a basis, so the A3.2
calculator can resolve them in one pass.

## Verified production rules included

**None.**

Official ADII text supports the 20% normal VAT rate and an Article 121 VAT base
(customs value plus import duties and taxes, excluding VAT). A usable rule still
needs a verified effective date, product/HS scope and the conditions for the
reduced-rate and exemption lists, and no specific tariff duty entry was verified.
`PRODUCTION_RULES` is therefore empty and
`PRODUCTION_RULE_REGISTRY.resolve(...)` returns `unsupported`.

Test-only illustrative rules live in `backend/tests/test_customs_rules.py`.
They are not production data.

## Official sources consulted

Retrieved **2026-12-21**. These establish context, not a complete directive.

| Source | URL | What it establishes | Why it is not enough |
| --- | --- | --- | --- |
| ADII, *Section 05 – Valeur des marchandises – Généralités* | <https://www.douane.gov.ma/dms/loadDocument?applic=&documentId=30396> | Customs value is the assessment basis for duties and taxes collected at import; ad-valorem duties are percentages of that value | Does not give a product-specific rate, classification, origin condition or a complete VAT base for an A3.2 directive |
| ADII, *Section 01 – Assiette-liquidation et quotités de la TVA* | <https://www.douane.gov.ma/dms/loadDocument?documentId=30479&applic=> | Article 121 of the CGI: the VAT base is the customs value plus import duties and taxes, excluding VAT itself. The normal VAT rate is 20% ad valorem; reduced rates of 7%, 10% and 14% apply to enumerated products | No verified effective date, product/HS scope for the reduced-rate or exemption lists, or origin/regime conditions. The official text says product designation, not indicative customs codes, governs reduced rates and exemptions |
| DGI, *Code Général des Impôts 2025 (FR)* | <https://www.tax.gov.ma/wps/wcm/connect/d15709dd-1125-4da5-9700-d75522763d52/CGI+2025+FR...pdf?MOD=AJPERES&CACHEID=ROOTWORKSPACE-d15709dd-1125-4da5-9700-d75522763d52-plrpoI9> | Official consolidated tax code | Automated text extraction returned unusable output; no article could be verified verbatim |
| Moroccan customs tariff (ADII) | Official ADII tariff publications | Tariff nomenclature and duty entries | No specific HS entry and duty rate was verified end to end for this stage |

These are official publishers, but a rate is not a rule. The registry deliberately contains nothing until the rate, basis, conditions and provenance are all verified together.

## Important legal uncertainties

- Exact customs value under every incoterm.
- Whether and how shipping and insurance enter each tax base.
- Exact import-VAT base composition.
- Personal versus commercial import regimes.
- Preferential-origin treatment and evidence.
- Exemptions, allowances and non-tariff controls.
- Customs exchange-rate source and date.
- Per-line rounding required by the applicable rule.
- VAT recoverability for a business importer.

## Why category, retailer country and dispatch are not substitutes

`Product.category` is a project taxonomy such as `electronics.smartphone`,
not a Moroccan tariff classification. Retailer country describes where the
retailer operates; dispatch country describes where goods were sent from.
Neither establishes origin, which affects duty treatment. `RuleQuery`
therefore has no such fields and the registry never derives HS code or origin
from them.

## Limitations

- No production rules.
- No live customs/tariff API.
- No product classification automation.
- No persistence or API.
- No shipping or insurance provider.
- No legal review automation; a qualified human must approve rules.
- Estimates are not declarations and carry no legal guarantee.
