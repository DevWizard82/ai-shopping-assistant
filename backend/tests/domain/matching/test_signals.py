from decimal import Decimal

import pytest

from app.domain.matching.policy import (
    MatchPolicy,
    MpnLevel,
    RegistryCompatibility,
    VariantDiscriminatorPolicy,
)
from app.domain.matching.results import (
    SignalDirection,
    SignalKind,
    SignalStrength,
)
from app.domain.matching.signals import (
    MatchCandidate,
    _canonical_value,
    build_category_signal,
    build_family_signals,
    build_variant_signals,
)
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
MODEL_NUMBER = AttributeKey("model_number")
STORAGE = AttributeKey("storage")
RAM = AttributeKey("ram")
SIM = AttributeKey("sim_configuration")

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
    mpn_level: MpnLevel | None = None,
) -> MatchCandidate:
    attributes = AttributeSet.from_observations(registry, observations)
    return MatchCandidate(
        attributes=attributes,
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


def signals(signal_kind: SignalKind, items) -> tuple:
    return tuple(item for item in items if item.kind is signal_kind)


# --- Candidate ------------------------------------------------------------


def test_candidate_validates_types():
    with pytest.raises(TypeError, match="AttributeSet"):
        MatchCandidate(attributes="set")

    with pytest.raises(TypeError, match="VariantIdentifiers"):
        MatchCandidate(
            attributes=AttributeSet(registry=SMARTPHONE_REGISTRY),
            identifiers="ids",
        )

    with pytest.raises(ValueError, match="MPN level"):
        MatchCandidate(
            attributes=AttributeSet(registry=SMARTPHONE_REGISTRY),
            mpn_level="nonsense",
        )


# --- Category signals ----------------------------------------------------


def test_category_signal_identical():
    result = build_family_signals(candidate(), candidate())
    category = signals(SignalKind.CATEGORY, result)

    assert len(category) == 1
    assert category[0].direction is SignalDirection.SUPPORTS
    assert category[0].strength is SignalStrength.WEAK


def test_category_signal_different_category():
    other = candidate(registry=AttributeRegistry("apparel.clothing", ()))

    category = signals(SignalKind.CATEGORY, build_family_signals(candidate(), other))

    assert category[0].direction is SignalDirection.OPPOSES
    assert category[0].strength is SignalStrength.DECISIVE


def test_category_signal_same_category_different_definitions():
    other_registry = AttributeRegistry(
        "electronics.smartphone",
        SMARTPHONE_REGISTRY.definitions[:1],
    )
    other = candidate(registry=other_registry)

    strict = signals(SignalKind.CATEGORY, build_family_signals(candidate(), other))[0]
    partial = signals(
        SignalKind.CATEGORY,
        build_family_signals(
            candidate(),
            other,
            policy=MatchPolicy(allow_partial_registry_comparison=True),
        ),
    )[0]

    assert strict.direction is SignalDirection.NEUTRAL
    assert strict.strength is SignalStrength.STRONG
    assert partial.strength is SignalStrength.WEAK


# --- Configuration signals ----------------------------------------------


def _identifier_identity_registry() -> AttributeRegistry:
    return AttributeRegistry(
        "test.category",
        (
            AttributeDefinition(
                key=AttributeKey("gtin"),
                kind=AttributeValueKind.IDENTIFIER,
                role=AttributeRole.IDENTITY,
                allowed_scalar_types=(Gtin,),
            ),
        ),
    )


def test_identifier_identity_attribute_is_a_configuration_signal():
    custom = candidate(registry=_identifier_identity_registry())

    result = build_family_signals(custom, custom)
    configuration = signals(SignalKind.CONFIGURATION, result)

    assert len(configuration) == 1
    assert configuration[0].direction is SignalDirection.NEUTRAL
    assert configuration[0].attribute_key == AttributeKey("gtin")
    assert all(item.direction is not SignalDirection.SUPPORTS for item in configuration)


@pytest.mark.parametrize(
    "policy",
    [
        MatchPolicy(strict_configuration=True),
    ],
)
def test_strict_configuration_rejects_identifier_identity(policy):
    custom = candidate(registry=_identifier_identity_registry())

    with pytest.raises(ValueError, match="must not accept"):
        build_family_signals(custom, custom, policy=policy)


# --- GTIN signals --------------------------------------------------------


def test_shared_unit_gtin_is_decisive_support():
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A),)))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A),)))

    signal = signals(SignalKind.GTIN, build_variant_signals(left, right))[0]

    assert signal.direction is SignalDirection.SUPPORTS
    assert signal.strength is SignalStrength.DECISIVE


