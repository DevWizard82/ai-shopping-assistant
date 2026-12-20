from decimal import Decimal

import pytest

from app.domain.matching.family_key import build_family_key
from app.domain.matching.variant_key import (
    VariantKey,
    _variant_token,
    build_variant_key,
)
from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeValue,
    CategoricalValue,
    InvalidAttributeValue,
)
from app.domain.normalization.attributes import (
    AttributeDefinition,
    AttributeRegistry,
    AttributeRole,
    AttributeValueKind,
)
from app.domain.normalization.identifiers import Gtin
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit
from app.domain.normalization.values import Evidence, SourceKind, SourceRef, ValueState

STORAGE = AttributeKey("storage")
RAM = AttributeKey("ram")
COLOR = AttributeKey("color")
SIM = AttributeKey("sim_configuration")
PROCESSOR = AttributeKey("processor")

FAMILY_KEY = build_family_key(AttributeSet(registry=SMARTPHONE_REGISTRY))


def make_source(field: str = "title") -> SourceRef:
    return SourceRef(kind=SourceKind.LISTING_TITLE, field=field)


def evidence(
    value,
    state: ValueState = ValueState.EXPLICIT,
    field: str = "title",
) -> Evidence:
    return Evidence(value=value, state=state, source=make_source(field))


def make_set(registry: AttributeRegistry, *observations) -> AttributeSet:
    return AttributeSet.from_observations(registry, observations)


def key_of(registry: AttributeRegistry, *observations) -> VariantKey:
    attributes = make_set(registry, *observations)
    return build_variant_key(attributes, build_family_key(attributes))


def storage_value(gigabytes) -> AttributeValue:
    return AttributeValue(STORAGE, (Quantity(Decimal(gigabytes), Unit.GB),))


def complete_variant_observations() -> tuple[Evidence, ...]:
    return (
        evidence(AttributeValue(RAM, (Quantity(Decimal(8), Unit.GB),))),
        evidence(storage_value(256)),
        evidence(AttributeValue(COLOR, (CategoricalValue("color", "black"),))),
        evidence(AttributeValue(SIM, (CategoricalValue("sim_type", "nano_sim"),))),
    )


# --- Value object ---------------------------------------------------------


def test_valid_construction_sorts_components_and_unresolved():
    key = VariantKey(
        family=FAMILY_KEY,
        components=((STORAGE, ("b", "a", "a")),),
        unresolved=(RAM, RAM),
    )

    assert key.components == ((STORAGE, ("a", "b")),)
    assert key.unresolved == (RAM,)
    assert key.registry is SMARTPHONE_REGISTRY


def test_invalid_family_type_is_rejected():
    with pytest.raises(TypeError, match="FamilyKey"):
        VariantKey(family="family", components=())


@pytest.mark.parametrize("key", ["storage", None])
def test_component_keys_must_be_attribute_keys(key):
    with pytest.raises(TypeError, match="AttributeKey"):
        VariantKey(family=FAMILY_KEY, components=((key, ("token",)),))


@pytest.mark.parametrize("token", ["", None, 5])
def test_component_tokens_must_be_non_empty_strings(token):
    with pytest.raises(TypeError, match="tokens"):
        VariantKey(family=FAMILY_KEY, components=((STORAGE, (token,)),))


def test_component_must_have_tokens():
    with pytest.raises(ValueError, match="no tokens"):
        VariantKey(family=FAMILY_KEY, components=((STORAGE, ()),))


def test_duplicate_component_keys_are_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        VariantKey(
            family=FAMILY_KEY,
            components=((STORAGE, ("a",)), (STORAGE, ("b",))),
        )


@pytest.mark.parametrize("key", ["storage", None, 5])
def test_unresolved_entries_must_be_attribute_keys(key):
    with pytest.raises(TypeError, match="AttributeKey"):
        VariantKey(family=FAMILY_KEY, components=(), unresolved=(key,))


def test_resolved_and_unresolved_keys_must_not_overlap():
    with pytest.raises(ValueError, match="both resolved and unresolved"):
        VariantKey(
            family=FAMILY_KEY,
            components=((STORAGE, ("a",)),),
            unresolved=(STORAGE,),
        )


@pytest.mark.parametrize("key", [PROCESSOR, AttributeKey("not.registered")])
def test_keys_must_be_registered_variant_defining_attributes(key):
    with pytest.raises(ValueError, match="VARIANT_DEFINING"):
        VariantKey(family=FAMILY_KEY, components=((key, ("a",)),))

    with pytest.raises(ValueError, match="VARIANT_DEFINING"):
        VariantKey(family=FAMILY_KEY, components=(), unresolved=(key,))


# --- Construction ---------------------------------------------------------


def test_single_valued_attribute_is_projected():
    key = key_of(SMARTPHONE_REGISTRY, evidence(storage_value(256)))

    assert (STORAGE, ("quantity:GB:256",)) in key.components
    assert RAM in key.unresolved
    assert key.is_complete is False


def test_multi_valued_attribute_keeps_sorted_tokens():
    value = AttributeValue(
        SIM,
        (
            CategoricalValue("sim_type", "nano_sim"),
            CategoricalValue("sim_type", "esim"),
        ),
    )

    key = key_of(SMARTPHONE_REGISTRY, evidence(value))
    tokens = dict(key.components)[SIM]

    assert tokens == ("categorical:sim_type:esim", "categorical:sim_type:nano_sim")


@pytest.mark.parametrize(
    "state", [ValueState.EXPLICIT, ValueState.EXTRACTED, ValueState.MANUAL]
)
def test_concrete_states_are_included(state):
    key = key_of(
        SMARTPHONE_REGISTRY,
        evidence(storage_value(256), state),
    )

    assert STORAGE not in key.unresolved


