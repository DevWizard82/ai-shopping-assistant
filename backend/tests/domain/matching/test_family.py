import pytest

from app.domain.matching.family import _classify_family_signals, match_family
from app.domain.matching.family_key import FamilyKey
from app.domain.matching.policy import MatchPolicy
from app.domain.matching.results import (
    MatchOutcome,
    MatchSignal,
    SignalDirection,
    SignalKind,
    SignalStrength,
)
from app.domain.matching.signals import MatchCandidate
from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeValue,
    CategoricalValue,
)
from app.domain.normalization.attributes import (
    AttributeDefinition,
    AttributeRegistry,
    AttributeRole,
    AttributeValueKind,
    Vocabulary,
)
from app.domain.normalization.identifiers import (
    Gtin,
    GtinClaim,
    GtinRole,
    Mpn,
    MpnClaim,
    VariantIdentifiers,
)
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.values import Evidence, SourceKind, SourceRef, ValueState

BRAND = AttributeKey("brand")
MODEL = AttributeKey("model")
MODEL_NUMBER = AttributeKey("model_number")

GTIN_A = "4006381333931"
GTIN_B = "96385074"


def make_source(field: str = "title") -> SourceRef:
    return SourceRef(kind=SourceKind.LISTING_TITLE, field=field)


def evidence(
    value,
    state: ValueState = ValueState.EXPLICIT,
    field: str = "title",
) -> Evidence:
    return Evidence(value=value, state=state, source=make_source(field))


def text_value(key: AttributeKey, text: str) -> AttributeValue:
    return AttributeValue(key, (NormalizedText(text),))


def gtin_claim(code: str, role: GtinRole = GtinRole.UNIT) -> GtinClaim:
    gtin = Gtin.parse(code)
    return GtinClaim(gtin, role, (evidence(gtin),))


def mpn_claim(value: str, manufacturer: str | None = "samsung") -> MpnClaim:
    mpn = Mpn(value, manufacturer)
    return MpnClaim(mpn, (evidence(mpn),))


def identifiers(gtins=(), mpns=()) -> VariantIdentifiers:
    return VariantIdentifiers(
        gtin_claims=tuple(gtins),
        mpn_claims=tuple(mpns),
    )


def candidate(
    *observations,
    registry: AttributeRegistry = SMARTPHONE_REGISTRY,
    ids: VariantIdentifiers | None = None,
    mpn_level=None,
) -> MatchCandidate:
    return MatchCandidate(
        attributes=AttributeSet.from_observations(registry, observations),
        identifiers=ids or VariantIdentifiers(),
        mpn_level=mpn_level,
    )


def identity_policy(**kwargs) -> MatchPolicy:
    return MatchPolicy(
        brand_keys=(BRAND,),
        model_name_keys=(MODEL,),
        model_number_keys=(MODEL_NUMBER,),
        **kwargs,
    )


def run(left, right, policy=None):
    return match_family(left, right, policy=policy)


def brand(text: str) -> Evidence:
    return evidence(text_value(BRAND, text))


def model(text: str) -> Evidence:
    return evidence(text_value(MODEL, text))


def model_number(text: str) -> Evidence:
    return evidence(text_value(MODEL_NUMBER, text))


# --- F1 -------------------------------------------------------------------


def test_f1_category_mismatch_is_terminal():
    left = candidate()
    right = candidate(registry=AttributeRegistry("apparel.clothing", ()))

    result = run(left, right, identity_policy())

    assert result.outcome is MatchOutcome.NO_MATCH
    assert isinstance(result.left_family_key, FamilyKey)
    assert isinstance(result.right_family_key, FamilyKey)
    assert result.left_family_key.category == "electronics.smartphone"
    assert result.right_family_key.category == "apparel.clothing"
    assert [signal.kind for signal in result.signals] == [SignalKind.CATEGORY]
    assert result.signals[0].direction is SignalDirection.OPPOSES
    assert result.signals[0].strength is SignalStrength.DECISIVE


def test_f1_skips_category_specific_policy_validation():
    left = candidate()
    right = candidate(registry=AttributeRegistry("apparel.clothing", ()))

    # "brand" does not exist in the clothing registry, but F1 is terminal.
    result = run(left, right, identity_policy(strict_configuration=True))

    assert result.outcome is MatchOutcome.NO_MATCH