def test_different_unit_gtin_is_strong_opposition():
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A),)))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_B),)))

    signal = signals(SignalKind.GTIN, build_variant_signals(left, right))[0]

    assert signal.direction is SignalDirection.OPPOSES
    assert signal.strength is SignalStrength.STRONG


def test_partially_shared_gtin_claims_are_neutral():
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A), gtin_claim(GTIN_B))))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A),)))

    signal = signals(SignalKind.GTIN, build_variant_signals(left, right))[0]

    assert signal.direction is SignalDirection.NEUTRAL


def test_missing_gtin_produces_no_gtin_signal():
    result = build_variant_signals(candidate(), candidate())

    assert signals(SignalKind.GTIN, result) == ()


def test_multipack_gtin_is_strong_not_decisive():
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A, GtinRole.MULTIPACK),)))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A, GtinRole.MULTIPACK),)))

    signal = signals(SignalKind.GTIN, build_variant_signals(left, right))[0]

    assert signal.direction is SignalDirection.SUPPORTS
    assert signal.strength is SignalStrength.STRONG


# --- MPN signals ---------------------------------------------------------


@pytest.mark.parametrize(
    ("level", "expected_strength"),
    [
        (MpnLevel.VARIANT, SignalStrength.STRONG),
        (MpnLevel.FAMILY, SignalStrength.WEAK),
        (MpnLevel.UNKNOWN, SignalStrength.WEAK),
    ],
)
def test_shared_scoped_mpn_positive_strength_by_level(level, expected_strength):
    left = candidate(ids=identifiers(mpns=(mpn_claim("SM-S938B"),)))
    right = candidate(ids=identifiers(mpns=(mpn_claim("SM-S938B"),)))

    signal = signals(
        SignalKind.MPN,
        build_variant_signals(left, right, policy=MatchPolicy(mpn_level=level)),
    )[0]

    assert signal.direction is SignalDirection.SUPPORTS
    assert signal.strength is expected_strength


def test_family_mpn_positive_remains_strong():
    left = candidate(ids=identifiers(mpns=(mpn_claim("SM-S938B"),)))
    right = candidate(ids=identifiers(mpns=(mpn_claim("SM-S938B"),)))

    signal = signals(SignalKind.MPN, build_family_signals(left, right))[0]

    assert signal.direction is SignalDirection.SUPPORTS
    assert signal.strength is SignalStrength.STRONG


@pytest.mark.parametrize(
    ("level", "expected_direction", "expected_strength"),
    [
        (MpnLevel.VARIANT, SignalDirection.OPPOSES, SignalStrength.STRONG),
        (MpnLevel.FAMILY, SignalDirection.OPPOSES, SignalStrength.WEAK),
        (MpnLevel.UNKNOWN, SignalDirection.NEUTRAL, SignalStrength.WEAK),
    ],
)
def test_different_mpn_strength_depends_on_level(
    level, expected_direction, expected_strength
):
    left = candidate(ids=identifiers(mpns=(mpn_claim("A"),)))
    right = candidate(ids=identifiers(mpns=(mpn_claim("B"),)))

    signal = signals(
        SignalKind.MPN,
        build_variant_signals(left, right, policy=MatchPolicy(mpn_level=level)),
    )[0]

    assert signal.direction is expected_direction
    assert signal.strength is expected_strength


def test_mpn_level_mismatch_is_a_configuration_signal():
    left = candidate(
        ids=identifiers(mpns=(mpn_claim("A"),)),
        mpn_level=MpnLevel.VARIANT,
    )
    right = candidate(
        ids=identifiers(mpns=(mpn_claim("A"),)),
        mpn_level=MpnLevel.UNKNOWN,
    )

    configuration = signals(
        SignalKind.CONFIGURATION, build_variant_signals(left, right)
    )

    assert len(configuration) == 1
    assert configuration[0].direction is SignalDirection.NEUTRAL
    assert "using unknown" in configuration[0].explanation


