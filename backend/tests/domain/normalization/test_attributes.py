from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeUnit,
    AttributeValue,
    CategoricalValue,
    InvalidAttributeValue,
    Version,
)
from app.domain.normalization.attributes import (
    AttributeDefinition,
    AttributeRegistry,
    AttributeRole,
    AttributeValidation,
    AttributeValueKind,
    Vocabulary,
    validate_attribute,
)
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit
from app.domain.normalization.values import (
    Evidence,
    Provenanced,
    SourceKind,
    SourceRef,
    ValueState,
)

KEY = AttributeKey("test.value")
SIZE_KEY = AttributeKey("test.size")
VOCABULARY = Vocabulary("test_vocab", terms=("alpha", "beta"))
OPEN_VOCABULARY = Vocabulary("open_vocab", is_open=True)


def make_source(field: str = "title") -> SourceRef:
    return SourceRef(kind=SourceKind.LISTING_TITLE, field=field)


def text_definition(**overrides) -> AttributeDefinition:
    data = {
        "key": KEY,
        "kind": AttributeValueKind.TEXT,
        "role": AttributeRole.DESCRIPTIVE,
        "allowed_scalar_types": (NormalizedText,),
    }
    data.update(overrides)
    return AttributeDefinition(**data)


def measurement_definition(**overrides) -> AttributeDefinition:
    data = {
        "key": SIZE_KEY,
        "kind": AttributeValueKind.MEASUREMENT,
        "role": AttributeRole.DESCRIPTIVE,
        "allowed_scalar_types": (Quantity,),
        "allowed_units": (Unit.GB, Unit.GiB),
        "canonical_unit": Unit.GB,
    }
    data.update(overrides)
    return AttributeDefinition(**data)


def text_value(text: str = "value", **kwargs) -> AttributeValue:
    return AttributeValue(KEY, (NormalizedText(text),), **kwargs)


# --- Vocabulary -----------------------------------------------------------


def test_vocabulary_stores_terms_and_aliases_deterministically():
    vocabulary = Vocabulary(
        "v",
        terms=("beta", "alpha"),
        aliases=(("b", "beta"), ("a", "alpha")),
    )

    assert vocabulary.terms == ("alpha", "beta")
    assert vocabulary.aliases == (("a", "alpha"), ("b", "beta"))


def test_vocabulary_resolves_terms_aliases_and_open_tokens():
    closed = Vocabulary("v", terms=("alpha",), aliases=(("a", "alpha"),))
    assert closed.resolve("ALPHA") == "alpha"
    assert closed.resolve(" a ") == "alpha"
    assert closed.resolve("gamma") is None

    assert OPEN_VOCABULARY.resolve("Gamma") == "gamma"


@pytest.mark.parametrize(
    ("terms", "aliases", "is_open"),
    [
        ((), (), False),
        (("Alpha",), (), False),
        (("alpha", "alpha"), (), False),
        (("alpha",), (("a", "beta"),), False),
        (("alpha",), (("a", "alpha"), ("a", "alpha")), False),
    ],
)
def test_vocabulary_rejects_inconsistent_configuration(terms, aliases, is_open):
    with pytest.raises(ValueError):
        Vocabulary("v", terms=terms, aliases=aliases, is_open=is_open)


def test_open_vocabulary_may_have_no_terms():
    assert OPEN_VOCABULARY.terms == ()
    assert OPEN_VOCABULARY.is_open is True


# --- Definitions ----------------------------------------------------------


def test_definition_accepts_a_valid_text_attribute():
    definition = text_definition(max_values=3)

    assert definition.kind is AttributeValueKind.TEXT
    assert definition.role is AttributeRole.DESCRIPTIVE
    assert definition.allows_multiple_values is True


def test_definition_coerces_enums():
    definition = text_definition(kind="text", role="descriptive")

    assert definition.kind is AttributeValueKind.TEXT
    assert definition.role is AttributeRole.DESCRIPTIVE


def test_definition_rejects_invalid_key():
    with pytest.raises(TypeError, match="AttributeKey"):
        text_definition(key="test.value")


@pytest.mark.parametrize("scalar_types", [(), (str,), (NormalizedText, NormalizedText)])
def test_definition_rejects_invalid_scalar_types(scalar_types):
    with pytest.raises((TypeError, ValueError)):
        text_definition(allowed_scalar_types=scalar_types)


def test_definition_rejects_scalar_type_from_another_kind():
    with pytest.raises(ValueError, match="not valid for kind"):
        text_definition(allowed_scalar_types=(Version,))


