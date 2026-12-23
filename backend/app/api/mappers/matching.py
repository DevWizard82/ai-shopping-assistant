"""Explicit mappers from matching domain results to API schemas."""

from app.domain.matching.family_key import FamilyKey
from app.domain.matching.results import (
    FamilyMatchResult,
    MatchSignal,
    ProductMatchResult,
    VariantMatchResult,
)
from app.domain.matching.variant_key import VariantKey
from app.schemas.matching import (
    FamilyKeyRead,
    FamilyMatchResultRead,
    KeyComponentRead,
    MatchSignalRead,
    ProductMatchResultRead,
    VariantKeyRead,
    VariantMatchResultRead,
)

__all__ = [
    "family_key_to_read",
    "family_match_to_read",
    "match_signal_to_read",
    "product_match_to_read",
    "variant_key_to_read",
    "variant_match_to_read",
]


def match_signal_to_read(signal: MatchSignal) -> MatchSignalRead:
    if not isinstance(signal, MatchSignal):
        raise TypeError("signal must be a MatchSignal")

    return MatchSignalRead(
        kind=signal.kind,
        direction=signal.direction,
        strength=signal.strength,
        attribute_key=(
            signal.attribute_key.value if signal.attribute_key is not None else None
        ),
        explanation=signal.explanation,
    )


def family_key_to_read(key: FamilyKey) -> FamilyKeyRead:
    if not isinstance(key, FamilyKey):
        raise TypeError("key must be a FamilyKey")

    return FamilyKeyRead(
        category=key.category,
        components=[
            KeyComponentRead(key=component, tokens=list(tokens))
            for component, tokens in key.components
        ],
        unresolved=list(key.unresolved),
    )


def variant_key_to_read(key: VariantKey) -> VariantKeyRead:
    if not isinstance(key, VariantKey):
        raise TypeError("key must be a VariantKey")

    return VariantKeyRead(
        family=family_key_to_read(key.family),
        components=[
            KeyComponentRead(key=component.value, tokens=list(tokens))
            for component, tokens in key.components
        ],
        unresolved=[component.value for component in key.unresolved],
    )


def family_match_to_read(result: FamilyMatchResult) -> FamilyMatchResultRead:
    if not isinstance(result, FamilyMatchResult):
        raise TypeError("result must be a FamilyMatchResult")

    return FamilyMatchResultRead(
        outcome=result.outcome,
        left_family_key=family_key_to_read(result.left_family_key),
        right_family_key=family_key_to_read(result.right_family_key),
        signals=[match_signal_to_read(signal) for signal in result.signals],
        configuration_issues=list(result.configuration_issues),
    )


def variant_match_to_read(result: VariantMatchResult) -> VariantMatchResultRead:
    if not isinstance(result, VariantMatchResult):
        raise TypeError("result must be a VariantMatchResult")

    return VariantMatchResultRead(
        outcome=result.outcome,
        left_variant_key=variant_key_to_read(result.left_variant_key),
        right_variant_key=variant_key_to_read(result.right_variant_key),
        signals=[match_signal_to_read(signal) for signal in result.signals],
        unresolved_attributes=[
            attribute.value for attribute in result.unresolved_attributes
        ],
        configuration_issues=list(result.configuration_issues),
    )


def product_match_to_read(result: ProductMatchResult) -> ProductMatchResultRead:
    if not isinstance(result, ProductMatchResult):
        raise TypeError("result must be a ProductMatchResult")

    return ProductMatchResultRead(
        relation=result.relation,
        family=family_match_to_read(result.family),
        variant=(
            variant_match_to_read(result.variant)
            if result.variant is not None
            else None
        ),
        signals=[match_signal_to_read(signal) for signal in result.signals],
        explanation=list(result.explanation),
        configuration_issues=list(result.configuration_issues),
    )