def test_unscoped_mpn_is_reported_as_ignored():
    left = candidate(ids=identifiers(mpns=(mpn_claim("A", None),)))
    right = candidate(ids=identifiers(mpns=(mpn_claim("A", None),)))

    mpn = signals(SignalKind.MPN, build_variant_signals(left, right))

    assert len(mpn) == 1
    assert mpn[0].direction is SignalDirection.NEUTRAL
    assert "unscoped" in mpn[0].explanation


# --- Brand and model signals --------------------------------------------


def test_brand_and_model_agreement():
    left = candidate(
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(MODEL, "Galaxy S25")),
    )
    right = candidate(
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(MODEL, "Galaxy S25")),
    )

    result = build_family_signals(left, right, policy=identity_policy())

    assert signals(SignalKind.BRAND, result)[0].direction is SignalDirection.SUPPORTS
    assert (
        signals(SignalKind.MODEL_NAME, result)[0].direction is SignalDirection.SUPPORTS
    )


def test_brand_mismatch_respects_decisiveness_policy():
    left = candidate(evidence(text_value(BRAND, "Samsung")))
    right = candidate(evidence(text_value(BRAND, "Apple")))

    decisive = signals(
        SignalKind.BRAND,
        build_family_signals(left, right, policy=identity_policy()),
    )[0]
    soft = signals(
        SignalKind.BRAND,
        build_family_signals(
            left,
            right,
            policy=identity_policy(brand_mismatch_is_decisive=False),
        ),
    )[0]

    assert decisive.direction is SignalDirection.OPPOSES
    assert decisive.strength is SignalStrength.DECISIVE
    assert soft.strength is SignalStrength.STRONG


def test_model_mismatch_respects_decisiveness_policy():
    left = candidate(evidence(text_value(MODEL, "S25")))
    right = candidate(evidence(text_value(MODEL, "S26")))

    soft = signals(
        SignalKind.MODEL_NAME,
        build_family_signals(left, right, policy=identity_policy()),
    )[0]
    decisive = signals(
        SignalKind.MODEL_NAME,
        build_family_signals(
            left,
            right,
            policy=identity_policy(model_mismatch_is_decisive=True),
        ),
    )[0]

    assert soft.strength is SignalStrength.STRONG
    assert decisive.strength is SignalStrength.DECISIVE


def test_unresolved_identity_group_is_neutral():
    left = candidate(evidence(text_value(BRAND, "Samsung")))
    right = candidate()

    result = build_family_signals(left, right, policy=identity_policy())

    assert signals(SignalKind.BRAND, result)[0].direction is SignalDirection.NEUTRAL


# --- Variant attribute signals ------------------------------------------


def _variant_policy(**kwargs) -> MatchPolicy:
    return MatchPolicy(
        variant=VariantDiscriminatorPolicy(mandatory_keys=(STORAGE,), **kwargs)
    )


def test_equal_mandatory_attribute_supports():
    left = candidate(evidence(storage_value(256)))
    right = candidate(evidence(storage_value(256)))

    result = build_variant_signals(left, right, policy=_variant_policy())

    attribute = signals(SignalKind.VARIANT_ATTRIBUTE, result)[0]
    completeness = signals(SignalKind.COMPLETENESS, result)[0]
    assert attribute.direction is SignalDirection.SUPPORTS
    assert attribute.attribute_key == STORAGE
    assert completeness.direction is SignalDirection.SUPPORTS


def test_contradictory_mandatory_attribute_opposes():
    left = candidate(evidence(storage_value(256)))
    right = candidate(evidence(storage_value(512)))

    result = build_variant_signals(left, right, policy=_variant_policy())

    assert (
        signals(SignalKind.VARIANT_ATTRIBUTE, result)[0].direction
        is SignalDirection.OPPOSES
    )
    assert (
        signals(SignalKind.COMPLETENESS, result)[0].direction is SignalDirection.OPPOSES
    )