# --- Registry validation --------------------------------------------------


def test_both_registries_are_validated_for_same_category():
    left = candidate()
    right = candidate(registry=AttributeRegistry("electronics.smartphone", ()))

    with pytest.raises(ValueError, match="brand_keys key not registered"):
        run(left, right, identity_policy())


def test_strict_configuration_rejects_identifier_identity_on_the_right():
    identifier_registry = AttributeRegistry(
        "electronics.smartphone",
        (
            AttributeDefinition(
                key=AttributeKey("gtin"),
                kind=AttributeValueKind.IDENTIFIER,
                role=AttributeRole.IDENTITY,
                allowed_scalar_types=(Gtin,),
            ),
        ),
    )
    left = candidate()
    right = candidate(registry=identifier_registry)

    with pytest.raises(ValueError, match="must not accept"):
        run(left, right, MatchPolicy(strict_configuration=True))


# --- F2-F16 witnesses -----------------------------------------------------


def test_f2_gtin_positive_with_brand_opposition_is_conflict():
    left = candidate(brand("Samsung"), ids=identifiers(gtins=(gtin_claim(GTIN_A),)))
    right = candidate(brand("Apple"), ids=identifiers(gtins=(gtin_claim(GTIN_A),)))

    assert run(left, right, identity_policy()).outcome is MatchOutcome.CONFLICT


def test_f3_gtin_positive_is_match():
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A),)))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A),)))

    assert run(left, right, identity_policy()).outcome is MatchOutcome.MATCH


def test_f4_mpn_positive_with_brand_opposition_is_conflict():
    left = candidate(brand("Samsung"), ids=identifiers(mpns=(mpn_claim("SM-S938B"),)))
    right = candidate(brand("Apple"), ids=identifiers(mpns=(mpn_claim("SM-S938B"),)))

    assert run(left, right, identity_policy()).outcome is MatchOutcome.CONFLICT


def test_f5_mpn_positive_with_brand_positive_is_match():
    left = candidate(brand("Samsung"), ids=identifiers(mpns=(mpn_claim("SM-S938B"),)))
    right = candidate(brand("Samsung"), ids=identifiers(mpns=(mpn_claim("SM-S938B"),)))

    assert run(left, right, identity_policy()).outcome is MatchOutcome.MATCH


def test_f6_mpn_positive_alone_is_possible():
    left = candidate(ids=identifiers(mpns=(mpn_claim("SM-S938B"),)))
    right = candidate(ids=identifiers(mpns=(mpn_claim("SM-S938B"),)))

    assert run(left, right, identity_policy()).outcome is MatchOutcome.POSSIBLE_MATCH


def test_f7_decisive_brand_mismatch_is_no_match():
    left = candidate(brand("Samsung"))
    right = candidate(brand("Apple"))

    assert run(left, right, identity_policy()).outcome is MatchOutcome.NO_MATCH


def test_f8_non_decisive_brand_mismatch_with_model_positive_is_possible():
    left = candidate(brand("Samsung"), model("S25"))
    right = candidate(brand("Apple"), model("S25"))

    result = run(
        left,
        right,
        identity_policy(brand_mismatch_is_decisive=False),
    )

    assert result.outcome is MatchOutcome.POSSIBLE_MATCH


def test_f9_brand_and_model_opposition_is_no_match():
    left = candidate(brand("Samsung"), model("S25"))
    right = candidate(brand("Apple"), model("S26"))

    result = run(
        left,
        right,
        identity_policy(brand_mismatch_is_decisive=False),
    )

    assert result.outcome is MatchOutcome.NO_MATCH


def test_f10_non_decisive_brand_mismatch_alone_is_insufficient():
    left = candidate(brand("Samsung"))
    right = candidate(brand("Apple"))

    result = run(
        left,
        right,
        identity_policy(brand_mismatch_is_decisive=False),
    )

    assert result.outcome is MatchOutcome.INSUFFICIENT_INFORMATION


def test_f11_decisive_model_mismatch_is_no_match():
    left = candidate(model("S25"))
    right = candidate(model("S26"))

    result = run(
        left,
        right,
        identity_policy(model_mismatch_is_decisive=True),
    )

    assert result.outcome is MatchOutcome.NO_MATCH


