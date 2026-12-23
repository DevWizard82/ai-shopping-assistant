from dataclasses import FrozenInstanceError

import pytest

from app.domain.matching.family_key import build_family_key
from app.domain.matching.results import (
    FamilyMatchResult,
    MatchOutcome,
    MatchSignal,
    OverallRelation,
    ProductMatchResult,
    SignalDirection,
    SignalKind,
    SignalStrength,
    VariantMatchResult,
)
from app.domain.matching.variant_key import build_variant_key
from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import AttributeKey
from app.domain.normalization.attributes import AttributeRegistry
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY

KEY = AttributeKey("storage")
FAMILY_KEY = build_family_key(AttributeSet(registry=SMARTPHONE_REGISTRY))
OTHER_FAMILY_KEY = build_family_key(
    AttributeSet(registry=AttributeRegistry("other.category", ()))
)
VARIANT_KEY = build_variant_key(AttributeSet(registry=SMARTPHONE_REGISTRY), FAMILY_KEY)
OTHER_VARIANT_KEY = build_variant_key(
    AttributeSet(registry=AttributeRegistry("other.category", ())),
    OTHER_FAMILY_KEY,
)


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
        outcome=outcome,
        left_family_key=FAMILY_KEY,
        right_family_key=FAMILY_KEY,
        signals=signals_for(outcome) + extra,
    )


def variant_result(outcome: MatchOutcome, *extra: MatchSignal) -> VariantMatchResult:
    return VariantMatchResult(
        outcome=outcome,
        left_variant_key=VARIANT_KEY,
        right_variant_key=VARIANT_KEY,
        signals=signals_for(outcome) + extra,
    )


# --- Enums ----------------------------------------------------------------


def test_enum_values_are_the_frozen_contract():
    assert {item.value for item in MatchOutcome} == {
        "match",
        "possible_match",
        "no_match",
        "insufficient_information",
        "conflict",
    }
    assert {item.value for item in OverallRelation} == {
        "same_product",
        "same_family_different_variant",
        "different_family",
        "uncertain",
        "conflict",
    }
    assert {item.value for item in SignalDirection} == {
        "supports",
        "opposes",
        "neutral",
    }
    assert {item.value for item in SignalStrength} == {
        "decisive",
        "strong",
        "weak",
    }
    assert SignalKind.CONFIGURATION.value == "configuration"


# --- MatchSignal ----------------------------------------------------------


def test_signal_accepts_a_valid_record():
    item = signal(explanation="  model names match  ")

    assert item.kind is SignalKind.MODEL_NAME
    assert item.explanation == "model names match"


@pytest.mark.parametrize("explanation", ["", "   ", None, 5])
def test_signal_requires_a_non_empty_explanation(explanation):
    with pytest.raises((TypeError, ValueError)):
        signal(explanation=explanation)


@pytest.mark.parametrize(
    "kind", [SignalKind.VARIANT_ATTRIBUTE, SignalKind.DESCRIPTIVE_ATTRIBUTE]
)
def test_attribute_scoped_signals_require_an_attribute_key(kind):
    with pytest.raises(ValueError, match="attribute key"):
        signal(kind=kind)

    assert signal(kind=kind, attribute_key=KEY).attribute_key == KEY


@pytest.mark.parametrize(
    "kind",
    [SignalKind.CATEGORY, SignalKind.GTIN, SignalKind.MPN, SignalKind.BRAND],
)
def test_non_attribute_signals_reject_an_attribute_key(kind):
    with pytest.raises(ValueError, match="must not carry"):
        signal(kind=kind, attribute_key=KEY)


def test_configuration_signal_has_optional_key_and_must_be_neutral():
    without_key = signal(
        kind=SignalKind.CONFIGURATION,
        direction=SignalDirection.NEUTRAL,
        strength=SignalStrength.WEAK,
    )
    with_key = signal(
        kind=SignalKind.CONFIGURATION,
        direction=SignalDirection.NEUTRAL,
        strength=SignalStrength.WEAK,
        attribute_key=KEY,
    )

    assert without_key.attribute_key is None
    assert with_key.attribute_key == KEY

    with pytest.raises(ValueError, match="NEUTRAL"):
        signal(kind=SignalKind.CONFIGURATION, direction=SignalDirection.SUPPORTS)


