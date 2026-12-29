"""Computer hardware attribute registry for normalization and matching.

Covers storage (SSD/HDD), RAM, CPUs, GPUs, motherboards, laptops, desktops,
monitors, networking equipment, and peripherals/accessories using the shared
``AttributeRegistry`` contract.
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
    "COMPUTER_HARDWARE_REGISTRY",
    "HARDWARE_CATEGORIES",
    "INTERFACE_VOCABULARY",
    "FORM_FACTOR_VOCABULARY",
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
_POWER_UNITS = (AttributeUnit.W,)
_MASS_UNITS = (AttributeUnit.G, AttributeUnit.KG)


def _positive() -> dict[str, object]:
    return {"numeric_minimum": Decimal(0), "minimum_inclusive": False}


INTERFACE_VOCABULARY = Vocabulary("interface", is_open=True)
FORM_FACTOR_VOCABULARY = Vocabulary("form_factor", is_open=True)
MEMORY_TYPE_VOCABULARY = Vocabulary("memory_type", is_open=True)
PANEL_TYPE_VOCABULARY = Vocabulary("panel_type", is_open=True)
COLOR_VOCABULARY = Vocabulary("color", is_open=True)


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


COMPUTER_HARDWARE_REGISTRY = AttributeRegistry(
    category="electronics.hardware",
    definitions=(
        _definition(
            "brand",
            AttributeValueKind.TEXT,
            AttributeRole.IDENTITY,
            (NormalizedText,),
        ),
        _definition(
            "model",
            AttributeValueKind.TEXT,
            AttributeRole.IDENTITY,
            (NormalizedText,),
        ),
        _definition(
            "model_number",
            AttributeValueKind.TEXT,
            AttributeRole.IDENTITY,
            (NormalizedText,),
        ),
        _definition(
            "capacity",
            AttributeValueKind.MEASUREMENT,
            AttributeRole.VARIANT_DEFINING,
            (Quantity,),
            allowed_units=_DATA_UNITS,
            canonical_unit=Unit.GB,
            **_positive(),
        ),
        _definition(
            "storage_capacity",
            AttributeValueKind.MEASUREMENT,
            AttributeRole.VARIANT_DEFINING,
            (Quantity,),
            allowed_units=_DATA_UNITS,
            canonical_unit=Unit.GB,
            **_positive(),
        ),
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
            "vram",
            AttributeValueKind.MEASUREMENT,
            AttributeRole.VARIANT_DEFINING,
            (Quantity,),
            allowed_units=_DATA_UNITS,
            canonical_unit=Unit.GB,
            **_positive(),
        ),
        _definition(
            "interface",
            AttributeValueKind.CATEGORICAL,
            AttributeRole.VARIANT_DEFINING,
            (CategoricalValue,),
            vocabulary=INTERFACE_VOCABULARY,
        ),
        _definition(
            "form_factor",
            AttributeValueKind.CATEGORICAL,
            AttributeRole.VARIANT_DEFINING,
            (CategoricalValue,),
            vocabulary=FORM_FACTOR_VOCABULARY,
        ),
        _definition(
            "memory_type",
            AttributeValueKind.CATEGORICAL,
            AttributeRole.VARIANT_DEFINING,
            (CategoricalValue,),
            vocabulary=MEMORY_TYPE_VOCABULARY,
        ),
        _definition(
            "socket",
            AttributeValueKind.TEXT,
            AttributeRole.IDENTITY,
            (NormalizedText,),
        ),
        _definition(
            "chipset",
            AttributeValueKind.TEXT,
            AttributeRole.IDENTITY,
            (NormalizedText,),
        ),
        _definition(
            "cpu_model",
            AttributeValueKind.TEXT,
            AttributeRole.VARIANT_DEFINING,
            (NormalizedText,),
        ),
        _definition(
            "gpu_model",
            AttributeValueKind.TEXT,
            AttributeRole.VARIANT_DEFINING,
            (NormalizedText,),
        ),
        _definition(
            "cores",
            AttributeValueKind.TEXT,
            AttributeRole.DESCRIPTIVE,
            (NormalizedText,),
        ),
        _definition(
            "clock_speed",
            AttributeValueKind.MEASUREMENT,
            AttributeRole.DESCRIPTIVE,
            (AttributeMeasure,),
            allowed_units=_FREQUENCY_UNITS,
            canonical_unit=AttributeUnit.GHZ,
            **_positive(),
        ),
        _definition(
            "read_speed",
            AttributeValueKind.TEXT,
            AttributeRole.DESCRIPTIVE,
            (NormalizedText,),
        ),
        _definition(
            "write_speed",
            AttributeValueKind.TEXT,
            AttributeRole.DESCRIPTIVE,
            (NormalizedText,),
        ),
        _definition(
            "screen_size",
            AttributeValueKind.MEASUREMENT,
            AttributeRole.IDENTITY,
            (Quantity,),
            allowed_units=_LENGTH_UNITS,
            canonical_unit=Unit.INCH,
            **_positive(),
        ),
        _definition(
            "display_resolution",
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
            "panel_type",
            AttributeValueKind.CATEGORICAL,
            AttributeRole.DESCRIPTIVE,
            (CategoricalValue,),
            vocabulary=PANEL_TYPE_VOCABULARY,
        ),
        _definition(
            "wattage",
            AttributeValueKind.MEASUREMENT,
            AttributeRole.VARIANT_DEFINING,
            (AttributeMeasure,),
            allowed_units=_POWER_UNITS,
            canonical_unit=AttributeUnit.W,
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
        _definition(
            "operating_system",
            AttributeValueKind.STRUCTURED,
            AttributeRole.DESCRIPTIVE,
            (OperatingSystem,),
        ),
        _definition(
            "os_version",
            AttributeValueKind.STRUCTURED,
            AttributeRole.DESCRIPTIVE,
            (Version,),
        ),
        _definition(
            "color",
            AttributeValueKind.CATEGORICAL,
            AttributeRole.VARIANT_DEFINING,
            (CategoricalValue,),
            vocabulary=COLOR_VOCABULARY,
        ),
        _definition(
            "wireless",
            AttributeValueKind.BOOLEAN,
            AttributeRole.DESCRIPTIVE,
            (bool,),
        ),
    ),
)

HARDWARE_CATEGORIES: tuple[str, ...] = (
    "electronics.hardware",
    "electronics.storage",
    "electronics.ssd",
    "electronics.hdd",
    "electronics.ram",
    "electronics.cpu",
    "electronics.gpu",
    "electronics.motherboard",
    "electronics.laptop",
    "electronics.desktop",
    "electronics.monitor",
    "electronics.networking",
    "electronics.peripherals",
    "electronics.accessories",
    "computer_hardware",
    "storage",
    "ssd",
    "hdd",
    "ram",
    "cpu",
    "gpu",
    "motherboard",
    "laptop",
    "desktop",
    "monitor",
    "networking",
    "peripherals",
    "accessories",
)