@pytest.mark.parametrize(("minimum", "maximum"), [(0, 1), (1, 0), (True, 1)])
def test_definition_rejects_invalid_cardinality(minimum, maximum):
    with pytest.raises((TypeError, ValueError)):
        text_definition(min_values=minimum, max_values=maximum)


def test_definition_rejects_units_outside_measurements():
    with pytest.raises(ValueError, match="allowed_units"):
        text_definition(allowed_units=(Unit.GB,))

    with pytest.raises(ValueError, match="canonical_unit"):
        text_definition(canonical_unit=Unit.GB)


def test_measurement_definition_requires_units_and_canonical_unit():
    with pytest.raises(ValueError, match="allowed_units"):
        measurement_definition(allowed_units=())

    with pytest.raises(ValueError, match="canonical_unit"):
        measurement_definition(canonical_unit=None)


def test_definition_rejects_canonical_unit_not_allowed():
    with pytest.raises(ValueError, match="one of allowed_units"):
        measurement_definition(canonical_unit=Unit.MB)


def test_definition_rejects_mixed_unit_families():
    with pytest.raises(ValueError, match="mix"):
        measurement_definition(
            allowed_units=(Unit.GB, AttributeUnit.G),
            canonical_unit=Unit.GB,
        )


def test_definition_rejects_invalid_unit_types():
    with pytest.raises(TypeError, match="Unit"):
        measurement_definition(allowed_units=("GB",), canonical_unit=Unit.GB)


def test_categorical_definition_requires_a_vocabulary():
    with pytest.raises(ValueError, match="Vocabulary"):
        AttributeDefinition(
            key=KEY,
            kind=AttributeValueKind.CATEGORICAL,
            role=AttributeRole.DESCRIPTIVE,
            allowed_scalar_types=(CategoricalValue,),
        )


def test_non_categorical_definition_rejects_a_vocabulary():
    with pytest.raises(ValueError, match="vocabulary"):
        text_definition(vocabulary=VOCABULARY)


def test_definition_rejects_numeric_bounds_outside_measurements():
    with pytest.raises(ValueError, match="numeric bounds"):
        text_definition(numeric_minimum=Decimal(0))


def test_definition_rejects_inconsistent_numeric_bounds():
    with pytest.raises(ValueError, match="<="):
        measurement_definition(
            numeric_minimum=Decimal(10),
            numeric_maximum=Decimal(5),
        )

    with pytest.raises(ValueError, match="empty"):
        measurement_definition(
            numeric_minimum=Decimal(5),
            numeric_maximum=Decimal(5),
            minimum_inclusive=False,
        )


@pytest.mark.parametrize("bound", [1.5, "1", True])
def test_definition_rejects_non_decimal_bounds(bound):
    with pytest.raises(TypeError):
        measurement_definition(numeric_minimum=bound)


def test_definition_rejects_non_finite_bounds():
    with pytest.raises(ValueError, match="finite"):
        measurement_definition(numeric_minimum=Decimal("NaN"))


def test_definition_rejects_non_boolean_flags():
    with pytest.raises(TypeError, match="required_for_completeness"):
        text_definition(required_for_completeness=1)

    with pytest.raises(TypeError, match="minimum_inclusive"):
        measurement_definition(minimum_inclusive=1)


# --- Registry -------------------------------------------------------------


def test_registry_sorts_and_looks_up_definitions():
    first = text_definition(key=AttributeKey("b"))
    second = text_definition(key=AttributeKey("a"))
    registry = AttributeRegistry("test.category", (first, second))

    assert registry.category == "test.category"
    assert registry.keys() == (AttributeKey("a"), AttributeKey("b"))
    assert registry.get(AttributeKey("a")) == second
    assert registry.require(AttributeKey("b")) == first
    assert registry.get(AttributeKey("missing")) is None


def test_registry_rejects_duplicate_keys():
    definition = text_definition()

    with pytest.raises(ValueError, match="duplicate"):
        AttributeRegistry("test.category", (definition, definition))


def test_registry_rejects_non_definitions():
    with pytest.raises(TypeError, match="AttributeDefinition"):
        AttributeRegistry("test.category", ("storage",))


def test_registry_requires_a_category():
    with pytest.raises(ValueError, match="category"):
        AttributeRegistry("  ", ())


