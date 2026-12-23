from decimal import Decimal

import pytest

from app.domain.matching.family import match_family
from app.domain.matching.policy import (
    MatchPolicy,
    MpnLevel,
    VariantDiscriminatorPolicy,
)
from app.domain.matching.results import (
    FamilyMatchResult,
    MatchOutcome,
    SignalDirection,
    SignalKind,
    SignalStrength,
)
from app.domain.matching.signals import MatchCandidate
from app.domain.matching.variant import _unresolved_union, match_variant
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
from app.domain.normalization.units import Quantity, Unit
from app.domain.normalization.values import Evidence, SourceKind, SourceRef, ValueState

BRAND = AttributeKey("brand")
MODEL = AttributeKey("model")
STORAGE = AttributeKey("storage")
RAM = AttributeKey("ram")
SIM = AttributeKey("sim_configuration")
COLOR = AttributeKey("color")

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


def storage_value(gigabytes) -> AttributeValue:
    return AttributeValue(STORAGE, (Quantity(Decimal(gigabytes), Unit.GB),))


def sim_value(*terms: str, is_complete: bool = False) -> AttributeValue:
    return AttributeValue(
        SIM,
        tuple(CategoricalValue("sim_type", term) for term in terms),
        is_complete=is_complete,
    )


def color_value(name: str) -> AttributeValue:
    return AttributeValue(COLOR, (CategoricalValue("color", name),))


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
    ids: VariantIdentifiers | None = None,
    mpn_level: MpnLevel | None = None,
    registry: AttributeRegistry = SMARTPHONE_REGISTRY,
    brand_text: str = "Samsung",
    model_text: str = "S25",
) -> MatchCandidate:
    observations = (
        evidence(text_value(BRAND, brand_text)),
        evidence(text_value(MODEL, model_text)),
        *observations,
    )
    return MatchCandidate(
        attributes=AttributeSet.from_observations(registry, observations),
        identifiers=ids or VariantIdentifiers(),
        mpn_level=mpn_level,
    )


def match_policy(
    *,
    mandatory=(STORAGE,),
    optional=(),
    threshold=None,
    mpn_level: MpnLevel = MpnLevel.UNKNOWN,
) -> MatchPolicy:
    return MatchPolicy(
        mpn_level=mpn_level,
        brand_keys=(BRAND,),
        model_name_keys=(MODEL,),
        variant=VariantDiscriminatorPolicy(
            mandatory_keys=None if mandatory is None else tuple(mandatory),
            optional_keys=tuple(optional),
            min_resolved_mandatory=threshold,
        ),
    )


def run(left: MatchCandidate, right: MatchCandidate, policy: MatchPolicy | None = None):
    policy = policy or match_policy()
    family = match_family(left, right, policy=policy)
    return match_variant(left, right, family=family, policy=policy)


# --- Family correspondence ----------------------------------------------


def test_correct_family_result_is_accepted():
    left = candidate(evidence(storage_value(256)))
    right = candidate(evidence(storage_value(256)))

    result = run(left, right)

    assert result.outcome is MatchOutcome.MATCH


def test_swapped_family_keys_are_rejected():
    left = candidate(model_text="S25")
    right = candidate(model_text="S26")
    family = match_family(left, right, policy=match_policy())
    swapped = FamilyMatchResult(
        outcome=family.outcome,
        left_family_key=family.right_family_key,
        right_family_key=family.left_family_key,
        signals=family.signals,
    )

    with pytest.raises(ValueError, match="left family key"):
        match_variant(left, right, family=swapped, policy=match_policy())


def test_stale_family_result_is_rejected():
    left = candidate()
    right = candidate()
    stale = match_family(left, candidate(model_text="Other"), policy=match_policy())

    with pytest.raises(ValueError, match="right family key"):
        match_variant(left, right, family=stale, policy=match_policy())


def test_cross_registry_family_result_is_rejected():
    left = candidate()
    right = candidate()
    other = MatchCandidate(
        attributes=AttributeSet(registry=AttributeRegistry("other.category", ()))
    )
    stale = match_family(left, other, policy=match_policy())

    with pytest.raises(ValueError, match="right family key"):
        match_variant(left, right, family=stale, policy=match_policy())


def test_non_positive_family_outcomes_are_rejected():
    plain = MatchCandidate(attributes=AttributeSet(registry=SMARTPHONE_REGISTRY))
    insufficient = match_family(plain, plain, policy=MatchPolicy())

    with pytest.raises(ValueError, match="does not permit"):
        match_variant(plain, plain, family=insufficient, policy=MatchPolicy())

    left = candidate()
    other_category = MatchCandidate(
        attributes=AttributeSet(registry=AttributeRegistry("other.category", ()))
    )
    no_match = match_family(left, other_category, policy=match_policy())
    with pytest.raises(ValueError, match="does not permit"):
        match_variant(
            left,
            other_category,
            family=no_match,
            policy=match_policy(),
        )

    left_conflict = candidate(
        brand_text="Samsung",
        ids=identifiers(gtins=(gtin_claim(GTIN_A),)),
    )
    right_conflict = candidate(
        brand_text="Apple",
        ids=identifiers(gtins=(gtin_claim(GTIN_A),)),
    )
    conflicting = match_family(
        left_conflict,
        right_conflict,
        policy=match_policy(),
    )
    assert conflicting.outcome is MatchOutcome.CONFLICT
    with pytest.raises(ValueError, match="does not permit"):
        match_variant(
            left_conflict,
            right_conflict,
            family=conflicting,
            policy=match_policy(),
        )


