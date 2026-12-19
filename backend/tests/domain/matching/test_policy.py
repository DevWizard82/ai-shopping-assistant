from dataclasses import FrozenInstanceError

import pytest

from app.domain.matching.policy import (
    BoundDiscriminatorPolicy,
    MatchPolicy,
    MpnLevel,
    RegistryCompatibility,
    VariantDiscriminatorPolicy,
    identifier_like_identity_keys,
    shared_mpn_level,
)
from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import AttributeKey
from app.domain.normalization.attributes import (
    AttributeDefinition,
    AttributeRegistry,
    AttributeRole,
    AttributeValueKind,
)
from app.domain.normalization.identifiers import Gtin
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY

STORAGE = AttributeKey("storage")
BRAND = AttributeKey("brand")
PROCESSOR = AttributeKey("processor")
RAM = AttributeKey("ram")


def registry(
    category: str = "electronics.smartphone", definitions=()
) -> AttributeRegistry:
    return AttributeRegistry(category, tuple(definitions))


# --- VariantDiscriminatorPolicy ------------------------------------------


def test_variant_policy_defaults():
    policy = VariantDiscriminatorPolicy()

    assert policy.mandatory_keys is None
    assert policy.optional_keys == ()
    assert policy.min_resolved_mandatory is None


def test_none_uses_registry_defaults_and_empty_tuple_is_explicit():
    default = VariantDiscriminatorPolicy().bind(SMARTPHONE_REGISTRY)
    explicit = VariantDiscriminatorPolicy(mandatory_keys=()).bind(SMARTPHONE_REGISTRY)

    expected = {
        definition.key
        for definition in SMARTPHONE_REGISTRY.definitions
        if definition.role is AttributeRole.VARIANT_DEFINING
    }
    assert set(default.mandatory_keys) == expected
    assert default.threshold == len(expected)

    assert explicit.mandatory_keys == ()
    assert explicit.threshold == 0


def test_threshold_none_uses_the_full_mandatory_set():
    bound = VariantDiscriminatorPolicy(mandatory_keys=(STORAGE, RAM)).bind(
        SMARTPHONE_REGISTRY
    )

    assert bound.threshold == 2


def test_threshold_zero_is_raised_to_one():
    bound = VariantDiscriminatorPolicy(
        mandatory_keys=(STORAGE,), min_resolved_mandatory=0
    ).bind(SMARTPHONE_REGISTRY)

    assert bound.threshold == 1


def test_partial_threshold_is_kept():
    bound = VariantDiscriminatorPolicy(
        mandatory_keys=(STORAGE, RAM), min_resolved_mandatory=1
    ).bind(SMARTPHONE_REGISTRY)

    assert bound.threshold == 1


def test_threshold_above_explicit_mandatory_set_is_rejected_at_construction():
    with pytest.raises(ValueError, match="exceeds"):
        VariantDiscriminatorPolicy(mandatory_keys=(STORAGE,), min_resolved_mandatory=2)


def test_threshold_above_registry_default_set_is_rejected_at_binding():
    policy = VariantDiscriminatorPolicy(min_resolved_mandatory=30)

    with pytest.raises(ValueError, match="exceeds"):
        policy.bind(SMARTPHONE_REGISTRY)


@pytest.mark.parametrize("threshold", [-1])
def test_negative_threshold_is_rejected(threshold):
    with pytest.raises(ValueError, match="non-negative"):
        VariantDiscriminatorPolicy(min_resolved_mandatory=threshold)


@pytest.mark.parametrize("threshold", [True, False, 1.5, "2"])
def test_non_integer_threshold_is_rejected(threshold):
    with pytest.raises(TypeError, match="int"):
        VariantDiscriminatorPolicy(min_resolved_mandatory=threshold)