def test_registry_is_immutable():
    registry = AttributeRegistry("test.category", (text_definition(),))

    with pytest.raises(FrozenInstanceError):
        registry.category = "other"

    assert isinstance(registry.definitions, tuple)


def test_registry_require_raises_for_unknown_key():
    registry = AttributeRegistry("test.category", ())

    with pytest.raises(LookupError, match="not registered"):
        registry.require(KEY)


def test_registry_get_requires_an_attribute_key():
    registry = AttributeRegistry("test.category", ())

    with pytest.raises(TypeError, match="AttributeKey"):
        registry.get("storage")


# --- Validation -----------------------------------------------------------


def test_valid_text_attribute():
    result = validate_attribute(text_value(), text_definition())

    assert result.is_valid is True
    assert result.reason is None


def test_key_mismatch_is_invalid():
    definition = text_definition(key=AttributeKey("other"))

    result = validate_attribute(text_value(), definition)

    assert result.is_valid is False
    assert result.reason == "key_mismatch"


def test_cardinality_is_enforced():
    definition = text_definition(min_values=2, max_values=2)
    single = text_value()

    assert validate_attribute(single, definition).reason.startswith("cardinality")

    multi = AttributeValue(
        KEY,
        (NormalizedText("one"), NormalizedText("two")),
    )
    assert validate_attribute(multi, definition).is_valid


def test_scalar_type_is_enforced():
    definition = text_definition()
    wrong = AttributeValue(KEY, (Version(5),))

    result = validate_attribute(wrong, definition)

    assert result.is_valid is False
    assert result.reason == "scalar_type:Version"


def test_measurement_unit_must_be_allowed():
    definition = measurement_definition()
    value = AttributeValue(
        SIZE_KEY,
        (Quantity(Decimal(1), Unit.MB),),
    )

    result = validate_attribute(value, definition)

    assert result.reason == "unit_not_allowed:MB"


def test_measurement_must_convert_to_the_canonical_unit():
    definition = measurement_definition(
        allowed_units=(Unit.GB, Unit.MM),
        canonical_unit=Unit.GB,
    )
    value = AttributeValue(SIZE_KEY, (Quantity(Decimal(1), Unit.MM),))

    result = validate_attribute(value, definition)

    assert result.reason == "unit:not convertible to canonical"


def test_numeric_bounds_are_checked_in_the_canonical_unit():
    definition = measurement_definition(
        numeric_minimum=Decimal(1),
        numeric_maximum=Decimal(2),
    )

    assert validate_attribute(
        AttributeValue(SIZE_KEY, (Quantity(Decimal(1), Unit.GB),)),
        definition,
    ).is_valid

    # 1 GiB = 1.073... GB, inside the range; 3 GiB is not.
    assert validate_attribute(
        AttributeValue(SIZE_KEY, (Quantity(Decimal(1), Unit.GiB),)),
        definition,
    ).is_valid

    too_large = validate_attribute(
        AttributeValue(SIZE_KEY, (Quantity(Decimal(3), Unit.GiB),)),
        definition,
    )
    assert too_large.reason.startswith("numeric_maximum")

    too_small = validate_attribute(
        AttributeValue(SIZE_KEY, (Quantity(Decimal("0.5"), Unit.GB),)),
        definition,
    )
    assert too_small.reason.startswith("numeric_minimum")


def test_exclusive_minimum_is_enforced():
    definition = measurement_definition(
        numeric_minimum=Decimal(10),
        minimum_inclusive=False,
    )

    at_bound = validate_attribute(
        AttributeValue(SIZE_KEY, (Quantity(Decimal(10), Unit.GB),)),
        definition,
    )
    above = validate_attribute(
        AttributeValue(SIZE_KEY, (Quantity(Decimal(11), Unit.GB),)),
        definition,
    )

    assert at_bound.reason.startswith("numeric_minimum_exclusive")
    assert above.is_valid


def test_vocabulary_name_must_match():
    definition = AttributeDefinition(
        key=KEY,
        kind=AttributeValueKind.CATEGORICAL,
        role=AttributeRole.DESCRIPTIVE,
        allowed_scalar_types=(CategoricalValue,),
        vocabulary=VOCABULARY,
    )
    value = AttributeValue(KEY, (CategoricalValue("other_vocab", "alpha"),))

    result = validate_attribute(value, definition)

    assert result.reason == "vocabulary_name:other_vocab"


