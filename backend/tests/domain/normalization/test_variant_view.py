from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeValue,
    InvalidAttributeValue,
)
from app.domain.normalization.attributes import (
    AttributeDefinition,
    AttributeRegistry,
    AttributeRole,
    AttributeValueKind,
)
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit
from app.domain.normalization.values import (
    Evidence,
    SourceKind,
    SourceRef,
    ValueState,
)
from app.domain.normalization.variant_view import (
    VariantAttribute,
    VariantSignatureView,
    build_variant_signature_view,
)

BRAND = AttributeKey("brand")
MODEL = AttributeKey("model")
STORAGE = AttributeKey("storage")
WIFI = AttributeKey("wifi")


def make_source(field: str = "title") -> SourceRef:
    return SourceRef(kind=SourceKind.LISTING_TITLE, field=field)


def evidence(
    value,
    state: ValueState = ValueState.EXTRACTED,
    field: str = "title",
) -> Evidence:
    return Evidence(value=value, state=state, source=make_source(field))


def make_set(*observations) -> AttributeSet:
    return AttributeSet.from_observations(SMARTPHONE_REGISTRY, observations)


def text_value(key: AttributeKey, text: str) -> AttributeValue:
    return AttributeValue(key, (NormalizedText(text),))


def record(view: VariantSignatureView, key: AttributeKey) -> VariantAttribute:
    found = view.get(key)
    assert found is not None
    return found


# --- Structure ------------------------------------------------------------


def test_empty_attribute_set_still_exposes_every_registered_key():
    view = build_variant_signature_view(AttributeSet(registry=SMARTPHONE_REGISTRY))

    assert view.category == "electronics.smartphone"
    assert len(view.identity) == 3
    assert len(view.variant_defining) == 4
    assert len(view.descriptive) == 16
    assert len(view.keys()) == len(SMARTPHONE_REGISTRY.definitions)

    for group in (view.identity, view.variant_defining, view.descriptive):
        for item in group:
            assert item.resolution is None
            assert item.value is None
            assert item.state is ValueState.MISSING
            assert item.evidence_count == 0
            assert item.is_resolved is False

    assert view.resolved_components == ()
    assert set(view.unresolved_variant_defining) == {
        AttributeKey("ram"),
        STORAGE,
        AttributeKey("color"),
        AttributeKey("sim_configuration"),
    }


def test_all_existing_roles_are_grouped():
    view = build_variant_signature_view(AttributeSet(registry=SMARTPHONE_REGISTRY))

    assert {item.role for item in view.identity} == {AttributeRole.IDENTITY}
    assert {item.role for item in view.variant_defining} == {
        AttributeRole.VARIANT_DEFINING
    }
    assert {item.role for item in view.descriptive} == {AttributeRole.DESCRIPTIVE}


def test_multiple_attributes_share_each_role_group():
    view = build_variant_signature_view(AttributeSet(registry=SMARTPHONE_REGISTRY))

    assert len(view.identity) == 3
    assert len(view.variant_defining) == 4
    assert len(view.descriptive) == 16


def test_missing_registered_attribute_is_present_as_missing():
    view = build_variant_signature_view(AttributeSet(registry=SMARTPHONE_REGISTRY))

    storage = record(view, STORAGE)

    assert storage.resolution is None
    assert storage.state is ValueState.MISSING
    assert storage.value is None


def test_concrete_selected_values_are_exposed():
    attributes = make_set(
        evidence(text_value(BRAND, "Samsung"), ValueState.EXPLICIT),
        evidence(text_value(MODEL, "Galaxy S25"), ValueState.EXPLICIT),
    )

    view = build_variant_signature_view(attributes)

    brand = record(view, BRAND)
    assert brand.state is ValueState.EXPLICIT
    assert brand.value == text_value(BRAND, "Samsung")
    assert brand.is_resolved is True
    assert (BRAND, brand.value.values) in view.resolved_components