def test_invalid_policy_configuration_is_rejected():
    left = candidate()
    right = candidate()
    family = match_family(left, right, policy=match_policy())
    invalid = MatchPolicy(
        variant=VariantDiscriminatorPolicy(
            mandatory_keys=(AttributeKey("not.registered"),)
        )
    )

    with pytest.raises(ValueError, match="not registered"):
        match_variant(left, right, family=family, policy=invalid)


# --- GTIN classification --------------------------------------------------


def test_gtin_unit_match():
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A),)))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A),)))

    assert run(left, right).outcome is MatchOutcome.MATCH


@pytest.mark.parametrize("role", [GtinRole.MULTIPACK, GtinRole.CASE])
def test_gtin_non_unit_match_is_possible(role):
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A, role),)))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A, role),)))

    assert run(left, right).outcome is MatchOutcome.POSSIBLE_MATCH


def test_unit_mismatch_blocks_multipack_fallback():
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
                gtin_claim(GTIN_B, GtinRole.MULTIPACK),
                gtin_claim("10012345678902", GtinRole.UNIT),
            )
        )
    )

    result = run(left, right)

    assert result.outcome is MatchOutcome.NO_MATCH
    assert any(
        signal.kind is SignalKind.GTIN and signal.direction.value == "opposes"
        for signal in result.signals
    )


def test_missing_unit_allows_multipack_comparison():
    left = candidate(
        ids=identifiers(
            gtins=(
                gtin_claim(GTIN_A, GtinRole.UNIT),
                gtin_claim(GTIN_B, GtinRole.MULTIPACK),
            )
        )
    )
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_B, GtinRole.MULTIPACK),)))

    assert run(left, right).outcome is MatchOutcome.POSSIBLE_MATCH


def test_multiple_unit_claims_block_fallback_and_match():
    left = candidate(
        evidence(storage_value(256)),
        ids=identifiers(
            gtins=(
                gtin_claim(GTIN_A, GtinRole.UNIT),
                gtin_claim(GTIN_B, GtinRole.UNIT),
                gtin_claim("10012345678902", GtinRole.MULTIPACK),
            )
        ),
    )
    right = candidate(
        evidence(storage_value(256)),
        ids=identifiers(
            gtins=(
                gtin_claim(GTIN_A, GtinRole.UNIT),
                gtin_claim("10012345678902", GtinRole.MULTIPACK),
            )
        ),
    )

    assert run(left, right).outcome is MatchOutcome.POSSIBLE_MATCH


def test_unit_match_survives_lower_role_conflict():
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
                gtin_claim("10012345678902", GtinRole.MULTIPACK),
            )
        )
    )

    assert run(left, right).outcome is MatchOutcome.MATCH


def test_no_common_role_is_missing():
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A, GtinRole.UNIT),)))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A, GtinRole.MULTIPACK),)))

    assert run(left, right).outcome is MatchOutcome.INSUFFICIENT_INFORMATION


# --- MPN classification ---------------------------------------------------


@pytest.mark.parametrize(
    ("level", "expected"),
    [
        (MpnLevel.VARIANT, MatchOutcome.POSSIBLE_MATCH),
        (MpnLevel.FAMILY, MatchOutcome.POSSIBLE_MATCH),
        (MpnLevel.UNKNOWN, MatchOutcome.POSSIBLE_MATCH),
    ],
)
def test_shared_mpn_alone_is_possible_at_every_level(level, expected):
    left = candidate(ids=identifiers(mpns=(mpn_claim("SM-S938B"),)), mpn_level=level)
    right = candidate(ids=identifiers(mpns=(mpn_claim("SM-S938B"),)), mpn_level=level)

    assert run(left, right).outcome is expected


def test_shared_variant_mpn_with_attributes_matches():
    left = candidate(
        evidence(storage_value(256)),
        ids=identifiers(mpns=(mpn_claim("SM-S938B"),)),
        mpn_level=MpnLevel.VARIANT,
    )
    right = candidate(
        evidence(storage_value(256)),
        ids=identifiers(mpns=(mpn_claim("SM-S938B"),)),
        mpn_level=MpnLevel.VARIANT,
    )

    assert run(left, right).outcome is MatchOutcome.MATCH


@pytest.mark.parametrize(
    ("level", "expected"),
    [
        (MpnLevel.VARIANT, MatchOutcome.NO_MATCH),
        (MpnLevel.FAMILY, MatchOutcome.INSUFFICIENT_INFORMATION),
        (MpnLevel.UNKNOWN, MatchOutcome.INSUFFICIENT_INFORMATION),
    ],
)
def test_different_mpn_authority_depends_on_level(level, expected):
    left = candidate(ids=identifiers(mpns=(mpn_claim("A"),)), mpn_level=level)
    right = candidate(ids=identifiers(mpns=(mpn_claim("B"),)), mpn_level=level)

    assert run(left, right).outcome is expected


def test_unscoped_mpn_is_missing():
    left = candidate(ids=identifiers(mpns=(mpn_claim("A", None),)))
    right = candidate(ids=identifiers(mpns=(mpn_claim("A", None),)))

    assert run(left, right).outcome is MatchOutcome.INSUFFICIENT_INFORMATION