def test_f12_model_mismatch_with_brand_positive_is_possible():
    left = candidate(brand("Samsung"), model("S25"))
    right = candidate(brand("Samsung"), model("S26"))

    assert run(left, right, identity_policy()).outcome is MatchOutcome.POSSIBLE_MATCH


def test_f13_model_mismatch_alone_is_insufficient():
    left = candidate(model("S25"))
    right = candidate(model("S26"))

    assert (
        run(left, right, identity_policy()).outcome
        is MatchOutcome.INSUFFICIENT_INFORMATION
    )


def test_f14_brand_and_model_positive_is_match():
    left = candidate(brand("Samsung"), model("S25"))
    right = candidate(brand("Samsung"), model("S25"))

    assert run(left, right, identity_policy()).outcome is MatchOutcome.MATCH


def test_f15_single_identity_positive_is_possible():
    left = candidate(brand("Samsung"))
    right = candidate(brand("Samsung"))

    assert run(left, right, identity_policy()).outcome is MatchOutcome.POSSIBLE_MATCH


def test_f16_no_identity_evidence_is_insufficient():
    assert (
        run(candidate(), candidate(), identity_policy()).outcome
        is MatchOutcome.INSUFFICIENT_INFORMATION
    )


# --- Classification and identifier edge cases ----------------------------


def test_opposition_dominates_support_within_identity_groups():
    signals = (
        MatchSignal(
            SignalKind.BRAND,
            SignalDirection.SUPPORTS,
            SignalStrength.STRONG,
            None,
            "agree",
        ),
        MatchSignal(
            SignalKind.BRAND,
            SignalDirection.OPPOSES,
            SignalStrength.STRONG,
            None,
            "disagree",
        ),
        MatchSignal(
            SignalKind.MODEL_NAME,
            SignalDirection.SUPPORTS,
            SignalStrength.STRONG,
            None,
            "model agree",
        ),
        MatchSignal(
            SignalKind.MODEL_NUMBER,
            SignalDirection.OPPOSES,
            SignalStrength.STRONG,
            None,
            "number differs",
        ),
    )

    classification = _classify_family_signals(signals, category_mismatch=False)

    assert classification.brand_negative is True
    assert classification.brand_positive is False
    assert classification.model_negative is True
    assert classification.model_positive is False


def test_different_gtins_are_neutral_for_family():
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A),)))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_B),)))

    result = run(left, right, identity_policy())

    assert result.outcome is MatchOutcome.INSUFFICIENT_INFORMATION
    assert not any(signal.kind is SignalKind.GTIN for signal in result.signals)


def test_conflicting_gtin_claims_are_neutral():
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A), gtin_claim(GTIN_B))))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A),)))

    result = run(left, right, identity_policy())
    gtin = next(signal for signal in result.signals if signal.kind is SignalKind.GTIN)

    assert gtin.direction is SignalDirection.NEUTRAL


def test_conflicting_mpn_claims_do_not_create_a_match():
    left = candidate(
        brand("Samsung"),
        ids=identifiers(mpns=(mpn_claim("A"), mpn_claim("B"))),
    )
    right = candidate(brand("Samsung"), ids=identifiers(mpns=(mpn_claim("A"),)))

    assert run(left, right, identity_policy()).outcome is MatchOutcome.POSSIBLE_MATCH


def test_unscoped_mpn_is_not_positive_identity_evidence():
    left = candidate(brand("Samsung"), ids=identifiers(mpns=(mpn_claim("A", None),)))
    right = candidate(brand("Samsung"), ids=identifiers(mpns=(mpn_claim("A", None),)))

    result = run(left, right, identity_policy())

    assert result.outcome is MatchOutcome.POSSIBLE_MATCH


# --- Registry compatibility ----------------------------------------------


def _same_category_registry_missing_processor() -> AttributeRegistry:
    return AttributeRegistry(
        "electronics.smartphone",
        tuple(
            definition
            for definition in SMARTPHONE_REGISTRY.definitions
            if definition.key.value != "processor"
        ),
    )


