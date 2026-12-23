"""Initial smartphone attribute registry.

This is category data, not generic logic. The generic engine lives in
``attributes.py`` and knows nothing about phones.

Controlled vocabularies are intentionally conservative. ``sim_type`` and
``wifi_generation`` have a small reviewed term set; ``color`` and
``display_technology`` are declared **open** because a universal vocabulary
would be arbitrary without real catalogue data. Open vocabularies still record
their name and canonical token, so they can be tightened later without changing
the value type.
"""

from __future__ import annotations

from decimal import Decimal

from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeMeasure,
    AttributeUnit,
    CategoricalValue,
    DisplayResolution,
    OperatingSystem,
    Version,
)
from app.domain.normalization.attributes import (
    AttributeDefinition,
    AttributeRegistry,
    AttributeRole,
    AttributeValueKind,
    Vocabulary,
)
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit

__all__ = [
    "COLOR_VOCABULARY",
    "DISPLAY_TECHNOLOGY_VOCABULARY",
    "SIM_TYPE_VOCABULARY",
    "SMARTPHONE_REGISTRY",
    "WIFI_GENERATION_VOCABULARY",
]

_DATA_UNITS = (
    Unit.B,
    Unit.KB,
    Unit.MB,
    Unit.GB,
    Unit.TB,
    Unit.KiB,
    Unit.MiB,
    Unit.GiB,
    Unit.TiB,
)
_LENGTH_UNITS = (Unit.MM, Unit.CM, Unit.M, Unit.INCH)
_FREQUENCY_UNITS = (
    AttributeUnit.HZ,
    AttributeUnit.KHZ,
    AttributeUnit.MHZ,
    AttributeUnit.GHZ,
)
_MASS_UNITS = (AttributeUnit.G, AttributeUnit.KG)


# Physical attributes cannot be zero or negative. Bounds are in canonical units.
def _positive() -> dict[str, object]:
    return {"numeric_minimum": Decimal(0), "minimum_inclusive": False}


SIM_TYPE_VOCABULARY = Vocabulary(
    "sim_type",
    terms=("esim", "micro_sim", "mini_sim", "nano_sim"),
)
WIFI_GENERATION_VOCABULARY = Vocabulary(
    "wifi_generation",
    terms=("wifi_4", "wifi_5", "wifi_6", "wifi_6e", "wifi_7"),
)
COLOR_VOCABULARY = Vocabulary("color", is_open=True)
DISPLAY_TECHNOLOGY_VOCABULARY = Vocabulary("display_technology", is_open=True)


def _definition(
    key: str,
    kind: AttributeValueKind,
    role: AttributeRole,
    scalar_types: tuple[type, ...],
    **kwargs,
) -> AttributeDefinition:
    return AttributeDefinition(
        key=AttributeKey(key),
        kind=kind,
        role=role,
        allowed_scalar_types=scalar_types,
        **kwargs,
    )