def test_signal_rejects_invalid_enum_values():
    with pytest.raises(ValueError, match="signal kind"):
        signal(kind="nonsense")

    with pytest.raises(ValueError, match="signal direction"):
        signal(direction="nonsense")

    with pytest.raises(ValueError, match="signal strength"):
        signal(strength="nonsense")


def test_signal_rejects_an_invalid_attribute_key_type():
    with pytest.raises(TypeError, match="attribute_key"):
        signal(kind=SignalKind.VARIANT_ATTRIBUTE, attribute_key="storage")


def test_signal_is_frozen():
    item = signal()

    with pytest.raises(FrozenInstanceError):
        item.explanation = "changed"


# --- FamilyMatchResult ----------------------------------------------------


def test_family_match_requires_supporting_signal():
    assert family_result(MatchOutcome.MATCH).outcome is MatchOutcome.MATCH

    with pytest.raises(ValueError, match="SUPPORTS"):
        FamilyMatchResult(MatchOutcome.MATCH, FAMILY_KEY, FAMILY_KEY, ())


def test_family_match_rejects_decisive_opposition():
    with pytest.raises(ValueError, match="DECISIVE"):
        FamilyMatchResult(
            MatchOutcome.MATCH,
            FAMILY_KEY,
            FAMILY_KEY,
            (
                signal(direction=SignalDirection.SUPPORTS),
                signal(
                    direction=SignalDirection.OPPOSES,
                    strength=SignalStrength.DECISIVE,
                ),
            ),
        )


def test_family_no_match_requires_opposing_signal():
    assert family_result(MatchOutcome.NO_MATCH)

    with pytest.raises(ValueError, match="OPPOSES"):
        FamilyMatchResult(MatchOutcome.NO_MATCH, FAMILY_KEY, FAMILY_KEY, ())


def test_family_conflict_requires_both_directions():
    assert family_result(MatchOutcome.CONFLICT)

    with pytest.raises(ValueError, match="CONFLICT"):
        FamilyMatchResult(
            MatchOutcome.CONFLICT,
            FAMILY_KEY,
            FAMILY_KEY,
            (signal(direction=SignalDirection.SUPPORTS),),
        )


@pytest.mark.parametrize(
    "outcome",
    [MatchOutcome.POSSIBLE_MATCH, MatchOutcome.INSUFFICIENT_INFORMATION],
)
def test_family_uncertain_outcomes_allow_empty_signals(outcome):
    assert FamilyMatchResult(outcome, FAMILY_KEY, FAMILY_KEY, ()).signals == ()


def test_family_signals_are_sorted_deterministically():
    first = signal(kind=SignalKind.BRAND)
    second = signal(kind=SignalKind.GTIN)
    forward = FamilyMatchResult(
        MatchOutcome.MATCH, FAMILY_KEY, FAMILY_KEY, (first, second, signal())
    )
    reverse = FamilyMatchResult(
        MatchOutcome.MATCH, FAMILY_KEY, FAMILY_KEY, (signal(), second, first)
    )

    assert forward == reverse
    assert [item.kind for item in forward.signals] == sorted(
        item.kind for item in forward.signals
    )


def test_family_keys_are_mandatory_family_keys():
    result = FamilyMatchResult(
        MatchOutcome.MATCH,
        FAMILY_KEY,
        OTHER_FAMILY_KEY,
        (signal(),),
    )

    assert result.left_family_key is FAMILY_KEY
    assert result.right_family_key is OTHER_FAMILY_KEY

    with pytest.raises(TypeError, match="left_family_key"):
        FamilyMatchResult(
            MatchOutcome.MATCH,
            "brand:samsung",
            FAMILY_KEY,
            (signal(),),
        )

    with pytest.raises(TypeError, match="right_family_key"):
        FamilyMatchResult(
            MatchOutcome.MATCH,
            FAMILY_KEY,
            None,
            (signal(),),
        )


@pytest.mark.parametrize("outcome", list(MatchOutcome))
def test_family_keys_are_retained_for_every_outcome(outcome):
    result = family_result(outcome)

    assert result.left_family_key is FAMILY_KEY
    assert result.right_family_key is FAMILY_KEY