def test_same_category_different_definitions_default_is_insufficient():
    left = candidate(brand("Samsung"), model("S25"))
    right = candidate(
        brand("Samsung"),
        model("S25"),
        registry=_same_category_registry_missing_processor(),
    )

    result = run(left, right, identity_policy())

    assert result.outcome is MatchOutcome.INSUFFICIENT_INFORMATION
    assert [signal.kind for signal in result.signals] == [SignalKind.CATEGORY]


def test_same_category_different_definitions_partial_can_match():
    left = candidate(brand("Samsung"), model("S25"))
    right = candidate(
        brand("Samsung"),
        model("S25"),
        registry=_same_category_registry_missing_processor(),
    )

    result = run(
        left,
        right,
        identity_policy(allow_partial_registry_comparison=True),
    )

    assert result.outcome is MatchOutcome.MATCH


# --- Determinism and validation ------------------------------------------


def test_repeated_execution_is_deterministic():
    left = candidate(brand("Samsung"), model("S25"))
    right = candidate(brand("Samsung"), model("S26"))
    policy = identity_policy()

    first = run(left, right, policy)
    second = run(left, right, policy)

    assert first == second
    assert first.signals == second.signals


@pytest.mark.parametrize(
    ("left", "right", "policy"),
    [
        ("left", None, None),
        (None, "right", None),
        (None, None, "policy"),
    ],
)
def test_invalid_argument_types(left, right, policy):
    with pytest.raises(TypeError):
        match_family(
            candidate() if left is None else left,
            candidate() if right is None else right,
            policy=policy,
        )


# --- Overlapping-condition hardening --------------------------------------


def test_gtin_positive_wins_over_mpn_positive_and_identity_support():
    left = candidate(
        brand("Samsung"),
        model("S25"),
        ids=identifiers(
            gtins=(gtin_claim(GTIN_A),),
            mpns=(mpn_claim("SM-S938B"),),
        ),
    )
    right = candidate(
        brand("Samsung"),
        model("S25"),
        ids=identifiers(
            gtins=(gtin_claim(GTIN_A),),
            mpns=(mpn_claim("SM-S938B"),),
        ),
    )

    assert run(left, right, identity_policy()).outcome is MatchOutcome.MATCH


def test_gtin_positive_with_identity_opposition_wins_over_mpn_positive():
    left = candidate(
        brand("Samsung"),
        ids=identifiers(
            gtins=(gtin_claim(GTIN_A),),
            mpns=(mpn_claim("SM-S938B"),),
        ),
    )
    right = candidate(
        brand("Apple"),
        ids=identifiers(
            gtins=(gtin_claim(GTIN_A),),
            mpns=(mpn_claim("SM-S938B"),),
        ),
    )

    assert run(left, right, identity_policy()).outcome is MatchOutcome.CONFLICT


def test_mpn_positive_with_model_opposition_is_conflict():
    left = candidate(
        model("S25"),
        ids=identifiers(mpns=(mpn_claim("SM-S938B"),)),
    )
    right = candidate(
        model("S26"),
        ids=identifiers(mpns=(mpn_claim("SM-S938B"),)),
    )

    assert run(left, right, identity_policy()).outcome is MatchOutcome.CONFLICT


def test_brand_mismatch_with_mixed_model_signals_is_no_match():
    left = candidate(brand("Samsung"), model("S25"), model_number("A"))
    right = candidate(brand("Apple"), model("S25"), model_number("B"))

    result = run(
        left,
        right,
        identity_policy(brand_mismatch_is_decisive=False),
    )

    assert result.outcome is MatchOutcome.NO_MATCH


def test_brand_positive_with_model_opposition_is_possible():
    left = candidate(brand("Samsung"), model("S25"))
    right = candidate(brand("Samsung"), model("S26"))

    assert run(left, right, identity_policy()).outcome is MatchOutcome.POSSIBLE_MATCH


def test_decisive_model_mismatch_wins_over_brand_positive():
    left = candidate(brand("Samsung"), model("S25"))
    right = candidate(brand("Samsung"), model("S26"))

    result = run(
        left,
        right,
        identity_policy(model_mismatch_is_decisive=True),
    )

    assert result.outcome is MatchOutcome.NO_MATCH


def test_multipack_gtin_is_family_positive():
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A, GtinRole.MULTIPACK),)))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A, GtinRole.MULTIPACK),)))

    result = run(left, right, identity_policy())

    assert result.outcome is MatchOutcome.MATCH