SMARTPHONE_REGISTRY = AttributeRegistry(
    category="electronics.smartphone",
    definitions=(
        # Identity and classification
        _definition(
            "brand",
            AttributeValueKind.TEXT,
            AttributeRole.IDENTITY,
            (NormalizedText,),
            required_for_completeness=True,
        ),
        _definition(
            "model",
            AttributeValueKind.TEXT,
            AttributeRole.IDENTITY,
            (NormalizedText,),
            required_for_completeness=True,
        ),
        _definition(
            "model_number",
            AttributeValueKind.TEXT,
            AttributeRole.IDENTITY,
            (NormalizedText,),
        ),
        # Memory and storage
        _definition(
            "ram",
            AttributeValueKind.MEASUREMENT,
            AttributeRole.VARIANT_DEFINING,
            (Quantity,),
            allowed_units=_DATA_UNITS,
            canonical_unit=Unit.GB,
            **_positive(),
        ),
        _definition(
            "storage",
            AttributeValueKind.MEASUREMENT,
            AttributeRole.VARIANT_DEFINING,
            (Quantity,),
            allowed_units=_DATA_UNITS,
            canonical_unit=Unit.GB,
            **_positive(),
        ),
        _definition(
            "expandable_storage",
            AttributeValueKind.BOOLEAN,
            AttributeRole.DESCRIPTIVE,
            (bool,),
        ),
        # Display
        _definition(
            "screen_size",
            AttributeValueKind.MEASUREMENT,
            AttributeRole.DESCRIPTIVE,
            (Quantity,),
            allowed_units=_LENGTH_UNITS,
            canonical_unit=Unit.MM,
            **_positive(),
        ),
        _definition(
            "resolution",
            AttributeValueKind.STRUCTURED,
            AttributeRole.DESCRIPTIVE,
            (DisplayResolution,),
        ),
        _definition(
            "refresh_rate",
            AttributeValueKind.MEASUREMENT,
            AttributeRole.DESCRIPTIVE,
            (AttributeMeasure,),
            allowed_units=_FREQUENCY_UNITS,
            canonical_unit=AttributeUnit.HZ,
            **_positive(),
        ),
        _definition(
            "display_technology",
            AttributeValueKind.CATEGORICAL,
            AttributeRole.DESCRIPTIVE,
            (CategoricalValue,),
            vocabulary=DISPLAY_TECHNOLOGY_VOCABULARY,
        ),
        # Hardware
        _definition(
            "processor",
            AttributeValueKind.TEXT,
            AttributeRole.DESCRIPTIVE,
            (NormalizedText,),
        ),
        _definition(
            "gpu",
            AttributeValueKind.TEXT,
            AttributeRole.DESCRIPTIVE,
            (NormalizedText,),
        ),
        # Physical characteristics
        _definition(
            "color",
            AttributeValueKind.CATEGORICAL,
            AttributeRole.VARIANT_DEFINING,
            (CategoricalValue,),
            vocabulary=COLOR_VOCABULARY,
        ),
        _definition(
            "height",
            AttributeValueKind.MEASUREMENT,
            AttributeRole.DESCRIPTIVE,
            (Quantity,),
            allowed_units=_LENGTH_UNITS,
            canonical_unit=Unit.MM,
            **_positive(),
        ),
        _definition(
            "width",
            AttributeValueKind.MEASUREMENT,
            AttributeRole.DESCRIPTIVE,
            (Quantity,),
            allowed_units=_LENGTH_UNITS,
            canonical_unit=Unit.MM,
            **_positive(),
        ),
        _definition(
            "thickness",
            AttributeValueKind.MEASUREMENT,
            AttributeRole.DESCRIPTIVE,
            (Quantity,),
            allowed_units=_LENGTH_UNITS,
            canonical_unit=Unit.MM,
            **_positive(),
        ),
        _definition(
            "weight",
            AttributeValueKind.MEASUREMENT,
            AttributeRole.DESCRIPTIVE,
            (AttributeMeasure,),
            allowed_units=_MASS_UNITS,
            canonical_unit=AttributeUnit.G,
            **_positive(),
        ),
        # Connectivity and features
        _definition(
            "has_5g",
            AttributeValueKind.BOOLEAN,
            AttributeRole.DESCRIPTIVE,
            (bool,),
        ),
        _definition(
            "nfc",
            AttributeValueKind.BOOLEAN,
            AttributeRole.DESCRIPTIVE,
            (bool,),
        ),
        _definition(
            "wifi",
            AttributeValueKind.CATEGORICAL,
            AttributeRole.DESCRIPTIVE,
            (CategoricalValue,),
            vocabulary=WIFI_GENERATION_VOCABULARY,
            max_values=8,
        ),
        _definition(
            "bluetooth",
            AttributeValueKind.STRUCTURED,
            AttributeRole.DESCRIPTIVE,
            (Version,),
        ),
        _definition(
            "sim_configuration",
            AttributeValueKind.CATEGORICAL,
            AttributeRole.VARIANT_DEFINING,
            (CategoricalValue,),
            vocabulary=SIM_TYPE_VOCABULARY,
            max_values=4,
        ),
        _definition(
            "operating_system",
            AttributeValueKind.STRUCTURED,
            AttributeRole.DESCRIPTIVE,
            (OperatingSystem,),
        ),
    ),
)