def test_multiple_mpn_claims_are_neutral():
    left = candidate(
        evidence(storage_value(256)),
        ids=identifiers(mpns=(mpn_claim("A"), mpn_claim("B"))),
    )
    right = candidate(
        evidence(storage_value(256)),
        ids=identifiers(mpns=(mpn_claim("A"),)),
    )

    assert run(left, right).outcome is MatchOutcome.MATCH


def test_mpn_level_mismatch_is_configuration_and_uses_weaker_level():
    left = candidate(
        ids=identifiers(mpns=(mpn_claim("A"),)),
        mpn_level=MpnLevel.VARIANT,
    )
    right = candidate(
        ids=identifiers(mpns=(mpn_claim("A"),)),
        mpn_level=MpnLevel.UNKNOWN,
    )

    result = run(left, right)
    configuration = [
        signal for signal in result.signals if signal.kind is SignalKind.CONFIGURATION
    ]

    assert len(configuration) == 1
    assert configuration[0].direction.value == "neutral"
    assert result.outcome is MatchOutcome.POSSIBLE_MATCH


# --- Attribute discriminators --------------------------------------------


def test_attr_positive_matches():
    left = candidate(evidence(storage_value(256)))
    right = candidate(evidence(storage_value(256)))

    assert run(left, right).outcome is MatchOutcome.MATCH


def test_attr_negative_does_not_match():
    left = candidate(evidence(storage_value(256)))
    right = candidate(evidence(storage_value(512)))

    assert run(left, right).outcome is MatchOutcome.NO_MATCH


def test_attr_partial_is_possible():
    policy = match_policy(mandatory=(STORAGE, RAM))
    left = candidate(evidence(storage_value(256)))
    right = candidate(evidence(storage_value(256)))

    assert run(left, right, policy).outcome is MatchOutcome.POSSIBLE_MATCH


def test_attr_unknown_is_insufficient():
    left = candidate()
    right = candidate()

    assert run(left, right).outcome is MatchOutcome.INSUFFICIENT_INFORMATION


def test_attr_empty_is_insufficient():
    left = candidate()
    right = candidate()

    assert (
        run(left, right, match_policy(mandatory=())).outcome
        is MatchOutcome.INSUFFICIENT_INFORMATION
    )


def test_zero_threshold_still_requires_one_equal_discriminator():
    left = candidate()
    right = candidate()

    assert (
        run(left, right, match_policy(threshold=0)).outcome
        is MatchOutcome.INSUFFICIENT_INFORMATION
    )


def test_threshold_below_total_can_match_with_unresolved_keys():
    policy = match_policy(mandatory=(STORAGE, RAM), threshold=1)
    left = candidate(evidence(storage_value(256)))
    right = candidate(evidence(storage_value(256)))

    assert run(left, right, policy).outcome is MatchOutcome.MATCH


def test_threshold_above_explicit_mandatory_set_is_rejected_at_construction():
    with pytest.raises(ValueError, match="exceeds"):
        VariantDiscriminatorPolicy(mandatory_keys=(STORAGE,), min_resolved_mandatory=2)


def test_optional_only_equality_cannot_match():
    policy = match_policy(mandatory=(), optional=(SIM,))
    left = candidate(evidence(sim_value("nano_sim")))
    right = candidate(evidence(sim_value("nano_sim")))

    assert run(left, right, policy).outcome is MatchOutcome.INSUFFICIENT_INFORMATION


def test_optional_only_contradiction_is_insufficient():
    policy = match_policy(mandatory=(), optional=(SIM,))
    left = candidate(evidence(sim_value("nano_sim", is_complete=True)))
    right = candidate(evidence(sim_value("esim")))

    assert run(left, right, policy).outcome is MatchOutcome.INSUFFICIENT_INFORMATION


def test_optional_contradiction_downgrades_attribute_match():
    policy = match_policy(optional=(COLOR,))
    left = candidate(
        evidence(storage_value(256)),
        evidence(color_value("black")),
    )
    right = candidate(
        evidence(storage_value(256)),
        evidence(color_value("white")),
    )

    assert run(left, right, policy).outcome is MatchOutcome.POSSIBLE_MATCH


def test_unknown_ambiguous_and_conflicting_mandatory_values_do_not_match():
    from app.domain.normalization.attribute_values import InvalidAttributeValue

    for state in (ValueState.UNKNOWN, ValueState.AMBIGUOUS):
        left = candidate(
            evidence(InvalidAttributeValue(STORAGE, "??", "uncertain"), state)
        )
        right = candidate(evidence(storage_value(256)))
        assert run(left, right).outcome is MatchOutcome.INSUFFICIENT_INFORMATION

    left = candidate(
        evidence(storage_value(256)),
        evidence(storage_value(512)),
    )
    right = candidate(evidence(storage_value(256)))
    assert run(left, right).outcome is MatchOutcome.INSUFFICIENT_INFORMATION


def test_exact_measurement_equivalence_matches():
    left = candidate(
        evidence(AttributeValue(STORAGE, (Quantity(Decimal(1000), Unit.MB),)))
    )
    right = candidate(evidence(storage_value(1)))

    assert run(left, right).outcome is MatchOutcome.MATCH


# --- V1-V21 overlaps ------------------------------------------------------