def test_duplicate_and_overlapping_keys_are_rejected():
    with pytest.raises(ValueError, match="unique"):
        VariantDiscriminatorPolicy(mandatory_keys=(STORAGE, STORAGE))

    with pytest.raises(ValueError, match="unique"):
        VariantDiscriminatorPolicy(optional_keys=(STORAGE, STORAGE))

    with pytest.raises(ValueError, match="overlap"):
        VariantDiscriminatorPolicy(mandatory_keys=(STORAGE,), optional_keys=(STORAGE,))


def test_keys_are_normalized_in_order():
    policy = VariantDiscriminatorPolicy(
        mandatory_keys=(STORAGE, RAM),
        optional_keys=(AttributeKey("color"), AttributeKey("sim_configuration")),
    )

    assert policy.mandatory_keys == (RAM, STORAGE)
    assert policy.optional_keys == (
        AttributeKey("color"),
        AttributeKey("sim_configuration"),
    )


@pytest.mark.parametrize("key", ["storage", None, 5])
def test_keys_must_be_attribute_keys(key):
    with pytest.raises(TypeError, match="AttributeKey"):
        VariantDiscriminatorPolicy(mandatory_keys=(key,))


def test_binding_validates_registry_membership_and_role():
    with pytest.raises(ValueError, match="not registered"):
        VariantDiscriminatorPolicy(mandatory_keys=(AttributeKey("nope"),)).bind(
            SMARTPHONE_REGISTRY
        )

    with pytest.raises(ValueError, match="VARIANT_DEFINING"):
        VariantDiscriminatorPolicy(mandatory_keys=(PROCESSOR,)).bind(
            SMARTPHONE_REGISTRY
        )


def test_bound_policy_invariants():
    with pytest.raises(ValueError, match="positive threshold"):
        BoundDiscriminatorPolicy((STORAGE,), (), 0)

    with pytest.raises(ValueError, match="exceeds"):
        BoundDiscriminatorPolicy((STORAGE,), (), 2)

    with pytest.raises(TypeError, match="int"):
        BoundDiscriminatorPolicy((), (), True)


# --- MatchPolicy ----------------------------------------------------------


def test_match_policy_defaults():
    policy = MatchPolicy()

    assert policy.mpn_level is MpnLevel.UNKNOWN
    assert policy.brand_mismatch_is_decisive is True
    assert policy.model_mismatch_is_decisive is False
    assert policy.allow_partial_registry_comparison is False
    assert policy.strict_configuration is False


def test_match_policy_coerces_and_validates():
    assert MatchPolicy(mpn_level="variant").mpn_level is MpnLevel.VARIANT

    with pytest.raises(ValueError, match="MPN level"):
        MatchPolicy(mpn_level="nonsense")

    with pytest.raises(TypeError, match="variant"):
        MatchPolicy(variant="default")

    with pytest.raises(TypeError, match="bool"):
        MatchPolicy(strict_configuration=1)


def test_category_alias_resolution():
    policy = MatchPolicy(
        category_aliases=(("phone", "electronics.smartphone"), ("mobile", "phone"))
    )

    assert policy.resolved_category("mobile") == "electronics.smartphone"
    assert (
        policy.resolved_category("electronics.smartphone") == "electronics.smartphone"
    )


def test_category_alias_cycle_is_rejected():
    policy = MatchPolicy(category_aliases=(("a", "b"), ("b", "a")))

    with pytest.raises(ValueError, match="cycle"):
        policy.resolved_category("a")


def test_category_alias_validation():
    with pytest.raises(ValueError, match="pair"):
        MatchPolicy(category_aliases=(("a",),))

    with pytest.raises(ValueError, match="empty"):
        MatchPolicy(category_aliases=(("", "b"),))

    with pytest.raises(ValueError, match="duplicate"):
        MatchPolicy(category_aliases=(("a", "b"), ("a", "c")))