def test_resolved_variant_defining_component_is_exposed():
    storage = AttributeValue(STORAGE, (Quantity(Decimal(256), Unit.GB),))
    attributes = make_set(evidence(storage))

    view = build_variant_signature_view(attributes)

    assert (STORAGE, storage.values) in view.resolved_components
    assert STORAGE not in view.unresolved_variant_defining


def test_unknown_and_ambiguous_states_are_preserved():
    unknown = evidence(
        InvalidAttributeValue(STORAGE, "256 XB", "unknown_unit"),
        ValueState.UNKNOWN,
    )
    ambiguous = evidence(
        InvalidAttributeValue(WIFI, "wifi 6 or 6e", "ambiguous"),
        ValueState.AMBIGUOUS,
    )
    attributes = make_set(unknown, ambiguous)

    view = build_variant_signature_view(attributes)

    unknown_record = record(view, STORAGE)
    assert unknown_record.state is ValueState.UNKNOWN
    assert unknown_record.has_unknown_evidence is True
    assert unknown_record.has_invalid_observations is True

    ambiguous_record = record(view, WIFI)
    assert ambiguous_record.state is ValueState.AMBIGUOUS
    assert ambiguous_record.has_ambiguous_evidence is True


def test_conflicting_state_with_retained_value_is_preserved():
    attributes = make_set(
        evidence(text_value(BRAND, "Samsung"), ValueState.MANUAL),
        evidence(text_value(BRAND, "Apple"), ValueState.EXTRACTED),
    )

    view = build_variant_signature_view(attributes)
    brand = record(view, BRAND)

    assert brand.state is ValueState.CONFLICTING
    assert brand.value == text_value(BRAND, "Samsung")
    assert brand.has_conflict is True


def test_conflicting_state_without_value_is_preserved():
    attributes = make_set(
        evidence(text_value(BRAND, "Samsung"), ValueState.EXPLICIT),
        evidence(text_value(BRAND, "Apple"), ValueState.EXPLICIT),
    )

    view = build_variant_signature_view(attributes)
    brand = record(view, BRAND)

    assert brand.state is ValueState.CONFLICTING
    assert brand.value is None
    assert brand.has_conflict is True


def test_conflicting_variant_defining_key_is_reported():
    attributes = make_set(
        evidence(
            AttributeValue(STORAGE, (Quantity(Decimal(256), Unit.GB),)),
            ValueState.MANUAL,
        ),
        evidence(
            AttributeValue(STORAGE, (Quantity(Decimal(512), Unit.GB),)),
            ValueState.EXTRACTED,
        ),
    )

    view = build_variant_signature_view(attributes)

    assert STORAGE in view.conflicting_variant_defining
    assert STORAGE in view.unresolved_variant_defining


def test_invalid_observations_are_not_discarded():
    invalid = evidence(
        InvalidAttributeValue(STORAGE, "256 XB", "unknown_unit"),
        ValueState.UNKNOWN,
    )
    attributes = make_set(invalid)

    view = build_variant_signature_view(attributes)
    storage = record(view, STORAGE)

    assert storage.has_invalid_observations is True
    assert invalid in storage.resolution.evidence


# --- Determinism, provenance and immutability ----------------------------


def test_groups_and_keys_are_deterministically_ordered():
    observations = (
        evidence(text_value(MODEL, "S25"), ValueState.EXPLICIT),
        evidence(text_value(BRAND, "Samsung"), ValueState.EXPLICIT),
    )

    forward = build_variant_signature_view(make_set(*observations))
    reverse = build_variant_signature_view(make_set(*reversed(observations)))

    assert forward == reverse
    assert hash(forward) == hash(reverse)

    for group in (forward.identity, forward.variant_defining, forward.descriptive):
        assert [item.key.value for item in group] == sorted(
            item.key.value for item in group
        )