@pytest.mark.parametrize(
    ("left", "right", "policy", "expected"),
    [
        # V1: ATTR- + GTIN+
        (
            candidate(
                evidence(storage_value(256)),
                ids=identifiers(gtins=(gtin_claim(GTIN_A),)),
            ),
            candidate(
                evidence(storage_value(512)),
                ids=identifiers(gtins=(gtin_claim(GTIN_A),)),
            ),
            match_policy(),
            MatchOutcome.CONFLICT,
        ),
        # V2: ATTR- + MPN+ at VARIANT
        (
            candidate(
                evidence(storage_value(256)), ids=identifiers(mpns=(mpn_claim("A"),))
            ),
            candidate(
                evidence(storage_value(512)), ids=identifiers(mpns=(mpn_claim("A"),))
            ),
            match_policy(mpn_level=MpnLevel.VARIANT),
            MatchOutcome.CONFLICT,
        ),
        # V5: GTIN+ + MPN- at VARIANT
        (
            candidate(
                ids=identifiers(gtins=(gtin_claim(GTIN_A),), mpns=(mpn_claim("A"),))
            ),
            candidate(
                ids=identifiers(gtins=(gtin_claim(GTIN_A),), mpns=(mpn_claim("B"),))
            ),
            match_policy(mpn_level=MpnLevel.VARIANT),
            MatchOutcome.CONFLICT,
        ),
        # V8: GTIN- + ATTR+
        (
            candidate(
                evidence(storage_value(256)),
                ids=identifiers(gtins=(gtin_claim(GTIN_A),)),
            ),
            candidate(
                evidence(storage_value(256)),
                ids=identifiers(gtins=(gtin_claim(GTIN_B),)),
            ),
            match_policy(),
            MatchOutcome.CONFLICT,
        ),
        # V15: MPN- at VARIANT + ATTR+
        (
            candidate(
                evidence(storage_value(256)), ids=identifiers(mpns=(mpn_claim("A"),))
            ),
            candidate(
                evidence(storage_value(256)), ids=identifiers(mpns=(mpn_claim("B"),))
            ),
            match_policy(mpn_level=MpnLevel.VARIANT),
            MatchOutcome.CONFLICT,
        ),
    ],
    ids=(
        "V1-attr-negative-gtin-positive",
        "V2-attr-negative-mpn-variant-positive",
        "V5-gtin-positive-mpn-variant-negative",
        "V8-gtin-negative-attr-positive",
        "V15-mpn-variant-negative-attr-positive",
    ),
)
def test_variant_precedence_overlaps(left, right, policy, expected):
    assert run(left, right, policy).outcome is expected


def test_gtin_unit_match_ignores_optional_contradiction():
    policy = match_policy(optional=(COLOR,))
    left = candidate(
        evidence(color_value("black")),
        ids=identifiers(gtins=(gtin_claim(GTIN_A),)),
    )
    right = candidate(
        evidence(color_value("white")),
        ids=identifiers(gtins=(gtin_claim(GTIN_A),)),
    )

    assert run(left, right, policy).outcome is MatchOutcome.MATCH


def test_mpn_variant_with_empty_mandatory_and_optional_positive_matches():
    policy = match_policy(mandatory=(), optional=(SIM,))
    left = candidate(
        evidence(sim_value("nano_sim")),
        ids=identifiers(mpns=(mpn_claim("A"),)),
        mpn_level=MpnLevel.VARIANT,
    )
    right = candidate(
        evidence(sim_value("nano_sim")),
        ids=identifiers(mpns=(mpn_claim("A"),)),
        mpn_level=MpnLevel.VARIANT,
    )

    assert run(left, right, policy).outcome is MatchOutcome.MATCH


# --- Result contract ------------------------------------------------------


def test_result_carries_both_keys_and_no_identity_attributes():
    left = candidate(evidence(storage_value(256)))
    right = candidate(evidence(storage_value(256)))

    result = run(left, right)

    assert result.left_variant_key.registry is SMARTPHONE_REGISTRY
    assert result.right_variant_key.registry is SMARTPHONE_REGISTRY
    for key in (result.left_variant_key, result.right_variant_key):
        component_keys = {item for item, _ in key.components}
        assert BRAND not in component_keys
        assert MODEL not in component_keys
        assert all(
            key.registry.get(item).role.value == "variant_defining"
            for item in component_keys
        )


def test_unresolved_union_contains_missing_and_excludes_contradictions():
    left = candidate(evidence(storage_value(256)))
    right = candidate(evidence(storage_value(512)))

    result = run(left, right)

    assert RAM in result.unresolved_attributes
    assert STORAGE not in result.unresolved_attributes


def test_unresolved_union_includes_incomparable_definitions():
    other_registry = AttributeRegistry(
        "electronics.smartphone",
        tuple(
            AttributeDefinition(
                key=definition.key,
                kind=definition.kind,
                role=definition.role,
                allowed_scalar_types=definition.allowed_scalar_types,
                allowed_units=definition.allowed_units,
                canonical_unit=definition.canonical_unit,
                vocabulary=definition.vocabulary,
                min_values=definition.min_values,
                max_values=(2 if definition.key == STORAGE else definition.max_values),
                required_for_completeness=definition.required_for_completeness,
            )
            for definition in SMARTPHONE_REGISTRY.definitions
        ),
    )
    left = candidate(evidence(storage_value(256)))
    right = candidate(
        evidence(storage_value(256)),
        registry=other_registry,
    )

    left_family = match_family(left, right, policy=match_policy())
    # Correspondence still holds for each candidate's own registry.
    from app.domain.matching.variant_key import build_variant_key

    left_key = build_variant_key(left.attributes, left_family.left_family_key)
    right_key = build_variant_key(right.attributes, left_family.right_family_key)

    assert STORAGE in _unresolved_union(left_key, right_key)