def test_missing_mandatory_attribute_is_neutral():
    left = candidate()
    right = candidate()

    result = build_variant_signals(left, right, policy=_variant_policy())

    assert (
        signals(SignalKind.VARIANT_ATTRIBUTE, result)[0].direction
        is SignalDirection.NEUTRAL
    )
    assert (
        signals(SignalKind.COMPLETENESS, result)[0].direction is SignalDirection.NEUTRAL
    )


def test_optional_attribute_signal_strength():
    policy = MatchPolicy(
        variant=VariantDiscriminatorPolicy(
            mandatory_keys=(STORAGE,),
            optional_keys=(SIM,),
        )
    )
    equal = build_variant_signals(
        candidate(evidence(storage_value(256)), evidence(sim_value("nano_sim"))),
        candidate(evidence(storage_value(256)), evidence(sim_value("nano_sim"))),
        policy=policy,
    )
    different = build_variant_signals(
        candidate(
            evidence(storage_value(256)),
            evidence(sim_value("nano_sim", is_complete=True)),
        ),
        candidate(evidence(storage_value(256)), evidence(sim_value("esim"))),
        policy=policy,
    )

    equal_optional = next(
        item
        for item in signals(SignalKind.VARIANT_ATTRIBUTE, equal)
        if item.attribute_key == SIM
    )
    different_optional = next(
        item
        for item in signals(SignalKind.VARIANT_ATTRIBUTE, different)
        if item.attribute_key == SIM
    )

    assert equal_optional.direction is SignalDirection.SUPPORTS
    assert equal_optional.strength is SignalStrength.WEAK
    assert different_optional.direction is SignalDirection.OPPOSES
    assert different_optional.strength is SignalStrength.WEAK


def test_multi_valued_attribute_partial_and_contradiction():
    policy = MatchPolicy(variant=VariantDiscriminatorPolicy(mandatory_keys=(SIM,)))
    left = candidate(evidence(sim_value("nano_sim")))
    right = candidate(evidence(sim_value("nano_sim", "esim")))

    partial = signals(
        SignalKind.VARIANT_ATTRIBUTE,
        build_variant_signals(left, right, policy=policy),
    )[0]

    complete_left = candidate(evidence(sim_value("nano_sim", is_complete=True)))
    contradiction = signals(
        SignalKind.VARIANT_ATTRIBUTE,
        build_variant_signals(complete_left, right, policy=policy),
    )[0]

    assert partial.direction is SignalDirection.NEUTRAL
    assert contradiction.direction is SignalDirection.OPPOSES


def test_conflicting_mandatory_evidence_is_unresolved():
    left = candidate(
        evidence(storage_value(256)),
        evidence(storage_value(512)),
    )
    right = candidate(evidence(storage_value(256)))

    result = build_variant_signals(left, right, policy=_variant_policy())

    attribute = signals(SignalKind.VARIANT_ATTRIBUTE, result)[0]
    assert attribute.direction is SignalDirection.NEUTRAL
    assert "unresolved" in attribute.explanation


def test_signal_construction_is_deterministic():
    left = candidate(
        evidence(text_value(BRAND, "Samsung")),
        evidence(storage_value(256)),
    )
    right = candidate(
        evidence(text_value(BRAND, "Samsung")),
        evidence(storage_value(256)),
    )
    policy = identity_policy(
        variant=VariantDiscriminatorPolicy(mandatory_keys=(STORAGE,))
    )

    assert build_family_signals(left, right, policy=policy) == build_family_signals(
        left, right, policy=policy
    )
    assert build_variant_signals(left, right, policy=policy) == build_variant_signals(
        left, right, policy=policy
    )


# --- A2.5.3.2 corrections --------------------------------------------------


def test_different_gtins_are_neutral_for_family_but_negative_for_variant():
    left = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_A),)))
    right = candidate(ids=identifiers(gtins=(gtin_claim(GTIN_B),)))

    assert signals(SignalKind.GTIN, build_family_signals(left, right)) == ()

    variant = signals(SignalKind.GTIN, build_variant_signals(left, right))[0]
    assert variant.direction is SignalDirection.OPPOSES
    assert variant.strength is SignalStrength.STRONG