def test_provenance_and_evidence_are_preserved_by_reference():
    attributes = make_set(
        evidence(text_value(BRAND, "Samsung"), ValueState.EXPLICIT),
        evidence(text_value(BRAND, "Apple"), ValueState.EXTRACTED),
    )

    view = build_variant_signature_view(attributes)
    brand = record(view, BRAND)

    assert brand.resolution is attributes.require(BRAND)
    assert brand.resolution.evidence == attributes.require(BRAND).evidence


def test_view_is_immutable_and_hashable():
    view = build_variant_signature_view(AttributeSet(registry=SMARTPHONE_REGISTRY))
    identical = build_variant_signature_view(AttributeSet(registry=SMARTPHONE_REGISTRY))

    assert view == identical
    assert hash(view) == hash(identical)

    with pytest.raises(FrozenInstanceError):
        view.category = "other"

    with pytest.raises((AttributeError, TypeError)):
        view.extra = "nope"


def test_variant_attribute_is_immutable():
    item = VariantAttribute(key=BRAND, role=AttributeRole.IDENTITY, resolution=None)

    with pytest.raises(FrozenInstanceError):
        item.role = AttributeRole.DESCRIPTIVE


def test_variant_attribute_derives_state_for_absent_resolution():
    item = VariantAttribute(
        key=BRAND,
        role="identity",
        resolution=None,
    )

    assert item.role is AttributeRole.IDENTITY
    assert item.state is ValueState.MISSING
    assert item.value is None
    assert item.evidence_count == 0


def test_different_registries_and_roles_produce_different_views():
    key = AttributeKey("shared")

    def registry(category: str, role: AttributeRole) -> AttributeRegistry:
        return AttributeRegistry(
            category,
            (
                AttributeDefinition(
                    key=key,
                    kind=AttributeValueKind.TEXT,
                    role=role,
                    allowed_scalar_types=(NormalizedText,),
                ),
            ),
        )

    observation = evidence(AttributeValue(key, (NormalizedText("x"),)))

    descriptive = build_variant_signature_view(
        AttributeSet.from_observations(
            registry("category.a", AttributeRole.DESCRIPTIVE), [observation]
        )
    )
    variant = build_variant_signature_view(
        AttributeSet.from_observations(
            registry("category.a", AttributeRole.VARIANT_DEFINING), [observation]
        )
    )
    other_category = build_variant_signature_view(
        AttributeSet.from_observations(
            registry("category.b", AttributeRole.DESCRIPTIVE), [observation]
        )
    )

    assert descriptive != variant
    assert descriptive != other_category
    assert descriptive.descriptive[0].key == key
    assert variant.variant_defining[0].key == key


def test_building_a_view_does_not_mutate_the_attribute_set():
    attributes = make_set(evidence(text_value(BRAND, "Samsung")))
    entries_before = attributes.entries
    resolution_before = attributes.require(BRAND)

    build_variant_signature_view(attributes)

    assert attributes.entries == entries_before
    assert attributes.require(BRAND) == resolution_before


# --- View invariants ------------------------------------------------------


def test_view_rejects_role_mismatch():
    item = VariantAttribute(
        key=BRAND,
        role=AttributeRole.DESCRIPTIVE,
        resolution=None,
    )

    with pytest.raises(ValueError, match="role"):
        VariantSignatureView(
            category="test",
            identity=(item,),
            variant_defining=(),
            descriptive=(),
        )


def test_view_rejects_duplicate_keys_across_groups():
    identity = VariantAttribute(
        key=BRAND,
        role=AttributeRole.IDENTITY,
        resolution=None,
    )
    variant = VariantAttribute(
        key=BRAND,
        role=AttributeRole.VARIANT_DEFINING,
        resolution=None,
    )

    with pytest.raises(ValueError, match="duplicate"):
        VariantSignatureView(
            category="test",
            identity=(identity,),
            variant_defining=(variant,),
            descriptive=(),
        )


def test_view_requires_a_category():
    with pytest.raises(ValueError, match="category"):
        VariantSignatureView(
            category="  ",
            identity=(),
            variant_defining=(),
            descriptive=(),
        )
