"""Reusable conversion of a retailer extraction into a MatchCandidate.

Pure and deterministic: no database access, no matching decisions, no
persistence. The matching domain stays independent of retailer infrastructure.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from app.domain.ingestion.extraction import RetailerExtraction
from app.domain.ingestion.fields import FieldStatus
from app.domain.matching.signals import MatchCandidate
from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeMeasure,
    AttributeUnit,
    AttributeValue,
    CategoricalValue,
)
from app.domain.normalization.attributes import (
    AttributeDefinition,
    AttributeRegistry,
    AttributeValueKind,
)
from app.domain.normalization.identifiers import (
    Gtin,
    GtinClaim,
    GtinRole,
    IdentifierScheme,
    InvalidIdentifier,
    Mpn,
    MpnClaim,
    VariantIdentifiers,
)
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit, parse_unit
from app.domain.normalization.values import (
    Evidence,
    SourceKind,
    SourceRef,
    ValueState,
)

__all__ = [
    "allowed_unit",
    "build_extraction_candidate",
    "interpret_attribute",
    "parse_bool",
    "parse_measurement",
]

_NUMBER_UNIT = re.compile(r"^\s*([+-]?\d+(?:[.,]\d+)?)\s*([^\d\s].*?)\s*$")
_TRUE_TOKENS = frozenset({"true", "yes", "1"})
_FALSE_TOKENS = frozenset({"false", "no", "0"})


def parse_bool(raw: object) -> bool | None:
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        token = raw.strip().casefold()
        if token in _TRUE_TOKENS:
            return True
        if token in _FALSE_TOKENS:
            return False
    return None


def allowed_unit(definition: AttributeDefinition, unit: Unit | AttributeUnit) -> bool:
    return any(
        type(allowed) is type(unit) and allowed is unit
        for allowed in definition.allowed_units
    )


def parse_measurement(
    definition: AttributeDefinition,
    raw: object,
) -> AttributeValue | None:
    if isinstance(raw, bool):
        return None
    if isinstance(raw, float):
        return None
    if isinstance(raw, (int, Decimal)):
        amount, unit_token = Decimal(raw), None
    elif isinstance(raw, str):
        match = _NUMBER_UNIT.match(raw)
        if match is None:
            return None
        try:
            amount = Decimal(match.group(1).replace(",", "."))
        except InvalidOperation:
            return None
        unit_token = match.group(2)
    else:
        return None

    if unit_token is None:
        return None

    resolved = parse_unit(unit_token)
    if isinstance(resolved, Unit) and allowed_unit(definition, resolved):
        return AttributeValue(definition.key, (Quantity(amount, resolved, unit_token),))

    try:
        attribute_unit = AttributeUnit(unit_token)
    except ValueError:
        return None
    if allowed_unit(definition, attribute_unit):
        return AttributeValue(
            definition.key,
            (AttributeMeasure(amount, attribute_unit, unit_token),),
        )
    return None


def interpret_attribute(
    definition: AttributeDefinition,
    raw: object,
) -> AttributeValue | None:
    if definition.kind is AttributeValueKind.TEXT:
        if isinstance(raw, str) and raw.strip():
            return AttributeValue(definition.key, (NormalizedText(raw),))
        return None

    if definition.kind is AttributeValueKind.CATEGORICAL:
        if not isinstance(raw, str):
            return None
        vocabulary = definition.vocabulary
        canonical = vocabulary.resolve(raw) if vocabulary else None
        if canonical is None:
            return None
        return AttributeValue(
            definition.key,
            (CategoricalValue(vocabulary.name, canonical, raw),),
        )

    if definition.kind is AttributeValueKind.BOOLEAN:
        parsed = parse_bool(raw)
        if parsed is None:
            return None
        return AttributeValue(definition.key, (parsed,))

    if definition.kind is AttributeValueKind.MEASUREMENT:
        return parse_measurement(definition, raw)

    # STRUCTURAL and IDENTIFIER values have no reliable generic text parser.
    return None


def _attribute_observations(
    extraction: RetailerExtraction,
    registry: AttributeRegistry,
) -> tuple[Evidence, ...]:
    observations: list[Evidence] = []

    def add(key_text: str, raw: object, field_name: str) -> None:
        try:
            key = AttributeKey(key_text)
        except (TypeError, ValueError):
            return
        definition = registry.get(key)
        if definition is None:
            return
        value = interpret_attribute(definition, raw)
        if value is None:
            return
        observations.append(
            Evidence(
                value=value,
                state=ValueState.EXPLICIT,
                source=SourceRef(SourceKind.LISTING_FIELD, field_name),
            )
        )

    if extraction.brand.status is FieldStatus.PRESENT:
        add("brand", extraction.brand.value, "extraction.brand")

    for key, field in extraction.model_attributes.items():
        if field.status is FieldStatus.PRESENT:
            add(key, field.value, f"extraction.model_attributes.{key}")

    return tuple(observations)


def _identifier_claims(
    extraction: RetailerExtraction,
) -> VariantIdentifiers:
    source = SourceRef(SourceKind.LISTING_FIELD, "extraction.identifiers")
    gtin_claims: list[GtinClaim] = []
    mpn_claims: list[MpnClaim] = []
    rejected: list[Evidence] = []

    if extraction.gtin.status is FieldStatus.PRESENT:
        value = extraction.gtin.value
        try:
            gtin = Gtin.parse(value)
        except ValueError as exc:
            rejected.append(
                Evidence(
                    value=InvalidIdentifier(IdentifierScheme.GTIN, value, str(exc)),
                    state=ValueState.UNKNOWN,
                    source=source,
                )
            )
        else:
            gtin_claims.append(
                GtinClaim(
                    gtin,
                    GtinRole.UNIT,
                    (Evidence(value=gtin, state=ValueState.EXPLICIT, source=source),),
                )
            )

    if (
        extraction.mpn.status is FieldStatus.PRESENT
        and isinstance(extraction.mpn.value, str)
        and extraction.mpn.value.strip()
    ):
        manufacturer = (
            extraction.brand.value
            if extraction.brand.status is FieldStatus.PRESENT
            else None
        )
        mpn = Mpn(extraction.mpn.value, manufacturer)
        mpn_claims.append(
            MpnClaim(
                mpn,
                (Evidence(value=mpn, state=ValueState.EXPLICIT, source=source),),
            )
        )

    return VariantIdentifiers(
        gtin_claims=tuple(gtin_claims),
        mpn_claims=tuple(mpn_claims),
        rejected=tuple(rejected),
    )


def build_extraction_candidate(
    extraction: RetailerExtraction,
    registry: AttributeRegistry,
) -> MatchCandidate:
    """Convert one extraction into an in-memory matching candidate.

    Unparseable attribute values are omitted exactly as the normalization
    service omits them. Structurally valid observations are then validated by
    ``AttributeSet``.
    """
    if not isinstance(extraction, RetailerExtraction):
        raise TypeError("extraction must be a RetailerExtraction")
    if not isinstance(registry, AttributeRegistry):
        raise TypeError("registry must be an AttributeRegistry")

    observations = _attribute_observations(extraction, registry)
    attributes = AttributeSet.from_observations(registry, observations)

    return MatchCandidate(
        attributes=attributes,
        identifiers=_identifier_claims(extraction),
    )