def _incompatible_registry() -> AttributeRegistry:
    # Same category, fewer definitions. "brand" is among the first two
    # alphabetically registered definitions.
    return AttributeRegistry(
        "electronics.smartphone", SMARTPHONE_REGISTRY.definitions[:2]
    )


def test_incompatible_registries_suppress_product_signals_by_default():
    left = candidate(
        evidence(text_value(BRAND, "Samsung")),
        ids=identifiers(
            gtins=(gtin_claim(GTIN_A),),
            mpns=(mpn_claim("SM-S938B"),),
        ),
    )
    right = candidate(
        evidence(text_value(BRAND, "Samsung")),
        registry=_incompatible_registry(),
        ids=identifiers(
            gtins=(gtin_claim(GTIN_A),),
            mpns=(mpn_claim("SM-S938B"),),
        ),
    )

    result = build_family_signals(left, right, policy=identity_policy())

    assert {item.kind for item in result} == {SignalKind.CATEGORY}
    assert result[0].direction is SignalDirection.NEUTRAL


def test_partial_registry_comparison_preserves_permitted_signals():
    left = candidate(
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(MODEL, "Galaxy S25")),
        ids=identifiers(
            gtins=(gtin_claim(GTIN_A),),
            mpns=(mpn_claim("SM-S938B"),),
        ),
    )
    right = candidate(
        evidence(text_value(BRAND, "Samsung")),
        registry=_incompatible_registry(),
        ids=identifiers(
            gtins=(gtin_claim(GTIN_A),),
            mpns=(mpn_claim("SM-S938B"),),
        ),
    )

    result = build_family_signals(
        left,
        right,
        policy=identity_policy(allow_partial_registry_comparison=True),
    )

    assert signals(SignalKind.BRAND, result)[0].direction is SignalDirection.SUPPORTS
    assert signals(SignalKind.GTIN, result)[0].direction is SignalDirection.SUPPORTS
    assert signals(SignalKind.MPN, result)[0].direction is SignalDirection.SUPPORTS
    # "model" is not defined in the right registry, so it stays unresolved.
    assert (
        signals(SignalKind.MODEL_NAME, result)[0].direction is SignalDirection.NEUTRAL
    )


WEIGHT = AttributeKey("weight")
SCREEN = AttributeKey("screen_size")

_WEIGHT_REGISTRY = AttributeRegistry(
    "test.measurement",
    (
        AttributeDefinition(
            key=WEIGHT,
            kind=AttributeValueKind.MEASUREMENT,
            role=AttributeRole.VARIANT_DEFINING,
            allowed_scalar_types=(AttributeMeasure,),
            allowed_units=(AttributeUnit.G, AttributeUnit.KG),
            canonical_unit=AttributeUnit.G,
        ),
    ),
)

_LENGTH_REGISTRY = AttributeRegistry(
    "test.length",
    (
        AttributeDefinition(
            key=SCREEN,
            kind=AttributeValueKind.MEASUREMENT,
            role=AttributeRole.VARIANT_DEFINING,
            allowed_scalar_types=(Quantity,),
            allowed_units=(Unit.MM, Unit.CM, Unit.INCH),
            canonical_unit=Unit.MM,
        ),
    ),
)

_INCH_REGISTRY = AttributeRegistry(
    "test.inexact",
    (
        AttributeDefinition(
            key=SCREEN,
            kind=AttributeValueKind.MEASUREMENT,
            role=AttributeRole.VARIANT_DEFINING,
            allowed_scalar_types=(Quantity,),
            allowed_units=(Unit.MM, Unit.CM, Unit.INCH),
            canonical_unit=Unit.INCH,
        ),
    ),
)


def _measurement_candidate(registry, key, scalar):
    return MatchCandidate(
        attributes=AttributeSet.from_observations(
            registry,
            [evidence(AttributeValue(key, (scalar,)))],
        )
    )


def _measurement_policy(key: AttributeKey) -> MatchPolicy:
    return MatchPolicy(variant=VariantDiscriminatorPolicy(mandatory_keys=(key,)))


