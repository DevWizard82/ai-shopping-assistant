from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.api.mappers.matching import (
    family_key_to_read,
    family_match_to_read,
    match_signal_to_read,
    product_match_to_read,
    variant_key_to_read,
    variant_match_to_read,
)
from app.domain.matching.family_key import build_family_key
from app.domain.matching.results import (
    FamilyMatchResult,
    MatchOutcome,
    MatchSignal,
    ProductMatchResult,
    SignalDirection,
    SignalKind,
    SignalStrength,
    VariantMatchResult,
)
from app.domain.matching.variant_key import build_variant_key
from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import AttributeKey, AttributeValue
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.values import Evidence, SourceKind, SourceRef, ValueState
from app.schemas.matching import ProductMatchRequest, ProductMatchResultRead

BRAND = AttributeKey("brand")
STORAGE = AttributeKey("storage")

EMPTY_ATTRIBUTES = AttributeSet(registry=SMARTPHONE_REGISTRY)
FAMILY_KEY = build_family_key(EMPTY_ATTRIBUTES)
VARIANT_KEY = build_variant_key(EMPTY_ATTRIBUTES, FAMILY_KEY)

BRAND_ATTRIBUTES = AttributeSet.from_observations(
    SMARTPHONE_REGISTRY,
    (
        Evidence(
            value=AttributeValue(BRAND, (NormalizedText("Samsung"),)),
            state=ValueState.EXPLICIT,
            source=SourceRef(SourceKind.PRODUCT_FIELD, "brand"),
        ),
    ),
)
BRAND_FAMILY_KEY = build_family_key(BRAND_ATTRIBUTES)
BRAND_VARIANT_KEY = build_variant_key(BRAND_ATTRIBUTES, BRAND_FAMILY_KEY)


def signal(
    kind: SignalKind = SignalKind.MODEL_NAME,
    direction: SignalDirection = SignalDirection.SUPPORTS,
    strength: SignalStrength = SignalStrength.STRONG,
    attribute_key: AttributeKey | None = None,
    explanation: str = "because",
) -> MatchSignal:
    return MatchSignal(kind, direction, strength, attribute_key, explanation)


def signals_for(outcome: MatchOutcome) -> tuple[MatchSignal, ...]:
    if outcome is MatchOutcome.MATCH:
        return (signal(direction=SignalDirection.SUPPORTS),)
    if outcome is MatchOutcome.NO_MATCH:
        return (signal(direction=SignalDirection.OPPOSES),)
    if outcome is MatchOutcome.CONFLICT:
        return (
            signal(direction=SignalDirection.SUPPORTS),
            signal(direction=SignalDirection.OPPOSES),
        )
    return ()


def family_result(outcome: MatchOutcome, *extra: MatchSignal) -> FamilyMatchResult:
    return FamilyMatchResult(
        outcome,
        FAMILY_KEY,
        FAMILY_KEY,
        signals_for(outcome) + extra,
    )


def variant_result() -> VariantMatchResult:
    return VariantMatchResult(
        MatchOutcome.MATCH,
        BRAND_VARIANT_KEY,
        BRAND_VARIANT_KEY,
        (
            MatchSignal(
                SignalKind.VARIANT_ATTRIBUTE,
                SignalDirection.SUPPORTS,
                SignalStrength.STRONG,
                BRAND,
                "brand equal",
            ),
        ),
        (STORAGE,),
    )


# --- Keys -----------------------------------------------------------------


def test_family_key_maps_components_and_unresolved():
    read = family_key_to_read(BRAND_FAMILY_KEY)

    assert read.category == BRAND_FAMILY_KEY.category
    assert [(component.key, component.tokens) for component in read.components] == [
        (component, list(tokens)) for component, tokens in BRAND_FAMILY_KEY.components
    ]
    assert read.unresolved == list(BRAND_FAMILY_KEY.unresolved)
    assert "model" in read.unresolved


def test_variant_key_maps_family_components_and_unresolved():
    read = variant_key_to_read(BRAND_VARIANT_KEY)

    assert read.family.category == BRAND_FAMILY_KEY.category
    assert read.components == []
    assert read.unresolved == [
        component.value for component in BRAND_VARIANT_KEY.unresolved
    ]


