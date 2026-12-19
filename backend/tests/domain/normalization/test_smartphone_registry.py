from decimal import Decimal

from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeMeasure,
    AttributeUnit,
    AttributeValue,
    CategoricalValue,
    DisplayResolution,
    OperatingSystem,
    Version,
)
from app.domain.normalization.attributes import (
    AttributeRole,
    AttributeValueKind,
    validate_attribute,
)
from app.domain.normalization.smartphone import (
    COLOR_VOCABULARY,
    DISPLAY_TECHNOLOGY_VOCABULARY,
    SIM_TYPE_VOCABULARY,
    SMARTPHONE_REGISTRY,
    WIFI_GENERATION_VOCABULARY,
)
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit

EXPECTED_KEYS = {
    "brand",
    "model",
    "model_number",
    "ram",
    "storage",
    "expandable_storage",
    "screen_size",
    "resolution",
    "refresh_rate",
    "display_technology",
    "processor",
    "gpu",
    "color",
    "height",
    "width",
    "thickness",
    "weight",
    "has_5g",
    "nfc",
    "wifi",
    "bluetooth",
    "sim_configuration",
    "operating_system",
}


def definition(key: str):
    return SMARTPHONE_REGISTRY.require(AttributeKey(key))


def validate(key: str, *scalars, **kwargs):
    return validate_attribute(
        AttributeValue(AttributeKey(key), scalars, **kwargs),
        definition(key),
    )


def test_registry_covers_the_initial_smartphone_attributes():
    assert SMARTPHONE_REGISTRY.category == "electronics.smartphone"
    assert {definition.key.value for definition in SMARTPHONE_REGISTRY.definitions} == (
        EXPECTED_KEYS
    )


def test_roles_are_assigned_per_attribute():
    assert definition("brand").role is AttributeRole.IDENTITY
    assert definition("model").role is AttributeRole.IDENTITY
    assert definition("model_number").role is AttributeRole.IDENTITY

    for key in ("ram", "storage", "color", "sim_configuration"):
        assert definition(key).role is AttributeRole.VARIANT_DEFINING

    for key in ("screen_size", "processor", "weight", "nfc"):
        assert definition(key).role is AttributeRole.DESCRIPTIVE


def test_only_identity_minimum_is_required_for_completeness():
    required = {
        definition.key.value
        for definition in SMARTPHONE_REGISTRY.definitions
        if definition.required_for_completeness
    }

    assert required == {"brand", "model"}


def test_memory_storage_and_dimensions_use_canonical_units():
    for key in ("ram", "storage"):
        assert definition(key).canonical_unit is Unit.GB

    assert definition("screen_size").canonical_unit is Unit.MM
    assert definition("height").canonical_unit is Unit.MM
    assert definition("weight").canonical_unit is AttributeUnit.G
    assert definition("refresh_rate").canonical_unit is AttributeUnit.HZ


def test_multi_valued_attributes_are_declared():
    assert definition("wifi").allows_multiple_values is True
    assert definition("sim_configuration").allows_multiple_values is True
    assert definition("storage").allows_multiple_values is False


def test_vocabularies_are_explicit_about_being_open_or_closed():
    assert COLOR_VOCABULARY.is_open is True
    assert DISPLAY_TECHNOLOGY_VOCABULARY.is_open is True
    assert SIM_TYPE_VOCABULARY.is_open is False
    assert WIFI_GENERATION_VOCABULARY.is_open is False


def test_storage_values_validate_in_data_units_only():
    assert validate("storage", Quantity(Decimal(256), Unit.GB)).is_valid
    assert validate("storage", Quantity(Decimal(256), Unit.GiB)).is_valid
    assert validate("storage", Quantity(Decimal(1), Unit.TB)).is_valid

    wrong_dimension = validate("storage", Quantity(Decimal(1), Unit.MM))
    assert wrong_dimension.reason == "unit_not_allowed:mm"


def test_physical_measurements_must_be_positive():
    for key in ("ram", "storage", "screen_size", "height", "weight"):
        assert validate(key, _positive_sample(key)).is_valid
        assert validate(key, _zero_sample(key)).is_valid is False


def _positive_sample(key: str):
    if key == "weight":
        return AttributeMeasure(Decimal("0.2"), AttributeUnit.KG)
    if key == "screen_size":
        return Quantity(Decimal("6.7"), Unit.INCH)
    if key in {"ram", "storage"}:
        return Quantity(Decimal(8), Unit.GB)
    return Quantity(Decimal(150), Unit.MM)


def _zero_sample(key: str):
    if key == "weight":
        return AttributeMeasure(Decimal(0), AttributeUnit.G)
    if key == "screen_size":
        return Quantity(Decimal(0), Unit.INCH)
    if key in {"ram", "storage"}:
        return Quantity(Decimal(0), Unit.GB)
    return Quantity(Decimal(0), Unit.MM)


def test_screen_size_rejects_data_units():
    result = validate("screen_size", Quantity(Decimal(1), Unit.GB))

    assert result.reason == "unit_not_allowed:GB"


def test_structured_values_validate_against_their_types():
    assert validate(
        "resolution", DisplayResolution.from_axes(1080, 2400, "1080 x 2400")
    ).is_valid
    assert validate("bluetooth", Version(5, 3)).is_valid
    assert validate(
        "operating_system", OperatingSystem("android", Version(15))
    ).is_valid

    assert validate("bluetooth", NormalizedText("5.3")).is_valid is False
    assert validate("resolution", Version(5)).is_valid is False


def test_categorical_vocabularies_are_enforced():
    assert validate(
        "wifi",
        CategoricalValue("wifi_generation", "wifi_6"),
        CategoricalValue("wifi_generation", "wifi_6e"),
    ).is_valid

    unknown_term = validate("wifi", CategoricalValue("wifi_generation", "wifi_99"))
    assert unknown_term.reason == "vocabulary_term:wifi_99"

    wrong_name = validate("wifi", CategoricalValue("color", "wifi_6"))
    assert wrong_name.reason == "vocabulary_name:color"


def test_open_vocabularies_accept_new_terms_without_inventing_mappings():
    result = validate("color", CategoricalValue("color", "midnight_black"))

    assert result.is_valid is True


def test_cardinality_is_enforced_on_the_registry():
    two_values = validate(
        "storage",
        Quantity(Decimal(256), Unit.GB),
        Quantity(Decimal(512), Unit.GB),
    )

    assert two_values.reason.startswith("cardinality")


def test_boolean_and_text_attributes():
    assert validate("nfc", True).is_valid
    assert validate("has_5g", False).is_valid
    assert validate("nfc", NormalizedText("yes")).is_valid is False
    assert validate("processor", NormalizedText("Snapdragon 8 Elite")).is_valid
    assert validate("model_number", NormalizedText("SM-S938B")).is_valid


def test_model_number_is_text_not_a_second_identifier_field():
    assert definition("model_number").allowed_scalar_types == (NormalizedText,)
    assert definition("model_number").kind is AttributeValueKind.TEXT


def test_processor_and_gpu_have_no_premature_structured_parser():
    assert definition("processor").allowed_scalar_types == (NormalizedText,)
    assert definition("gpu").allowed_scalar_types == (NormalizedText,)