def test_equivalent_measurements_compare_equal():
    left = _measurement_candidate(
        _WEIGHT_REGISTRY, WEIGHT, AttributeMeasure(Decimal(200), AttributeUnit.G)
    )
    right = _measurement_candidate(
        _WEIGHT_REGISTRY,
        WEIGHT,
        AttributeMeasure(Decimal("0.2"), AttributeUnit.KG),
    )

    signal = signals(
        SignalKind.VARIANT_ATTRIBUTE,
        build_variant_signals(left, right, policy=_measurement_policy(WEIGHT)),
    )[0]

    assert signal.direction is SignalDirection.SUPPORTS


def test_equivalent_length_measurements_compare_equal():
    left = _measurement_candidate(
        _LENGTH_REGISTRY, SCREEN, Quantity(Decimal("6.7"), Unit.INCH)
    )
    right = _measurement_candidate(
        _LENGTH_REGISTRY, SCREEN, Quantity(Decimal("17.018"), Unit.CM)
    )

    signal = signals(
        SignalKind.VARIANT_ATTRIBUTE,
        build_variant_signals(left, right, policy=_measurement_policy(SCREEN)),
    )[0]

    assert signal.direction is SignalDirection.SUPPORTS


def test_unequal_measurements_remain_contradictory():
    left = _measurement_candidate(
        _WEIGHT_REGISTRY, WEIGHT, AttributeMeasure(Decimal(200), AttributeUnit.G)
    )
    right = _measurement_candidate(
        _WEIGHT_REGISTRY,
        WEIGHT,
        AttributeMeasure(Decimal("0.3"), AttributeUnit.KG),
    )

    signal = signals(
        SignalKind.VARIANT_ATTRIBUTE,
        build_variant_signals(left, right, policy=_measurement_policy(WEIGHT)),
    )[0]

    assert signal.direction is SignalDirection.OPPOSES


def test_inexact_conversion_is_unresolved_not_rounded():
    # A validated AttributeSet cannot normally hold a value whose canonical
    # conversion is inexact, so exercise the comparison helper directly: it
    # must refuse to round.
    value = AttributeValue(SCREEN, (Quantity(Decimal(10), Unit.MM),))
    definition = _INCH_REGISTRY.require(SCREEN)

    assert _canonical_value(value, definition) is None


def test_measurement_comparison_does_not_mutate_sources():
    left = _measurement_candidate(
        _WEIGHT_REGISTRY, WEIGHT, AttributeMeasure(Decimal(200), AttributeUnit.G)
    )
    right = _measurement_candidate(
        _WEIGHT_REGISTRY,
        WEIGHT,
        AttributeMeasure(Decimal("0.2"), AttributeUnit.KG),
    )
    left_entries = left.attributes.entries
    right_resolution = right.attributes.require(WEIGHT)

    build_variant_signals(left, right, policy=_measurement_policy(WEIGHT))

    assert left.attributes.entries is left_entries
    assert right.attributes.require(WEIGHT) == right_resolution
    stored = right.attributes.require(WEIGHT).value.values[0]
    assert stored.unit is AttributeUnit.KG


def test_build_category_signal_different_category_is_decisive_opposition():
    result = build_category_signal(
        RegistryCompatibility.DIFFERENT_CATEGORY,
        MatchPolicy(),
    )

    assert result.kind is SignalKind.CATEGORY
    assert result.direction is SignalDirection.OPPOSES
    assert result.strength is SignalStrength.DECISIVE
    assert result.attribute_key is None


def test_build_category_signal_preserves_existing_semantics():
    identical = build_category_signal(
        RegistryCompatibility.IDENTICAL,
        MatchPolicy(),
    )
    strict = build_category_signal(
        RegistryCompatibility.SAME_CATEGORY_DIFFERENT_DEFINITIONS,
        MatchPolicy(),
    )
    partial = build_category_signal(
        RegistryCompatibility.SAME_CATEGORY_DIFFERENT_DEFINITIONS,
        MatchPolicy(allow_partial_registry_comparison=True),
    )

    assert identical.direction is SignalDirection.SUPPORTS
    assert identical.strength is SignalStrength.WEAK
    assert strict.direction is SignalDirection.NEUTRAL
    assert strict.strength is SignalStrength.STRONG
    assert partial.direction is SignalDirection.NEUTRAL
    assert partial.strength is SignalStrength.WEAK