# --- Signals and results --------------------------------------------------


def test_match_signal_preserves_all_fields():
    item = signal(
        kind=SignalKind.VARIANT_ATTRIBUTE,
        direction=SignalDirection.OPPOSES,
        strength=SignalStrength.WEAK,
        attribute_key=STORAGE,
        explanation="storage differs",
    )

    read = match_signal_to_read(item)

    assert read.kind is SignalKind.VARIANT_ATTRIBUTE
    assert read.direction is SignalDirection.OPPOSES
    assert read.strength is SignalStrength.WEAK
    assert read.attribute_key == "storage"
    assert read.explanation == "storage differs"

    assert match_signal_to_read(signal()).attribute_key is None


@pytest.mark.parametrize("outcome", list(MatchOutcome))
def test_family_match_result_maps_every_outcome(outcome):
    configuration = signal(
        kind=SignalKind.CONFIGURATION,
        direction=SignalDirection.NEUTRAL,
        strength=SignalStrength.WEAK,
        explanation="configuration issue",
    )
    result = family_result(outcome, configuration)

    read = family_match_to_read(result)

    assert read.outcome is outcome
    assert len(read.signals) == len(result.signals)
    assert read.configuration_issues == list(result.configuration_issues)
    assert read.left_family_key.category == FAMILY_KEY.category


def test_variant_match_result_maps_unresolved_and_configuration():
    result = variant_result()

    read = variant_match_to_read(result)

    assert read.outcome is MatchOutcome.MATCH
    assert read.unresolved_attributes == ["storage"]
    assert read.signals[0].attribute_key == "brand"
    assert read.configuration_issues == []


def test_product_match_result_maps_combined_outputs():
    configuration = signal(
        kind=SignalKind.CONFIGURATION,
        direction=SignalDirection.NEUTRAL,
        strength=SignalStrength.WEAK,
        explanation="configuration issue",
    )
    family = family_result(MatchOutcome.MATCH, configuration)
    variant = variant_result()
    result = ProductMatchResult(family=family, variant=variant)

    read = product_match_to_read(result)

    assert read.relation is result.relation
    assert read.family.outcome is MatchOutcome.MATCH
    assert read.variant is not None
    assert [item.explanation for item in read.signals] == list(result.explanation)
    assert read.explanation == list(result.explanation)
    assert read.configuration_issues == list(result.configuration_issues)


def test_optional_variant_serializes_as_null():
    result = ProductMatchResult(family=family_result(MatchOutcome.NO_MATCH))

    read = product_match_to_read(result)

    assert read.variant is None
    assert read.model_dump()["variant"] is None


# --- Serialization --------------------------------------------------------


def test_json_serialization_uses_enum_values_and_round_trips():
    read = product_match_to_read(
        ProductMatchResult(
            family=family_result(MatchOutcome.MATCH),
            variant=variant_result(),
        )
    )

    dumped = read.model_dump(mode="json")
    assert dumped["relation"] == "same_product"
    assert dumped["family"]["outcome"] == "match"
    assert dumped["family"]["signals"][0]["direction"] == "supports"

    assert ProductMatchResultRead.model_validate_json(read.model_dump_json()) == read


@pytest.mark.parametrize(
    ("mapper", "value"),
    [
        (match_signal_to_read, "signal"),
        (family_key_to_read, "key"),
        (variant_key_to_read, "key"),
        (family_match_to_read, "result"),
        (variant_match_to_read, "result"),
        (product_match_to_read, "result"),
    ],
)
def test_wrong_domain_types_fail_explicitly(mapper, value):
    with pytest.raises(TypeError):
        mapper(value)


def test_product_match_request_requires_two_uuids():
    left, right = uuid4(), uuid4()

    request = ProductMatchRequest(left_product_id=left, right_product_id=right)
    assert request.left_product_id == left
    assert request.right_product_id == right

    with pytest.raises(ValidationError):
        ProductMatchRequest(left_product_id="not-a-uuid", right_product_id=right)