def test_missing_values_are_unresolved():
    key = key_of(SMARTPHONE_REGISTRY)

    assert key.components == ()
    assert set(key.unresolved) == {RAM, STORAGE, COLOR, SIM}
    assert key.is_complete is False


@pytest.mark.parametrize("state", [ValueState.UNKNOWN, ValueState.AMBIGUOUS])
def test_unknown_and_ambiguous_values_are_unresolved(state):
    observation = evidence(
        InvalidAttributeValue(STORAGE, "??", "uncertain"),
        state,
    )

    key = key_of(SMARTPHONE_REGISTRY, observation)

    assert STORAGE in key.unresolved
    assert STORAGE not in dict(key.components)


def test_conflicting_resolution_is_unresolved_and_never_uses_retained_value():
    retained = evidence(storage_value(256), ValueState.MANUAL)
    conflicting = evidence(storage_value(512), ValueState.EXTRACTED)

    attributes = make_set(SMARTPHONE_REGISTRY, retained, conflicting)
    resolution = attributes.require(STORAGE)

    key = build_variant_key(attributes, build_family_key(attributes))

    assert resolution.state is ValueState.CONFLICTING
    assert resolution.value == storage_value(256)
    assert STORAGE in key.unresolved
    assert STORAGE not in dict(key.components)


def test_exact_unit_conversion_is_used():
    key = key_of(
        SMARTPHONE_REGISTRY,
        evidence(AttributeValue(STORAGE, (Quantity(Decimal(1), Unit.GiB),))),
    )

    assert dict(key.components)[STORAGE] == ("quantity:GB:1.073741824",)


def test_inexact_conversion_has_no_token():
    definition = AttributeDefinition(
        key=STORAGE,
        kind=AttributeValueKind.MEASUREMENT,
        role=AttributeRole.VARIANT_DEFINING,
        allowed_scalar_types=(Quantity,),
        allowed_units=(Unit.MM, Unit.CM, Unit.INCH),
        canonical_unit=Unit.INCH,
    )

    assert _variant_token(Quantity(Decimal(10), Unit.MM), definition) is None


def test_identifier_scalar_types_are_unresolved():
    identifier_key = AttributeKey("gtin")
    registry = AttributeRegistry(
        "test.category",
        (
            AttributeDefinition(
                key=identifier_key,
                kind=AttributeValueKind.IDENTIFIER,
                role=AttributeRole.VARIANT_DEFINING,
                allowed_scalar_types=(Gtin,),
            ),
        ),
    )
    attributes = make_set(
        registry,
        evidence(AttributeValue(identifier_key, (Gtin.parse("4006381333931"),))),
    )

    key = build_variant_key(attributes, build_family_key(attributes))

    assert key.components == ()
    assert key.unresolved == (identifier_key,)


def test_empty_variant_defining_registry_is_structurally_complete():
    registry = AttributeRegistry(
        "test.category",
        (
            AttributeDefinition(
                key=AttributeKey("brand"),
                kind=AttributeValueKind.TEXT,
                role=AttributeRole.IDENTITY,
                allowed_scalar_types=(NormalizedText,),
            ),
        ),
    )
    attributes = make_set(registry)

    key = build_variant_key(attributes, build_family_key(attributes))

    assert key.expected_keys == ()
    assert key.components == ()
    assert key.unresolved == ()
    assert key.is_complete is True


def test_family_key_correspondence_is_required():
    attributes = make_set(SMARTPHONE_REGISTRY, evidence(storage_value(256)))
    other_family = build_family_key(
        AttributeSet(registry=AttributeRegistry("other.category", ()))
    )

    with pytest.raises(ValueError, match="does not correspond"):
        build_variant_key(attributes, other_family)

    same_category_wrong_identity = build_family_key(
        make_set(
            SMARTPHONE_REGISTRY,
            evidence(
                AttributeValue(AttributeKey("brand"), (NormalizedText("Samsung"),))
            ),
        )
    )
    with pytest.raises(ValueError, match="does not correspond"):
        build_variant_key(attributes, same_category_wrong_identity)


def test_construction_is_deterministic():
    observations = complete_variant_observations()

    first = key_of(SMARTPHONE_REGISTRY, *observations)
    second = key_of(SMARTPHONE_REGISTRY, *observations)

    assert first == second
    assert hash(first) == hash(second)


def test_registry_identity_participates_in_equality():
    other_registry = AttributeRegistry(
        "electronics.smartphone",
        tuple(
            definition
            for definition in SMARTPHONE_REGISTRY.definitions
            if definition.key.value != "processor"
        ),
    )

    first = key_of(SMARTPHONE_REGISTRY, evidence(storage_value(256)))
    second = key_of(other_registry, evidence(storage_value(256)))

    assert first != second


# --- Completeness ---------------------------------------------------------


def test_all_expected_keys_resolved_is_complete():
    key = key_of(SMARTPHONE_REGISTRY, *complete_variant_observations())

    assert set(key.expected_keys) == {RAM, STORAGE, COLOR, SIM}
    assert key.unresolved == ()
    assert key.is_complete is True


def test_one_unresolved_key_is_incomplete():
    observations = complete_variant_observations()[:-1]

    key = key_of(SMARTPHONE_REGISTRY, *observations)

    assert key.unresolved == (SIM,)
    assert key.is_complete is False


def test_structural_completeness_does_not_claim_identity_sufficiency():
    key = key_of(SMARTPHONE_REGISTRY, *complete_variant_observations())

    assert key.is_complete is True
    assert key.family.is_complete is False
    assert not hasattr(key, "is_sufficient")
