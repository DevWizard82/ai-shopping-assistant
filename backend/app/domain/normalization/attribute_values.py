"""Typed values for product attributes.

These are immutable domain values only. Attribute definitions, vocabularies and
registries belong to a later stage; nothing here depends on a global registry.

Text and convertible measurements reuse A2.2/A2.3 primitives. ``AttributeMeasure``
is a deliberately temporary adapter for dimensions A2.3 does not own (mass,
frequency, electric charge, power); it never parses DATA or LENGTH units.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType

from app.domain.normalization.identifiers import Gtin, Mpn
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity

__all__ = [
    "AttributeDimension",
    "AttributeDimensionMismatchError",
    "AttributeKey",
    "AttributeMeasure",
    "AttributeObservation",
    "AttributeScalar",
    "AttributeUnit",
    "AttributeValue",
    "CategoricalValue",
    "DisplayResolution",
    "InexactAttributeMeasurementError",
    "InvalidAttributeValue",
    "OperatingSystem",
    "OperatingSystemFamily",
    "Version",
]

_ATTRIBUTE_KEY_PATTERN = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*")


class AttributeDimensionMismatchError(ValueError):
    """Raised when converting between measurement units of different dimensions."""


class InexactAttributeMeasurementError(ValueError):
    """Raised when a measurement conversion has no exact Decimal representation."""


def _require_str(value: object, name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string, got {type(value).__name__}")
    return value


def _require_non_empty_str(value: object, name: str) -> str:
    text = _require_str(value, name)
    if not text.strip():
        raise ValueError(f"{name} must not be empty")
    return text


def _require_int(
    value: object,
    name: str,
    *,
    minimum: int | None = None,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an int, got {type(value).__name__}")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}")
    return value


def _optional_int(
    value: object,
    name: str,
    *,
    minimum: int = 0,
) -> int | None:
    if value is None:
        return None
    return _require_int(value, name, minimum=minimum)


def _require_decimal(value: object, name: str) -> Decimal:
    if isinstance(value, (bool, float)):
        raise TypeError(
            f"{name} must be a Decimal, not {type(value).__name__}: "
            "binary floating point is not exact"
        )
    if not isinstance(value, Decimal):
        raise TypeError(f"{name} must be a Decimal, got {type(value).__name__}")
    if not value.is_finite():
        raise ValueError(f"{name} must be finite, got {value!r}")
    return value


def _coerce_enum(enum_type, value: object, name: str):
    try:
        return enum_type(value)
    except ValueError as exc:
        raise ValueError(f"unknown {name}: {value!r}") from exc


@dataclass(frozen=True, slots=True)
class AttributeKey:
    """Stable dotted key such as ``storage`` or ``display.refresh_rate``."""

    value: str

    def __post_init__(self) -> None:
        value = _require_non_empty_str(self.value, "value")
        if _ATTRIBUTE_KEY_PATTERN.fullmatch(value) is None:
            raise ValueError(
                f"attribute key must be dotted lowercase segments, got {value!r}"
            )

    def __str__(self) -> str:
        return self.value


# --- Measurement adapter (temporary until A2.3 gains these dimensions) -----


class AttributeDimension(StrEnum):
    """Dimensions owned by the A2.4 measurement adapter, not by A2.3."""

    MASS = "mass"
    FREQUENCY = "frequency"
    ELECTRIC_CHARGE = "electric_charge"
    POWER = "power"


class AttributeUnit(StrEnum):
    """Units for :class:`AttributeMeasure` only. Never DATA or LENGTH."""

    G = "g"
    KG = "kg"
    HZ = "Hz"
    KHZ = "kHz"
    MHZ = "MHz"
    GHZ = "GHz"
    MAH = "mAh"
    AH = "Ah"
    W = "W"
    KW = "kW"


@dataclass(frozen=True, slots=True)
class _AttributeUnitDefinition:
    dimension: AttributeDimension
    factor: Fraction  # to the dimension's base unit


_ATTRIBUTE_UNIT_DEFINITIONS = MappingProxyType(
    {
        AttributeUnit.G: _AttributeUnitDefinition(AttributeDimension.MASS, Fraction(1)),
        AttributeUnit.KG: _AttributeUnitDefinition(
            AttributeDimension.MASS, Fraction(1000)
        ),
        AttributeUnit.HZ: _AttributeUnitDefinition(
            AttributeDimension.FREQUENCY, Fraction(1)
        ),
        AttributeUnit.KHZ: _AttributeUnitDefinition(
            AttributeDimension.FREQUENCY, Fraction(1000)
        ),
        AttributeUnit.MHZ: _AttributeUnitDefinition(
            AttributeDimension.FREQUENCY, Fraction(10**6)
        ),
        AttributeUnit.GHZ: _AttributeUnitDefinition(
            AttributeDimension.FREQUENCY, Fraction(10**9)
        ),
        AttributeUnit.MAH: _AttributeUnitDefinition(
            AttributeDimension.ELECTRIC_CHARGE, Fraction(1)
        ),
        AttributeUnit.AH: _AttributeUnitDefinition(
            AttributeDimension.ELECTRIC_CHARGE, Fraction(1000)
        ),
        AttributeUnit.W: _AttributeUnitDefinition(
            AttributeDimension.POWER, Fraction(1)
        ),
        AttributeUnit.KW: _AttributeUnitDefinition(
            AttributeDimension.POWER, Fraction(1000)
        ),
    }
)


def _decimal_from_int(coefficient: int, scale: int) -> Decimal:
    """Build a Decimal exactly, without consulting the decimal context."""
    sign = int(coefficient < 0)
    digits = tuple(int(digit) for digit in str(abs(coefficient)))
    return Decimal((sign, digits, -scale))


def _exact_decimal(value: Fraction) -> Decimal | None:
    denominator = value.denominator
    twos = fives = 0

    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1

    if denominator != 1:
        return None

    scale = max(twos, fives)
    scaled = value.numerator * (10**scale) // value.denominator
    return _decimal_from_int(scaled, scale)


@dataclass(frozen=True, slots=True)
class AttributeMeasure:
    """A measurement in a dimension A2.3 does not own.

    ``original_unit`` is display metadata excluded from equality. Conversions
    are exact rational operations independent of the ambient decimal context;
    DATA and LENGTH units are rejected because they belong to ``Quantity``.
    """

    amount: Decimal
    unit: AttributeUnit
    original_unit: str | None = field(default=None, compare=False)

    def __post_init__(self) -> None:
        _require_decimal(self.amount, "amount")
        object.__setattr__(
            self, "unit", _coerce_enum(AttributeUnit, self.unit, "attribute unit")
        )
        if self.original_unit is not None:
            _require_str(self.original_unit, "original_unit")

    def to(self, unit: AttributeUnit) -> AttributeMeasure:
        target = _coerce_enum(AttributeUnit, unit, "attribute unit")
        source_definition = _ATTRIBUTE_UNIT_DEFINITIONS[self.unit]
        target_definition = _ATTRIBUTE_UNIT_DEFINITIONS[target]

        if source_definition.dimension is not target_definition.dimension:
            raise AttributeDimensionMismatchError(
                f"cannot convert {self.unit.value} "
                f"({source_definition.dimension.value}) to {target.value} "
                f"({target_definition.dimension.value})"
            )

        exact = (
            Fraction(self.amount) * source_definition.factor / target_definition.factor
        )
        converted = _exact_decimal(exact)
        if converted is None:
            raise InexactAttributeMeasurementError(
                f"conversion from {self.unit.value} to {target.value} is not exact"
            )

        return AttributeMeasure(amount=converted, unit=target)


# --- Versions and structured values ---------------------------------------


@dataclass(frozen=True, slots=True)
class Version:
    """A dotted version with canonical trailing-zero removal.

    ``major`` is positive; ``minor`` and ``patch`` are optional non-negative
    integers, and ``patch`` requires ``minor``. ``5``, ``5.0`` and ``5.0.0`` are
    equal after canonicalization.
    """

    major: int
    minor: int | None = None
    patch: int | None = None

    def __post_init__(self) -> None:
        major = _require_int(self.major, "major", minimum=1)
        minor = _optional_int(self.minor, "minor")
        patch = _optional_int(self.patch, "patch")

        if patch is not None and minor is None:
            raise ValueError("patch requires minor")

        if patch == 0:
            patch = None
        if patch is None and minor == 0:
            minor = None

        object.__setattr__(self, "major", major)
        object.__setattr__(self, "minor", minor)
        object.__setattr__(self, "patch", patch)

    def __str__(self) -> str:
        parts = [str(self.major)]
        if self.minor is not None:
            parts.append(str(self.minor))
            if self.patch is not None:
                parts.append(str(self.patch))
        return ".".join(parts)


class OperatingSystemFamily(StrEnum):
    ANDROID = "android"
    IOS = "ios"
    HARMONYOS = "harmonyos"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class OperatingSystem:
    family: OperatingSystemFamily
    version: Version | None = None
    original: str = field(default="", compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "family",
            _coerce_enum(OperatingSystemFamily, self.family, "operating system family"),
        )
        if self.version is not None and not isinstance(self.version, Version):
            raise TypeError("version must be a Version or None")
        _require_str(self.original, "original")


@dataclass(frozen=True, slots=True)
class CategoricalValue:
    """A controlled-vocabulary term. Membership is validated by a registry."""

    vocabulary: str
    canonical: str
    original: str = field(default="", compare=False)

    def __post_init__(self) -> None:
        _require_non_empty_str(self.vocabulary, "vocabulary")
        _require_non_empty_str(self.canonical, "canonical")
        _require_str(self.original, "original")


@dataclass(frozen=True, slots=True)
class DisplayResolution:
    """Orientation-independent pixel resolution.

    Equality uses the sorted pair only; ``original`` keeps the source ordering
    (``"1080 x 2400"`` vs ``"2400×1080"``).
    """

    short_side_px: int
    long_side_px: int
    original: str = field(default="", compare=False)

    def __post_init__(self) -> None:
        short = _require_int(self.short_side_px, "short_side_px", minimum=1)
        long = _require_int(self.long_side_px, "long_side_px", minimum=1)
        if short > long:
            raise ValueError("short_side_px must not exceed long_side_px")
        _require_str(self.original, "original")

    @classmethod
    def from_axes(
        cls, first: int, second: int, original: str = ""
    ) -> DisplayResolution:
        first = _require_int(first, "first", minimum=1)
        second = _require_int(second, "second", minimum=1)
        return cls(min(first, second), max(first, second), original)


type AttributeScalar = (
    NormalizedText
    | Quantity
    | AttributeMeasure
    | bool
    | CategoricalValue
    | DisplayResolution
    | Gtin
    | Mpn
    | Version
    | OperatingSystem
)

_ATTRIBUTE_SCALAR_TYPES = (
    NormalizedText,
    Quantity,
    AttributeMeasure,
    bool,
    CategoricalValue,
    DisplayResolution,
    Gtin,
    Mpn,
    Version,
    OperatingSystem,
)


@dataclass(frozen=True, slots=True)
class AttributeValue:
    """Canonical values for one attribute key.

    This is a representation only: it validates structure, not registry rules
    such as allowed units, cardinality or vocabulary membership.
    """

    key: AttributeKey
    values: tuple[AttributeScalar, ...]
    raw_text: tuple[str, ...] = field(default=(), compare=False)
    is_complete: bool = field(default=False, compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.key, AttributeKey):
            raise TypeError("key must be an AttributeKey")

        try:
            values = tuple(self.values)
        except TypeError as exc:
            raise TypeError("values must be an iterable") from exc
        if not values:
            raise ValueError("values must not be empty")

        unique: list[AttributeScalar] = []
        for value in values:
            if not isinstance(value, _ATTRIBUTE_SCALAR_TYPES):
                raise TypeError(f"unsupported attribute scalar: {type(value).__name__}")
            if value not in unique:
                unique.append(value)
        object.__setattr__(self, "values", tuple(unique))

        try:
            raw_text = tuple(self.raw_text)
        except TypeError as exc:
            raise TypeError("raw_text must be an iterable") from exc
        for item in raw_text:
            _require_str(item, "raw_text item")
        object.__setattr__(self, "raw_text", raw_text)

        if not isinstance(self.is_complete, bool):
            raise TypeError("is_complete must be a bool")


@dataclass(frozen=True, slots=True)
class InvalidAttributeValue:
    """A rejected observation. It never claims a canonical value."""

    key: AttributeKey
    raw_text: str
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.key, AttributeKey):
            raise TypeError("key must be an AttributeKey")
        _require_str(self.raw_text, "raw_text")
        _require_non_empty_str(self.reason, "reason")


type AttributeObservation = AttributeValue | InvalidAttributeValue