def test_configuration_signal_does_not_satisfy_match():
    configuration = signal(
        kind=SignalKind.CONFIGURATION,
        direction=SignalDirection.NEUTRAL,
        strength=SignalStrength.WEAK,
        attribute_key=KEY,
        explanation="identifier-like identity attribute",
    )

    with pytest.raises(ValueError, match="SUPPORTS"):
        FamilyMatchResult(MatchOutcome.MATCH, FAMILY_KEY, FAMILY_KEY, (configuration,))

    result = FamilyMatchResult(
        MatchOutcome.MATCH, FAMILY_KEY, FAMILY_KEY, (configuration, signal())
    )
    assert result.configuration_issues == ("identifier-like identity attribute",)


# --- VariantMatchResult ---------------------------------------------------


def test_variant_match_requires_supporting_signal():
    assert variant_result(MatchOutcome.MATCH)

    with pytest.raises(ValueError, match="SUPPORTS"):
        VariantMatchResult(MatchOutcome.MATCH, VARIANT_KEY, VARIANT_KEY, ())


def test_variant_no_match_requires_opposing_signal():
    with pytest.raises(ValueError, match="OPPOSES"):
        VariantMatchResult(MatchOutcome.NO_MATCH, VARIANT_KEY, VARIANT_KEY, ())


def test_variant_conflict_requires_both_directions():
    with pytest.raises(ValueError, match="CONFLICT"):
        VariantMatchResult(
            MatchOutcome.CONFLICT,
            VARIANT_KEY,
            VARIANT_KEY,
            (signal(direction=SignalDirection.OPPOSES),),
        )


def test_variant_unresolved_attributes_are_sorted_and_unique():
    result = VariantMatchResult(
        MatchOutcome.MATCH,
        VARIANT_KEY,
        VARIANT_KEY,
        (signal(),),
        (AttributeKey("storage"), AttributeKey("ram"), AttributeKey("ram")),
    )

    assert result.unresolved_attributes == (
        AttributeKey("ram"),
        AttributeKey("storage"),
    )


def test_variant_unresolved_attributes_must_be_attribute_keys():
    with pytest.raises(TypeError, match="AttributeKey"):
        VariantMatchResult(
            MatchOutcome.MATCH,
            VARIANT_KEY,
            VARIANT_KEY,
            (signal(),),
            ("storage",),
        )


def test_variant_match_may_carry_unresolved_attributes():
    result = VariantMatchResult(
        MatchOutcome.MATCH,
        VARIANT_KEY,
        VARIANT_KEY,
        (signal(),),
        (KEY,),
    )

    assert result.unresolved_attributes == (KEY,)


def test_variant_keys_are_mandatory_variant_keys():
    result = VariantMatchResult(
        MatchOutcome.MATCH,
        VARIANT_KEY,
        OTHER_VARIANT_KEY,
        (signal(),),
    )

    assert result.left_variant_key is VARIANT_KEY
    assert result.right_variant_key is OTHER_VARIANT_KEY

    with pytest.raises(TypeError, match="left_variant_key"):
        VariantMatchResult(MatchOutcome.MATCH, "key", VARIANT_KEY, (signal(),))

    with pytest.raises(TypeError, match="right_variant_key"):
        VariantMatchResult(MatchOutcome.MATCH, VARIANT_KEY, None, (signal(),))


# --- ProductMatchResult ---------------------------------------------------