def test_repeated_execution_is_deterministic():
    left = candidate(evidence(storage_value(256)))
    right = candidate(evidence(storage_value(256)))

    first = run(left, right)
    second = run(left, right)

    assert first == second
    assert first.signals == second.signals


# --- GTIN signal consistency regressions -----------------------------------


def _gtin_signals(result):
    return tuple(signal for signal in result.signals if signal.kind is SignalKind.GTIN)


def test_equal_multiple_unit_claims_expose_only_conflict():
    claims = (gtin_claim(GTIN_A), gtin_claim(GTIN_B))
    left = candidate(evidence(storage_value(256)), ids=identifiers(gtins=claims))
    right = candidate(evidence(storage_value(256)), ids=identifiers(gtins=claims))

    result = run(left, right)
    gtins = _gtin_signals(result)

    assert result.outcome is MatchOutcome.POSSIBLE_MATCH
    assert len(gtins) == 1
    assert gtins[0].direction is SignalDirection.NEUTRAL
    assert gtins[0].strength is SignalStrength.WEAK


def test_multiple_unit_on_one_side_is_conflict():
    left = candidate(
        evidence(storage_value(256)),
        ids=identifiers(gtins=(gtin_claim(GTIN_A), gtin_claim(GTIN_B))),
    )
    right = candidate(
        evidence(storage_value(256)),
        ids=identifiers(gtins=(gtin_claim(GTIN_A),)),
    )

    result = run(left, right)
    gtins = _gtin_signals(result)

    assert len(gtins) == 1
    assert gtins[0].direction is SignalDirection.NEUTRAL


@pytest.mark.parametrize("role", [GtinRole.MULTIPACK, GtinRole.CASE])
def test_multiple_non_unit_claims_are_conflict(role):
    claims = (gtin_claim(GTIN_A, role), gtin_claim(GTIN_B, role))
    left = candidate(evidence(storage_value(256)), ids=identifiers(gtins=claims))
    right = candidate(evidence(storage_value(256)), ids=identifiers(gtins=claims))

    result = run(left, right)
    gtins = _gtin_signals(result)

    assert len(gtins) == 1
    assert gtins[0].direction is SignalDirection.NEUTRAL


def test_single_equal_unit_is_decisive_positive():
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A),)))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A),)))

    result = run(left, right)
    gtins = _gtin_signals(result)

    assert result.outcome is MatchOutcome.MATCH
    assert len(gtins) == 1
    assert gtins[0].direction is SignalDirection.SUPPORTS
    assert gtins[0].strength is SignalStrength.DECISIVE


@pytest.mark.parametrize("role", [GtinRole.MULTIPACK, GtinRole.CASE])
def test_single_equal_non_unit_is_strong_positive(role):
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A, role),)))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A, role),)))

    result = run(left, right)
    gtins = _gtin_signals(result)

    assert result.outcome is MatchOutcome.POSSIBLE_MATCH
    assert len(gtins) == 1
    assert gtins[0].direction is SignalDirection.SUPPORTS
    assert gtins[0].strength is SignalStrength.STRONG


def test_different_unit_blocks_lower_priority_positive():
    left = candidate(
        ids=identifiers(
            gtins=(
                gtin_claim(GTIN_A, GtinRole.UNIT),
                gtin_claim("10012345678902", GtinRole.MULTIPACK),
            )
        )
    )
    right = candidate(
        ids=identifiers(
            gtins=(
                gtin_claim(GTIN_B, GtinRole.UNIT),
                gtin_claim("10012345678902", GtinRole.MULTIPACK),
            )
        )
    )

    result = run(left, right)
    gtins = _gtin_signals(result)

    assert result.outcome is MatchOutcome.NO_MATCH
    assert len(gtins) == 1
    assert gtins[0].direction is SignalDirection.OPPOSES
    assert gtins[0].strength is SignalStrength.STRONG
    assert all(signal.direction is not SignalDirection.SUPPORTS for signal in gtins)


def test_multiple_unit_blocks_lower_priority_positive():
    left = candidate(
        ids=identifiers(
            gtins=(
                gtin_claim(GTIN_A, GtinRole.UNIT),
                gtin_claim(GTIN_B, GtinRole.UNIT),
                gtin_claim("10012345678902", GtinRole.MULTIPACK),
            )
        )
    )
    right = candidate(
        ids=identifiers(
            gtins=(
                gtin_claim(GTIN_A, GtinRole.UNIT),
                gtin_claim("10012345678902", GtinRole.MULTIPACK),
            )
        )
    )

    result = run(left, right)
    gtins = _gtin_signals(result)

    assert len(gtins) == 1
    assert gtins[0].direction is SignalDirection.NEUTRAL