def test_unit_gtin_takes_precedence_over_other_roles():
    left = candidate(
        ids=identifiers(
            gtins=(
                gtin_claim(GTIN_A, GtinRole.UNIT),
                gtin_claim(GTIN_B, GtinRole.MULTIPACK),
            )
        )
    )
    right = candidate(
        ids=identifiers(
            gtins=(
                gtin_claim(GTIN_A, GtinRole.UNIT),
                gtin_claim(GTIN_B, GtinRole.CASE),
            )
        )
    )

    result = run(left, right, identity_policy())
    gtin = next(signal for signal in result.signals if signal.kind is SignalKind.GTIN)

    assert result.outcome is MatchOutcome.MATCH
    assert gtin.direction is SignalDirection.SUPPORTS
    assert gtin.strength is SignalStrength.DECISIVE


def test_mpn_level_mismatch_is_configuration_without_changing_outcome():
    left = candidate(
        brand("Samsung"),
        ids=identifiers(mpns=(mpn_claim("SM-S938B"),)),
        mpn_level="variant",
    )
    right = candidate(
        brand("Samsung"),
        ids=identifiers(mpns=(mpn_claim("SM-S938B"),)),
        mpn_level="unknown",
    )

    result = run(left, right, identity_policy())
    configuration = [
        signal for signal in result.signals if signal.kind is SignalKind.CONFIGURATION
    ]

    assert result.outcome is MatchOutcome.MATCH
    assert len(configuration) == 1
    assert configuration[0].direction is SignalDirection.NEUTRAL


def test_incomparable_model_definition_stays_neutral():
    right_registry = AttributeRegistry(
        "electronics.smartphone",
        (
            SMARTPHONE_REGISTRY.require(BRAND),
            AttributeDefinition(
                key=MODEL,
                kind=AttributeValueKind.CATEGORICAL,
                role=AttributeRole.IDENTITY,
                allowed_scalar_types=(CategoricalValue,),
                vocabulary=Vocabulary("model", is_open=True),
            ),
        ),
    )
    policy = MatchPolicy(
        brand_keys=(BRAND,),
        model_name_keys=(MODEL,),
        allow_partial_registry_comparison=True,
    )
    left = candidate(brand("Samsung"), model("S25"))
    right = candidate(
        brand("Samsung"),
        evidence(AttributeValue(MODEL, (CategoricalValue("model", "s25"),))),
        registry=right_registry,
    )

    result = run(left, right, policy)
    model_signal = next(
        signal for signal in result.signals if signal.kind is SignalKind.MODEL_NAME
    )

    assert model_signal.direction is SignalDirection.NEUTRAL
    assert result.outcome is MatchOutcome.POSSIBLE_MATCH


def test_strict_configuration_rejects_identifier_identity_on_the_left():
    identifier_registry = AttributeRegistry(
        "electronics.smartphone",
        (
            AttributeDefinition(
                key=AttributeKey("gtin"),
                kind=AttributeValueKind.IDENTIFIER,
                role=AttributeRole.IDENTITY,
                allowed_scalar_types=(Gtin,),
            ),
        ),
    )
    left = candidate(registry=identifier_registry)
    right = candidate()

    with pytest.raises(ValueError, match="must not accept"):
        run(left, right, MatchPolicy(strict_configuration=True))


def test_missing_policy_key_in_left_registry_is_rejected():
    left = candidate(registry=AttributeRegistry("electronics.smartphone", ()))
    right = candidate()

    with pytest.raises(ValueError, match="brand_keys key not registered"):
        run(left, right, identity_policy())


def test_family_keys_belong_to_their_candidates():
    right_registry = AttributeRegistry(
        "electronics.smartphone",
        tuple(
            definition
            for definition in SMARTPHONE_REGISTRY.definitions
            if definition.key.value != "processor"
        ),
    )
    left = candidate(brand("Samsung"), model("S25"))
    right = candidate(
        brand("Samsung"),
        model("S25"),
        registry=right_registry,
    )

    result = run(left, right, identity_policy())

    assert result.left_family_key.registry is left.attributes.registry
    assert result.right_family_key.registry is right.attributes.registry
    assert MODEL_NUMBER.value in result.left_family_key.unresolved