def test_registry_compatibility():
    policy = MatchPolicy()
    identical_left = AttributeSet(registry=SMARTPHONE_REGISTRY)
    identical_right = AttributeSet(registry=SMARTPHONE_REGISTRY)
    same_category = AttributeSet(
        registry=registry(definitions=SMARTPHONE_REGISTRY.definitions[:2])
    )
    different_category = AttributeSet(registry=registry("apparel.clothing"))

    assert (
        policy.registry_compatibility(identical_left, identical_right)
        is RegistryCompatibility.IDENTICAL
    )
    assert (
        policy.registry_compatibility(identical_left, same_category)
        is RegistryCompatibility.SAME_CATEGORY_DIFFERENT_DEFINITIONS
    )
    assert (
        policy.registry_compatibility(identical_left, different_category)
        is RegistryCompatibility.DIFFERENT_CATEGORY
    )


def test_category_alias_makes_categories_compatible():
    policy = MatchPolicy(category_aliases=(("phone", "electronics.smartphone"),))
    left = AttributeSet(registry=registry("phone"))
    right = AttributeSet(registry=SMARTPHONE_REGISTRY)

    assert (
        policy.registry_compatibility(left, right)
        is RegistryCompatibility.SAME_CATEGORY_DIFFERENT_DEFINITIONS
    )


# --- MPN levels and identifier-like identity ------------------------------


def test_shared_mpn_level_is_conservative():
    assert shared_mpn_level(MpnLevel.UNKNOWN, MpnLevel.VARIANT) == (
        MpnLevel.UNKNOWN,
        True,
    )
    assert shared_mpn_level(MpnLevel.FAMILY, MpnLevel.VARIANT) == (
        MpnLevel.FAMILY,
        True,
    )
    assert shared_mpn_level(MpnLevel.VARIANT, MpnLevel.VARIANT) == (
        MpnLevel.VARIANT,
        False,
    )


def test_identifier_like_identity_keys_are_detected():
    assert identifier_like_identity_keys(SMARTPHONE_REGISTRY) == ()

    definition = AttributeDefinition(
        key=AttributeKey("gtin"),
        kind=AttributeValueKind.IDENTIFIER,
        role=AttributeRole.IDENTITY,
        allowed_scalar_types=(Gtin,),
    )
    custom = registry(definitions=(definition,))

    assert identifier_like_identity_keys(custom) == (AttributeKey("gtin"),)

    with pytest.raises(TypeError, match="AttributeRegistry"):
        identifier_like_identity_keys("registry")


def test_policy_is_frozen():
    policy = MatchPolicy()

    with pytest.raises(FrozenInstanceError):
        policy.mpn_level = MpnLevel.VARIANT


# --- Registry validation --------------------------------------------------


def test_policy_registry_validation_accepts_identity_keys():
    MatchPolicy(
        brand_keys=(BRAND,),
        model_name_keys=(AttributeKey("model"),),
        model_number_keys=(AttributeKey("model_number"),),
    ).validate_registry(SMARTPHONE_REGISTRY)


def test_policy_registry_validation_rejects_unregistered_key():
    with pytest.raises(ValueError, match="not registered"):
        MatchPolicy(brand_keys=(AttributeKey("nope"),)).validate_registry(
            SMARTPHONE_REGISTRY
        )


def test_policy_registry_validation_rejects_non_identity_role():
    with pytest.raises(ValueError, match="IDENTITY"):
        MatchPolicy(brand_keys=(PROCESSOR,)).validate_registry(SMARTPHONE_REGISTRY)


def test_policy_registry_validation_rejects_overlapping_groups():
    with pytest.raises(ValueError, match="multiple identity groups"):
        MatchPolicy(
            brand_keys=(BRAND,),
            model_name_keys=(BRAND,),
        ).validate_registry(SMARTPHONE_REGISTRY)


def test_policy_rejects_duplicate_keys_within_a_group():
    with pytest.raises(ValueError, match="unique"):
        MatchPolicy(brand_keys=(BRAND, BRAND))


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


def test_identifier_identity_attribute_is_accepted_by_default():
    MatchPolicy().validate_registry(_identifier_identity_registry())


def test_strict_configuration_rejects_identifier_identity_at_validation():
    with pytest.raises(ValueError, match="must not accept"):
        MatchPolicy(strict_configuration=True).validate_registry(
            _identifier_identity_registry()
        )