def test_shared_unit_with_lower_role_conflict_stays_positive():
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
                gtin_claim("10012345678902", GtinRole.MULTIPACK),
            )
        )
    )

    result = run(left, right)
    gtins = _gtin_signals(result)

    assert result.outcome is MatchOutcome.MATCH
    assert len(gtins) == 1
    assert gtins[0].direction is SignalDirection.SUPPORTS
    assert gtins[0].strength is SignalStrength.DECISIVE


def test_no_common_role_exposes_no_gtin_signal():
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A, GtinRole.UNIT),)))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A, GtinRole.MULTIPACK),)))

    result = run(left, right)

    assert _gtin_signals(result) == ()
    assert result.outcome is MatchOutcome.INSUFFICIENT_INFORMATION


def test_conflicting_claims_with_retained_values_are_never_positive():
    left = candidate(
        evidence(storage_value(256)),
        ids=identifiers(gtins=(gtin_claim(GTIN_A), gtin_claim(GTIN_B))),
    )
    right = candidate(
        evidence(storage_value(256)),
        ids=identifiers(gtins=(gtin_claim(GTIN_A), gtin_claim("10012345678902"))),
    )

    result = run(left, right)
    gtins = _gtin_signals(result)

    assert len(gtins) == 1
    assert gtins[0].direction is SignalDirection.NEUTRAL


# --- Missing V-rule witnesses ---------------------------------------------


def test_v3_attr_negative_with_gtin_negative_is_no_match():
    left = candidate(
        evidence(storage_value(256)),
        ids=identifiers(gtins=(gtin_claim(GTIN_A),)),
    )
    right = candidate(
        evidence(storage_value(512)),
        ids=identifiers(gtins=(gtin_claim(GTIN_B),)),
    )

    assert run(left, right).outcome is MatchOutcome.NO_MATCH


def test_v7_gtin_negative_with_variant_mpn_positive_is_conflict():
    left = candidate(
        ids=identifiers(
            gtins=(gtin_claim(GTIN_A),),
            mpns=(mpn_claim("A"),),
        )
    )
    right = candidate(
        ids=identifiers(
            gtins=(gtin_claim(GTIN_B),),
            mpns=(mpn_claim("A"),),
        )
    )

    assert (
        run(left, right, match_policy(mpn_level=MpnLevel.VARIANT)).outcome
        is MatchOutcome.CONFLICT
    )


def test_v9_gtin_negative_with_variant_mpn_negative_is_no_match():
    left = candidate(
        ids=identifiers(
            gtins=(gtin_claim(GTIN_A),),
            mpns=(mpn_claim("A"),),
        )
    )
    right = candidate(
        ids=identifiers(
            gtins=(gtin_claim(GTIN_B),),
            mpns=(mpn_claim("B"),),
        )
    )

    assert (
        run(left, right, match_policy(mpn_level=MpnLevel.VARIANT)).outcome
        is MatchOutcome.NO_MATCH
    )


def test_v10_gtin_negative_with_partial_attributes_is_possible():
    policy = match_policy(mandatory=(STORAGE, RAM))
    left = candidate(
        evidence(storage_value(256)),
        ids=identifiers(gtins=(gtin_claim(GTIN_A),)),
    )
    right = candidate(
        evidence(storage_value(256)),
        ids=identifiers(gtins=(gtin_claim(GTIN_B),)),
    )

    assert run(left, right, policy).outcome is MatchOutcome.POSSIBLE_MATCH


def test_v16_variant_mpn_negative_with_partial_attributes_is_possible():
    policy = match_policy(mandatory=(STORAGE, RAM), mpn_level=MpnLevel.VARIANT)
    left = candidate(
        evidence(storage_value(256)),
        ids=identifiers(mpns=(mpn_claim("A"),)),
    )
    right = candidate(
        evidence(storage_value(256)),
        ids=identifiers(mpns=(mpn_claim("B"),)),
    )

    assert run(left, right, policy).outcome is MatchOutcome.POSSIBLE_MATCH


# --- Identifier reliability -----------------------------------------------


def _gtin_signals(result):
    return tuple(signal for signal in result.signals if signal.kind is SignalKind.GTIN)


def _mpn_signals(result):
    return tuple(signal for signal in result.signals if signal.kind is SignalKind.MPN)


def gtin_claim_with_state(code: str, state: ValueState, role=GtinRole.UNIT):
    gtin = Gtin.parse(code)
    return GtinClaim(gtin, role, (evidence(gtin, state),))


def mpn_claim_with_state(value: str, state: ValueState, manufacturer="samsung"):
    mpn = Mpn(value, manufacturer)
    return MpnClaim(mpn, (evidence(mpn, state),))


@pytest.mark.parametrize("state", [ValueState.UNKNOWN, ValueState.AMBIGUOUS])
def test_unreliable_gtin_evidence_never_creates_identity(state):
    claim = gtin_claim_with_state(GTIN_A, state)
    left = candidate(ids=identifiers(gtins=(claim,)))
    right = candidate(ids=identifiers(gtins=(claim,)))

    result = run(left, right)
    gtins = _gtin_signals(result)

    assert len(gtins) == 1
    assert gtins[0].direction is SignalDirection.NEUTRAL
    assert result.outcome is MatchOutcome.INSUFFICIENT_INFORMATION


def test_unreliable_gtin_on_one_side_is_conflict():
    left = candidate(
        ids=identifiers(gtins=(gtin_claim_with_state(GTIN_A, ValueState.UNKNOWN),))
    )
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A),)))

    gtins = _gtin_signals(run(left, right))

    assert len(gtins) == 1
    assert gtins[0].direction is SignalDirection.NEUTRAL


