from decimal import Decimal

import pytest

from app.domain.matching.family_key import (
    FamilyKey,
    FamilyKeyRelation,
    build_family_key,
    compare_family_keys,
    same_resolved_components,
)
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
from app.domain.normalization.identifiers import Gtin
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit
from app.domain.normalization.values import (
    Evidence,
    SourceKind,
    SourceRef,
    ValueState,
)

BRAND = AttributeKey("brand")
MODEL = AttributeKey("model")
MODEL_NUMBER = AttributeKey("model_number")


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


def make_set(registry: AttributeRegistry, *observations) -> AttributeSet:
    return AttributeSet.from_observations(registry, observations)


def key_of(registry: AttributeRegistry, *observations) -> FamilyKey:
    return build_family_key(make_set(registry, *observations))


def text_definition(
    key: str,
    role: AttributeRole = AttributeRole.IDENTITY,
    **kwargs,
) -> AttributeDefinition:
    return AttributeDefinition(
        key=AttributeKey(key),
        kind=AttributeValueKind.TEXT,
        role=role,
        allowed_scalar_types=(NormalizedText,),
        **kwargs,
    )


def registry(category: str, *definitions) -> AttributeRegistry:
    return AttributeRegistry(category, definitions)


# --- Construction ---------------------------------------------------------


def test_complete_smartphone_family_key():
    key = key_of(
        SMARTPHONE_REGISTRY,
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(MODEL, "Galaxy S25 Ultra")),
        evidence(text_value(MODEL_NUMBER, "SM-S938B")),
    )

    assert key.category == "electronics.smartphone"
    assert key.is_complete is True
    assert key.unresolved == ()
    components = dict(key.components)
    assert components["brand"] == ("text:samsung",)
    assert components["model"] == ("text:galaxy s 25 ultra",)


def test_missing_identity_attribute_is_unresolved():
    key = key_of(
        SMARTPHONE_REGISTRY,
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(MODEL, "Galaxy S25")),
    )

    assert "model_number" in key.unresolved
    assert key.is_complete is False


def test_conflicting_identity_attribute_is_unresolved_not_arbitrary():
    key = key_of(
        SMARTPHONE_REGISTRY,
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(BRAND, "Apple")),
        evidence(text_value(MODEL, "Galaxy S25")),
        evidence(text_value(MODEL_NUMBER, "SM-S938B")),
    )

    assert "brand" in key.unresolved
    assert "brand" not in dict(key.components)
    assert key.is_complete is False


def test_unknown_identity_attribute_is_unresolved():
    from app.domain.normalization.attribute_values import InvalidAttributeValue

    key = key_of(
        SMARTPHONE_REGISTRY,
        evidence(
            InvalidAttributeValue(BRAND, "??", "unknown_brand"),
            ValueState.UNKNOWN,
        ),
        evidence(text_value(MODEL, "Galaxy S25")),
        evidence(text_value(MODEL_NUMBER, "SM-S938B")),
    )

    assert "brand" in key.unresolved


def test_identifier_like_identity_attribute_is_excluded():
    custom = registry(
        "electronics.smartphone",
        AttributeDefinition(
            key=AttributeKey("gtin"),
            kind=AttributeValueKind.IDENTIFIER,
            role=AttributeRole.IDENTITY,
            allowed_scalar_types=(Gtin,),
        ),
    )
    key = key_of(
        custom,
        evidence(AttributeValue(AttributeKey("gtin"), (Gtin.parse("4006381333931"),))),
    )

    assert key.components == ()
    assert key.unresolved == ("gtin",)
    assert key.is_complete is False


def test_measurement_component_converts_to_canonical_unit():
    custom = registry(
        "test.category",
        AttributeDefinition(
            key=AttributeKey("capacity"),
            kind=AttributeValueKind.MEASUREMENT,
            role=AttributeRole.IDENTITY,
            allowed_scalar_types=(Quantity,),
            allowed_units=(Unit.GB, Unit.GiB),
            canonical_unit=Unit.GB,
        ),
    )
    key = key_of(
        custom,
        evidence(
            AttributeValue(AttributeKey("capacity"), (Quantity(Decimal(1), Unit.GiB),))
        ),
    )

    assert dict(key.components)["capacity"] == ("quantity:GB:1.073741824",)


def test_categorical_component_uses_vocabulary_and_canonical_term():
    custom = registry(
        "test.category",
        AttributeDefinition(
            key=AttributeKey("color"),
            kind=AttributeValueKind.CATEGORICAL,
            role=AttributeRole.IDENTITY,
            allowed_scalar_types=(CategoricalValue,),
            vocabulary=Vocabulary("color", is_open=True),
        ),
    )
    key = key_of(
        custom,
        evidence(
            AttributeValue(AttributeKey("color"), (CategoricalValue("color", "black"),))
        ),
    )

    assert dict(key.components)["color"] == ("categorical:color:black",)