@pytest.mark.parametrize(
    ("family_outcome", "variant_outcome", "expected"),
    [
        (MatchOutcome.MATCH, MatchOutcome.MATCH, OverallRelation.SAME_PRODUCT),
        (MatchOutcome.MATCH, MatchOutcome.POSSIBLE_MATCH, OverallRelation.UNCERTAIN),
        (
            MatchOutcome.MATCH,
            MatchOutcome.NO_MATCH,
            OverallRelation.SAME_FAMILY_DIFFERENT_VARIANT,
        ),
        (
            MatchOutcome.MATCH,
            MatchOutcome.INSUFFICIENT_INFORMATION,
            OverallRelation.UNCERTAIN,
        ),
        (MatchOutcome.MATCH, MatchOutcome.CONFLICT, OverallRelation.CONFLICT),
        (MatchOutcome.POSSIBLE_MATCH, MatchOutcome.MATCH, OverallRelation.UNCERTAIN),
        (
            MatchOutcome.POSSIBLE_MATCH,
            MatchOutcome.POSSIBLE_MATCH,
            OverallRelation.UNCERTAIN,
        ),
        (MatchOutcome.POSSIBLE_MATCH, MatchOutcome.NO_MATCH, OverallRelation.UNCERTAIN),
        (
            MatchOutcome.POSSIBLE_MATCH,
            MatchOutcome.INSUFFICIENT_INFORMATION,
            OverallRelation.UNCERTAIN,
        ),
        (MatchOutcome.POSSIBLE_MATCH, MatchOutcome.CONFLICT, OverallRelation.CONFLICT),
        (MatchOutcome.NO_MATCH, None, OverallRelation.DIFFERENT_FAMILY),
        (MatchOutcome.INSUFFICIENT_INFORMATION, None, OverallRelation.UNCERTAIN),
        (MatchOutcome.CONFLICT, None, OverallRelation.CONFLICT),
    ],
)
def test_product_relation_is_derived(family_outcome, variant_outcome, expected):
    result = ProductMatchResult(
        family=family_result(family_outcome),
        variant=variant_result(variant_outcome) if variant_outcome else None,
    )

    assert result.relation is expected


@pytest.mark.parametrize(
    "family_outcome",
    [
        MatchOutcome.NO_MATCH,
        MatchOutcome.INSUFFICIENT_INFORMATION,
        MatchOutcome.CONFLICT,
    ],
)
def test_short_circuited_family_outcomes_reject_a_variant(family_outcome):
    with pytest.raises(ValueError, match="must not carry"):
        ProductMatchResult(
            family=family_result(family_outcome),
            variant=variant_result(MatchOutcome.MATCH),
        )


@pytest.mark.parametrize(
    "family_outcome",
    [MatchOutcome.MATCH, MatchOutcome.POSSIBLE_MATCH],
)
def test_positive_family_outcomes_require_a_variant(family_outcome):
    with pytest.raises(ValueError, match="requires a variant"):
        ProductMatchResult(family=family_result(family_outcome))


def test_product_signals_and_explanations_are_combined():
    family = FamilyMatchResult(
        MatchOutcome.MATCH,
        FAMILY_KEY,
        FAMILY_KEY,
        (signal(explanation="family reason"),),
    )
    variant = VariantMatchResult(
        MatchOutcome.MATCH,
        VARIANT_KEY,
        VARIANT_KEY,
        (signal(kind=SignalKind.GTIN, explanation="variant reason"),),
    )

    result = ProductMatchResult(family=family, variant=variant)

    assert result.signals == family.signals + variant.signals
    assert result.explanation == ("family reason", "variant reason")


def test_product_requires_result_types():
    with pytest.raises(TypeError, match="FamilyMatchResult"):
        ProductMatchResult(family="family")

    with pytest.raises(TypeError, match="VariantMatchResult"):
        ProductMatchResult(
            family=family_result(MatchOutcome.MATCH),
            variant="variant",
        )


def test_product_relation_field_is_derived_and_frozen():
    result = ProductMatchResult(
        family=family_result(MatchOutcome.MATCH),
        variant=variant_result(MatchOutcome.MATCH),
    )

    with pytest.raises(FrozenInstanceError):
        result.relation = OverallRelation.DIFFERENT_FAMILY


# --- Equality and hashing -------------------------------------------------


def test_results_have_value_equality_and_hashing():
    first = family_result(MatchOutcome.MATCH)
    second = family_result(MatchOutcome.MATCH)

    assert first == second
    assert hash(first) == hash(second)

    product = ProductMatchResult(
        family=first,
        variant=variant_result(MatchOutcome.MATCH),
    )
    assert hash(product) == hash(
        ProductMatchResult(
            family=second,
            variant=variant_result(MatchOutcome.MATCH),
        )
    )
    assert product.signals == tuple(product.signals)