def test_closed_vocabulary_rejects_unknown_terms():
    definition = AttributeDefinition(
        key=KEY,
        kind=AttributeValueKind.CATEGORICAL,
        role=AttributeRole.DESCRIPTIVE,
        allowed_scalar_types=(CategoricalValue,),
        vocabulary=VOCABULARY,
    )

    valid = AttributeValue(KEY, (CategoricalValue("test_vocab", "alpha"),))
    invalid = AttributeValue(KEY, (CategoricalValue("test_vocab", "gamma"),))

    assert validate_attribute(valid, definition).is_valid
    assert validate_attribute(invalid, definition).reason == "vocabulary_term:gamma"


def test_open_vocabulary_accepts_unknown_terms():
    definition = AttributeDefinition(
        key=KEY,
        kind=AttributeValueKind.CATEGORICAL,
        role=AttributeRole.DESCRIPTIVE,
        allowed_scalar_types=(CategoricalValue,),
        vocabulary=OPEN_VOCABULARY,
    )
    value = AttributeValue(KEY, (CategoricalValue("open_vocab", "gamma"),))

    assert validate_attribute(value, definition).is_valid


def test_multi_valued_attribute_is_validated_as_a_whole():
    definition = AttributeDefinition(
        key=KEY,
        kind=AttributeValueKind.CATEGORICAL,
        role=AttributeRole.DESCRIPTIVE,
        allowed_scalar_types=(CategoricalValue,),
        vocabulary=VOCABULARY,
        max_values=2,
    )
    value = AttributeValue(
        KEY,
        (
            CategoricalValue("test_vocab", "alpha"),
            CategoricalValue("test_vocab", "beta"),
        ),
    )

    assert validate_attribute(value, definition).is_valid


def test_invalid_retailer_data_is_representable_as_an_invalid_observation():
    definition = text_definition()
    bad = AttributeValue(KEY, (Version(5),))
    validation = validate_attribute(bad, definition)
    invalid = InvalidAttributeValue(KEY, "v5", validation.reason)

    resolution = Provenanced(
        evidence=(
            Evidence(
                value=invalid,
                state=ValueState.UNKNOWN,
                source=make_source("title"),
            ),
            Evidence(
                value=text_value(),
                state=ValueState.EXTRACTED,
                source=make_source("description"),
            ),
        )
    )

    assert validation.is_valid is False
    assert resolution.value == text_value()
    assert resolution.evidence[0].value == invalid


def test_validate_attribute_raises_only_for_programmer_errors():
    with pytest.raises(TypeError, match="AttributeValue"):
        validate_attribute("value", text_definition())

    with pytest.raises(TypeError, match="AttributeDefinition"):
        validate_attribute(text_value(), "definition")


def test_attribute_validation_invariants():
    assert AttributeValidation(True).reason is None

    with pytest.raises(ValueError, match="reason"):
        AttributeValidation(True, "why")

    with pytest.raises(ValueError, match="reason"):
        AttributeValidation(False)

    with pytest.raises(TypeError, match="bool"):
        AttributeValidation(1)


def test_attribute_validation_truthiness_follows_is_valid():
    assert bool(AttributeValidation(True)) is True
    assert bool(AttributeValidation(False, "unit_not_allowed:GB")) is False

    # Reason handling is unchanged.
    assert AttributeValidation(False, "why").reason == "why"


# --- Category independence ------------------------------------------------


def test_a_new_category_reuses_the_generic_engine_unchanged():
    size_vocabulary = Vocabulary("size", terms=("l", "m", "s", "xl"))
    clothing = AttributeRegistry(
        "apparel.clothing",
        (
            AttributeDefinition(
                key=AttributeKey("size"),
                kind=AttributeValueKind.CATEGORICAL,
                role=AttributeRole.VARIANT_DEFINING,
                allowed_scalar_types=(CategoricalValue,),
                vocabulary=size_vocabulary,
            ),
            AttributeDefinition(
                key=AttributeKey("material"),
                kind=AttributeValueKind.TEXT,
                role=AttributeRole.DESCRIPTIVE,
                allowed_scalar_types=(NormalizedText,),
            ),
            AttributeDefinition(
                key=AttributeKey("waterproof"),
                kind=AttributeValueKind.BOOLEAN,
                role=AttributeRole.DESCRIPTIVE,
                allowed_scalar_types=(bool,),
            ),
        ),
    )

    size = clothing.require(AttributeKey("size"))
    result = validate_attribute(
        AttributeValue(AttributeKey("size"), (CategoricalValue("size", "m"),)),
        size,
    )

    assert result.is_valid is True
    assert clothing.category == "apparel.clothing"