def test_family_key_invariants():
    with pytest.raises(ValueError, match="category"):
        FamilyKey("other", (), SMARTPHONE_REGISTRY)

    with pytest.raises(ValueError, match="duplicate"):
        FamilyKey(
            "electronics.smartphone",
            (("brand", ("text:samsung",)), ("brand", ("text:apple",))),
            SMARTPHONE_REGISTRY,
        )

    with pytest.raises(ValueError, match="no tokens"):
        FamilyKey(
            "electronics.smartphone",
            (("brand", ()),),
            SMARTPHONE_REGISTRY,
        )

    with pytest.raises(ValueError, match="both"):
        FamilyKey(
            "electronics.smartphone",
            (("brand", ("text:samsung",)),),
            SMARTPHONE_REGISTRY,
            unresolved=("brand",),
        )


# --- Comparison -----------------------------------------------------------


def test_identical_keys():
    left = key_of(
        SMARTPHONE_REGISTRY,
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(MODEL, "S25")),
        evidence(text_value(MODEL_NUMBER, "SM-S938B")),
    )
    right = key_of(
        SMARTPHONE_REGISTRY,
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(MODEL, "S25")),
        evidence(text_value(MODEL_NUMBER, "SM-S938B")),
    )

    comparison = compare_family_keys(left, right)

    assert comparison.relation is FamilyKeyRelation.IDENTICAL
    assert same_resolved_components(left, right)


def test_supporting_when_one_key_is_incomplete():
    left = key_of(
        SMARTPHONE_REGISTRY,
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(MODEL, "S25")),
        evidence(text_value(MODEL_NUMBER, "SM-S938B")),
    )
    right = key_of(
        SMARTPHONE_REGISTRY,
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(MODEL, "S25")),
    )

    comparison = compare_family_keys(left, right)

    assert comparison.relation is FamilyKeyRelation.SUPPORTING
    assert same_resolved_components(left, right)


def test_supporting_with_an_extra_identity_key():
    left_registry = registry("test.category", text_definition("brand"))
    right_registry = registry(
        "test.category",
        text_definition("brand"),
        text_definition("region"),
    )

    left = key_of(left_registry, evidence(text_value(BRAND, "Samsung")))
    right = key_of(
        right_registry,
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(AttributeKey("region"), "EU")),
    )

    comparison = compare_family_keys(left, right)

    assert comparison.relation is FamilyKeyRelation.SUPPORTING
    assert comparison.right_only_keys == ("region",)


def test_incomparable_when_shared_key_has_different_definitions():
    left_registry = registry("test.category", text_definition("brand"))
    right_registry = registry(
        "test.category",
        AttributeDefinition(
            key=BRAND,
            kind=AttributeValueKind.CATEGORICAL,
            role=AttributeRole.IDENTITY,
            allowed_scalar_types=(CategoricalValue,),
            vocabulary=Vocabulary("brand", is_open=True),
        ),
    )

    left = key_of(left_registry, evidence(text_value(BRAND, "Samsung")))
    right = key_of(
        right_registry,
        evidence(AttributeValue(BRAND, (CategoricalValue("brand", "samsung"),))),
    )

    comparison = compare_family_keys(left, right)

    assert comparison.relation is FamilyKeyRelation.INCOMPARABLE
    assert comparison.incomparable_keys == ("brand",)
    assert same_resolved_components(left, right) is False


def test_contradictory_when_shared_component_values_differ():
    left = key_of(SMARTPHONE_REGISTRY, evidence(text_value(BRAND, "Samsung")))
    right = key_of(SMARTPHONE_REGISTRY, evidence(text_value(BRAND, "Apple")))

    comparison = compare_family_keys(left, right)

    assert comparison.relation is FamilyKeyRelation.CONTRADICTORY
    assert same_resolved_components(left, right) is False


def test_no_shared_components():
    left = key_of(
        registry("test.category", text_definition("brand")),
        evidence(text_value(BRAND, "Samsung")),
    )
    right = key_of(
        registry("test.category", text_definition("maker")),
        evidence(text_value(AttributeKey("maker"), "Samsung")),
    )

    assert (
        compare_family_keys(left, right).relation
        is FamilyKeyRelation.NO_SHARED_COMPONENTS
    )


def test_different_categories_cannot_be_compared():
    left = key_of(SMARTPHONE_REGISTRY, evidence(text_value(BRAND, "Samsung")))
    right = key_of(
        registry("apparel.clothing", text_definition("brand")),
        evidence(text_value(BRAND, "Samsung")),
    )

    with pytest.raises(ValueError, match="different categories"):
        compare_family_keys(left, right)


def test_registry_participates_in_family_key_equality():
    left_registry = registry(
        "test.category",
        text_definition("brand"),
        text_definition("processor", role=AttributeRole.DESCRIPTIVE, max_values=1),
    )
    right_registry = registry(
        "test.category",
        text_definition("brand"),
        text_definition("processor", role=AttributeRole.DESCRIPTIVE, max_values=2),
    )

    left = key_of(left_registry, evidence(text_value(BRAND, "Samsung")))
    right = key_of(right_registry, evidence(text_value(BRAND, "Samsung")))

    assert left.components == right.components
    assert left.unresolved == right.unresolved
    assert left != right