def test_reliable_gtin_with_unreliable_claim_is_conflict():
    reliable = gtin_claim(GTIN_A)
    unreliable = gtin_claim_with_state(GTIN_B, ValueState.UNKNOWN)
    left = candidate(ids=identifiers(gtins=(reliable, unreliable)))
    right = candidate(ids=identifiers(gtins=(reliable,)))

    gtins = _gtin_signals(run(left, right))

    assert len(gtins) == 1
    assert gtins[0].direction is SignalDirection.NEUTRAL


def test_unreliable_unit_blocks_lower_priority_positive():
    left = candidate(
        ids=identifiers(
            gtins=(
                gtin_claim_with_state(GTIN_A, ValueState.UNKNOWN, GtinRole.UNIT),
                gtin_claim("10012345678902", GtinRole.MULTIPACK),
            )
        )
    )
    right = candidate(
        ids=identifiers(
            gtins=(
                gtin_claim(GTIN_A, GtinRole.UNIT),
                gtin_claim("10012345678902", GtinRole.MULTIPACK),
            )
        )
    )

    gtins = _gtin_signals(run(left, right))

    assert len(gtins) == 1
    assert gtins[0].direction is SignalDirection.NEUTRAL


def test_duplicate_identical_gtin_claims_are_rejected_by_the_aggregate():
    claim = gtin_claim(GTIN_A)

    with pytest.raises(ValueError, match="duplicate GTIN claim"):
        identifiers(gtins=(claim, claim))


@pytest.mark.parametrize("state", [ValueState.UNKNOWN, ValueState.AMBIGUOUS])
def test_unreliable_mpn_evidence_never_creates_identity(state):
    claim = mpn_claim_with_state("SM-S938B", state)
    left = candidate(ids=identifiers(mpns=(claim,)))
    right = candidate(ids=identifiers(mpns=(claim,)))

    result = run(left, right)
    mpns = _mpn_signals(result)

    assert len(mpns) == 1
    assert mpns[0].direction is SignalDirection.NEUTRAL
    assert any(signal.direction is not SignalDirection.SUPPORTS for signal in mpns)


def test_mixed_evidence_in_one_mpn_claim_is_reliable():
    mpn = Mpn("SM-S938B", "samsung")
    mixed = MpnClaim(
        mpn,
        (evidence(mpn, ValueState.UNKNOWN), evidence(mpn, ValueState.EXPLICIT)),
    )
    left = candidate(ids=identifiers(mpns=(mixed,)))
    right = candidate(ids=identifiers(mpns=(mixed,)))

    mpns = _mpn_signals(run(left, right))

    assert len(mpns) == 1
    assert mpns[0].direction is SignalDirection.SUPPORTS


def test_reliable_variant_mpn_equality_is_positive():
    claim = mpn_claim("SM-S938B")
    left = candidate(
        evidence(storage_value(256)),
        ids=identifiers(mpns=(claim,)),
        mpn_level=MpnLevel.VARIANT,
    )
    right = candidate(
        evidence(storage_value(256)),
        ids=identifiers(mpns=(claim,)),
        mpn_level=MpnLevel.VARIANT,
    )

    result = run(left, right)
    mpns = _mpn_signals(result)

    assert result.outcome is MatchOutcome.MATCH
    assert mpns[0].direction is SignalDirection.SUPPORTS
    assert mpns[0].strength is SignalStrength.STRONG


def test_reliable_variant_mpn_difference_is_negative():
    left = candidate(
        ids=identifiers(mpns=(mpn_claim("A"),)), mpn_level=MpnLevel.VARIANT
    )
    right = candidate(
        ids=identifiers(mpns=(mpn_claim("B"),)), mpn_level=MpnLevel.VARIANT
    )

    result = run(left, right)
    mpns = _mpn_signals(result)

    assert result.outcome is MatchOutcome.NO_MATCH
    assert mpns[0].direction is SignalDirection.OPPOSES
    assert mpns[0].strength is SignalStrength.STRONG


def test_multiple_distinct_mpn_claims_are_neutral():
    left = candidate(
        evidence(storage_value(256)),
        ids=identifiers(mpns=(mpn_claim("A"), mpn_claim("B"))),
    )
    right = candidate(
        evidence(storage_value(256)),
        ids=identifiers(mpns=(mpn_claim("A"),)),
    )

    result = run(left, right)
    mpns = _mpn_signals(result)

    assert len(mpns) == 1
    assert mpns[0].direction is SignalDirection.NEUTRAL


@pytest.mark.parametrize("level", [MpnLevel.FAMILY, MpnLevel.UNKNOWN])
def test_lower_authority_mpn_never_establishes_variant_identity(level):
    claim = mpn_claim("SM-S938B")
    left = candidate(ids=identifiers(mpns=(claim,)), mpn_level=level)
    right = candidate(ids=identifiers(mpns=(claim,)), mpn_level=level)

    result = run(left, right)
    mpns = _mpn_signals(result)

    assert result.outcome is not MatchOutcome.MATCH
    assert mpns[0].strength is SignalStrength.WEAK


def test_unscoped_mpn_signal_is_neutral():
    claim = mpn_claim("A", None)
    left = candidate(ids=identifiers(mpns=(claim,)))
    right = candidate(ids=identifiers(mpns=(claim,)))

    result = run(left, right)
    mpns = _mpn_signals(result)

    assert result.outcome is MatchOutcome.INSUFFICIENT_INFORMATION
    assert len(mpns) == 1
    assert mpns[0].direction is SignalDirection.NEUTRAL


# --- Integration gaps -----------------------------------------------------


def _identifier_identity_registry() -> AttributeRegistry:
    return AttributeRegistry(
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


@pytest.mark.parametrize("identifier_side", ["left", "right"])
def test_strict_configuration_rejects_identifier_identity_on_either_side(
    identifier_side,
):
    identifier_candidate = MatchCandidate(
        attributes=AttributeSet.from_observations(_identifier_identity_registry(), ()),
        identifiers=VariantIdentifiers(gtin_claims=(gtin_claim(GTIN_A),)),
    )
    normal_candidate = MatchCandidate(
        attributes=AttributeSet.from_observations(SMARTPHONE_REGISTRY, ()),
        identifiers=VariantIdentifiers(gtin_claims=(gtin_claim(GTIN_A),)),
    )
    left, right = (
        (identifier_candidate, normal_candidate)
        if identifier_side == "left"
        else (normal_candidate, identifier_candidate)
    )

    family = match_family(
        left,
        right,
        policy=MatchPolicy(allow_partial_registry_comparison=True),
    )
    assert family.outcome is MatchOutcome.MATCH

    with pytest.raises(ValueError, match="must not accept"):
        match_variant(
            left,
            right,
            family=family,
            policy=MatchPolicy(strict_configuration=True),
        )


def test_equal_registry_instances_are_compatible():
    clone = AttributeRegistry(
        SMARTPHONE_REGISTRY.category,
        SMARTPHONE_REGISTRY.definitions,
    )
    observations = (
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(MODEL, "S25")),
        evidence(storage_value(256)),
    )
    left = MatchCandidate(
        attributes=AttributeSet.from_observations(SMARTPHONE_REGISTRY, observations)
    )
    right = MatchCandidate(
        attributes=AttributeSet.from_observations(clone, observations)
    )

    assert clone == SMARTPHONE_REGISTRY
    assert clone is not SMARTPHONE_REGISTRY

    family = match_family(left, right, policy=match_policy())
    result = match_variant(left, right, family=family, policy=match_policy())

    assert result.outcome is MatchOutcome.MATCH


def test_returned_variant_keys_equal_independently_built_keys():
    from app.domain.matching.variant_key import build_variant_key

    left = candidate(evidence(storage_value(256)))
    right = candidate(evidence(storage_value(256)))
    family = match_family(left, right, policy=match_policy())

    result = match_variant(left, right, family=family, policy=match_policy())

    assert result.left_variant_key == build_variant_key(
        left.attributes, family.left_family_key
    )
    assert result.right_variant_key == build_variant_key(
        right.attributes, family.right_family_key
    )


def test_incomparable_definitions_are_unresolved_through_public_api():
    other_registry = AttributeRegistry(
        "electronics.smartphone",
        tuple(
            AttributeDefinition(
                key=definition.key,
                kind=definition.kind,
                role=definition.role,
                allowed_scalar_types=definition.allowed_scalar_types,
                allowed_units=definition.allowed_units,
                canonical_unit=definition.canonical_unit,
                vocabulary=definition.vocabulary,
                min_values=definition.min_values,
                max_values=(2 if definition.key == STORAGE else definition.max_values),
                required_for_completeness=definition.required_for_completeness,
            )
            for definition in SMARTPHONE_REGISTRY.definitions
        ),
    )
    left = candidate(evidence(storage_value(256)))
    right = MatchCandidate(
        attributes=AttributeSet.from_observations(
            other_registry,
            (
                evidence(text_value(BRAND, "Samsung")),
                evidence(text_value(MODEL, "S25")),
                evidence(storage_value(256)),
            ),
        )
    )

    family = match_family(
        left,
        right,
        policy=match_policy(),
    )
    # Same category, different definitions: enable partial comparison.
    family = match_family(
        left,
        right,
        policy=MatchPolicy(
            brand_keys=(BRAND,),
            model_name_keys=(MODEL,),
            allow_partial_registry_comparison=True,
            variant=VariantDiscriminatorPolicy(mandatory_keys=(STORAGE,)),
        ),
    )
    result = match_variant(
        left,
        right,
        family=family,
        policy=MatchPolicy(
            brand_keys=(BRAND,),
            model_name_keys=(MODEL,),
            allow_partial_registry_comparison=True,
            variant=VariantDiscriminatorPolicy(mandatory_keys=(STORAGE,)),
        ),
    )

    assert result.outcome is MatchOutcome.INSUFFICIENT_INFORMATION
    assert STORAGE in result.unresolved_attributes


def test_both_sides_with_different_unresolved_states_are_unioned():
    left = candidate(evidence(AttributeValue(RAM, (Quantity(Decimal(8), Unit.GB),))))
    right = candidate(evidence(storage_value(256)))

    family = match_family(left, right, policy=match_policy())
    result = match_variant(left, right, family=family, policy=match_policy())

    assert STORAGE in result.unresolved_attributes
    assert RAM in result.unresolved_attributes
    assert list(result.unresolved_attributes) == sorted(
        result.unresolved_attributes, key=lambda key: key.value
    )
