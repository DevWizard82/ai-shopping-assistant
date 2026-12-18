"""Physical quantities and exact unit conversion.

All arithmetic is exact rational arithmetic (:class:`fractions.Fraction`) and
never reads or modifies the ambient decimal context. A conversion that cannot
be represented as a terminating Decimal raises unless the caller supplies an
explicit precision, which is the only rounding boundary.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType

__all__ = [
    "ConversionResult",
    "Dimension",
    "DimensionMismatchError",
    "InexactConversionError",
    "Quantity",
    "RoundingMode",
    "Unit",
    "UnknownUnit",
    "parse_unit",
]

MAX_CONVERSION_PRECISION = 30


class Dimension(StrEnum):
    """Physical dimension a unit measures."""

    DATA = "data"
    LENGTH = "length"


class Unit(StrEnum):
    """Supported units. DATA uses the byte; LENGTH uses the millimetre."""

    B = "B"
    KB = "KB"
    MB = "MB"
    GB = "GB"
    TB = "TB"
    KiB = "KiB"
    MiB = "MiB"
    GiB = "GiB"
    TiB = "TiB"
    MM = "mm"
    CM = "cm"
    M = "m"
    INCH = "in"


class RoundingMode(StrEnum):
    """How an inexact conversion is rounded."""

    HALF_UP = "half_up"
    HALF_EVEN = "half_even"
    DOWN = "down"
    UP = "up"


class InexactConversionError(ValueError):
    """Raised when a conversion has no terminating Decimal representation."""


class DimensionMismatchError(ValueError):
    """Raised when converting between units of different dimensions."""


@dataclass(frozen=True, slots=True)
class _UnitDefinition:
    dimension: Dimension
    factor: Fraction  # to the dimension's base unit


_UNIT_DEFINITIONS = MappingProxyType(
    {
        Unit.B: _UnitDefinition(Dimension.DATA, Fraction(1)),
        Unit.KB: _UnitDefinition(Dimension.DATA, Fraction(10**3)),
        Unit.MB: _UnitDefinition(Dimension.DATA, Fraction(10**6)),
        Unit.GB: _UnitDefinition(Dimension.DATA, Fraction(10**9)),
        Unit.TB: _UnitDefinition(Dimension.DATA, Fraction(10**12)),
        Unit.KiB: _UnitDefinition(Dimension.DATA, Fraction(2**10)),
        Unit.MiB: _UnitDefinition(Dimension.DATA, Fraction(2**20)),
        Unit.GiB: _UnitDefinition(Dimension.DATA, Fraction(2**30)),
        Unit.TiB: _UnitDefinition(Dimension.DATA, Fraction(2**40)),
        Unit.MM: _UnitDefinition(Dimension.LENGTH, Fraction(1)),
        Unit.CM: _UnitDefinition(Dimension.LENGTH, Fraction(10)),
        Unit.M: _UnitDefinition(Dimension.LENGTH, Fraction(1000)),
        Unit.INCH: _UnitDefinition(Dimension.LENGTH, Fraction(127, 5)),
    }
)

# Exact, case-sensitive aliases. Lowercase French octet forms end in "o" and
# cannot be confused with bit symbols, so they are accepted too.
_UNIT_ALIASES = MappingProxyType(
    {
        "B": Unit.B,
        "o": Unit.B,
        "KB": Unit.KB,
        "MB": Unit.MB,
        "GB": Unit.GB,
        "TB": Unit.TB,
        "KiB": Unit.KiB,
        "MiB": Unit.MiB,
        "GiB": Unit.GiB,
        "TiB": Unit.TiB,
        "Ko": Unit.KB,
        "Mo": Unit.MB,
        "Go": Unit.GB,
        "To": Unit.TB,
        "Kio": Unit.KiB,
        "Mio": Unit.MiB,
        "Gio": Unit.GiB,
        "Tio": Unit.TiB,
        "ko": Unit.KB,
        "mo": Unit.MB,
        "go": Unit.GB,
        "to": Unit.TB,
        "kio": Unit.KiB,
        "mio": Unit.MiB,
        "gio": Unit.GiB,
        "tio": Unit.TiB,
        "mm": Unit.MM,
        "cm": Unit.CM,
        "m": Unit.M,
        "in": Unit.INCH,
        "inch": Unit.INCH,
    }
)

_AMBIGUOUS_BARE_TOKENS = frozenset({"K", "M", "G", "T"})

# Bit symbols: an optional K/M/G/T (or Ki/Mi/Gi/Ti) prefix followed by a
# lowercase "b". Uppercase "B" is the byte symbol and never matches.
_BIT_LIKE_PATTERN = re.compile(r"(?:[kKmMgGtT]i?)?b")


def _coerce_dimension(dimension: object) -> Dimension:
    try:
        return Dimension(dimension)
    except ValueError as exc:
        raise ValueError(f"unknown dimension: {dimension!r}") from exc


def _coerce_unit(unit: object) -> Unit:
    try:
        return Unit(unit)
    except ValueError as exc:
        raise ValueError(f"unknown unit: {unit!r}") from exc


def _coerce_rounding(rounding: object) -> RoundingMode:
    try:
        return RoundingMode(rounding)
    except ValueError as exc:
        raise ValueError(f"unsupported rounding mode: {rounding!r}") from exc


def _validate_precision(precision: object) -> int | None:
    if precision is None:
        return None

    if isinstance(precision, bool) or not isinstance(precision, int):
        raise TypeError(
            f"precision must be an int or None, got {type(precision).__name__}"
        )

    if not 0 <= precision <= MAX_CONVERSION_PRECISION:
        raise ValueError(
            f"precision must be between 0 and {MAX_CONVERSION_PRECISION} "
            f"decimal places, got {precision}"
        )

    return precision


def _decimal_from_int(coefficient: int, scale: int) -> Decimal:
    """Build a Decimal exactly, without consulting the decimal context."""
    sign = int(coefficient < 0)
    digits = tuple(int(digit) for digit in str(abs(coefficient)))
    return Decimal((sign, digits, -scale))


def _exact_decimal(value: Fraction) -> Decimal | None:
    """Return an exact Decimal, or ``None`` if the expansion is non-terminating."""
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


def _round_fraction(
    value: Fraction,
    precision: int,
    rounding: RoundingMode,
) -> Decimal:
    """Round an exact rational to ``precision`` decimal places, once."""
    scaled = value * (10**precision)
    sign = -1 if scaled.numerator < 0 else 1
    quotient, remainder = divmod(abs(scaled.numerator), scaled.denominator)

    if remainder:
        if rounding is RoundingMode.DOWN:
            increment = False
        elif rounding is RoundingMode.UP:
            increment = True
        else:
            doubled = 2 * remainder
            if doubled != scaled.denominator:
                increment = doubled > scaled.denominator
            elif rounding is RoundingMode.HALF_UP:
                increment = True
            else:  # HALF_EVEN
                increment = quotient % 2 == 1

        if increment:
            quotient += 1

    return _decimal_from_int(sign * quotient, precision)


def parse_unit(
    token: str,
    *,
    dimension: Dimension | None = None,
    amount_text: str = "",
) -> Unit | UnknownUnit:
    """Resolve one unit token, or explain why it cannot be resolved.

    ``dimension`` is context, not a filter: it is required only to interpret
    ambiguous symbols such as ``"`` and ``″`` as inches. Known unambiguous
    units are returned regardless of the hint.
    """
    if not isinstance(token, str):
        raise TypeError(f"token must be a string, got {type(token).__name__}")
    if not isinstance(amount_text, str):
        raise TypeError("amount_text must be a string")
    if dimension is not None:
        dimension = _coerce_dimension(dimension)

    stripped = token.strip()
    if not stripped:
        raise ValueError("unit token must not be empty")

    if stripped in {'"', "″"}:
        if dimension is Dimension.LENGTH:
            return Unit.INCH
        return UnknownUnit(
            amount_text,
            token,
            "ambiguous_symbol_requires_dimension",
        )

    if stripped == "'":
        return UnknownUnit(amount_text, token, "feet_not_supported")

    # Lowercase "b" conventionally means bit. Bits are not supported, so never
    # reinterpret these as bytes.
    if _BIT_LIKE_PATTERN.fullmatch(stripped):
        return UnknownUnit(amount_text, token, "bit_units_not_supported")

    if stripped in _AMBIGUOUS_BARE_TOKENS:
        return UnknownUnit(amount_text, token, "ambiguous_unit")

    unit = _UNIT_ALIASES.get(stripped)
    if unit is None:
        return UnknownUnit(amount_text, token, "unsupported_unit")

    return unit


@dataclass(frozen=True, slots=True)
class UnknownUnit:
    """An unresolved unit token. Its source lives in the enclosing Evidence."""

    amount_text: str
    original_unit: str
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.amount_text, str):
            raise TypeError("amount_text must be a string")
        if not isinstance(self.original_unit, str):
            raise TypeError("original_unit must be a string")
        if not self.original_unit.strip():
            raise ValueError("original_unit must not be empty")
        if not isinstance(self.reason, str):
            raise TypeError("reason must be a string")
        if not self.reason.strip():
            raise ValueError("reason must not be empty")


@dataclass(frozen=True, slots=True)
class Quantity:
    """An exact amount in one unit.

    ``original_unit`` is source/display metadata: it is preserved but excluded
    from equality and hashing. Zero and negative amounts are allowed here;
    attribute-specific rules belong to a later stage.
    """

    amount: Decimal
    unit: Unit
    original_unit: str | None = field(default=None, compare=False)

    def __post_init__(self) -> None:
        if isinstance(self.amount, (bool, float)):
            raise TypeError(
                "amount must be a Decimal, not "
                f"{type(self.amount).__name__}: binary floating point is not exact"
            )
        if not isinstance(self.amount, Decimal):
            raise TypeError(
                f"amount must be a Decimal, got {type(self.amount).__name__}"
            )
        if not self.amount.is_finite():
            raise ValueError(f"amount must be finite, got {self.amount!r}")

        object.__setattr__(self, "unit", _coerce_unit(self.unit))

        if self.original_unit is not None and not isinstance(self.original_unit, str):
            raise TypeError("original_unit must be a string or None")

    def to(
        self,
        unit: Unit,
        *,
        precision: int | None = None,
        rounding: RoundingMode = RoundingMode.HALF_UP,
    ) -> ConversionResult:
        """Convert to ``unit``, exactly or with one explicit rounding step."""
        target = _coerce_unit(unit)
        validated_precision = _validate_precision(precision)
        validated_rounding = _coerce_rounding(rounding)

        source_definition = _UNIT_DEFINITIONS[self.unit]
        target_definition = _UNIT_DEFINITIONS[target]

        if source_definition.dimension is not target_definition.dimension:
            raise DimensionMismatchError(
                f"cannot convert {self.unit.value} "
                f"({source_definition.dimension.value}) to {target.value} "
                f"({target_definition.dimension.value})"
            )

        exact_value = (
            Fraction(self.amount) * source_definition.factor / target_definition.factor
        )
        exact_decimal = _exact_decimal(exact_value)

        if exact_decimal is not None:
            return ConversionResult(
                quantity=Quantity(amount=exact_decimal, unit=target),
                exact=True,
            )

        if validated_precision is None:
            raise InexactConversionError(
                f"conversion from {self.unit.value} to {target.value} has no "
                "terminating decimal representation; pass an explicit precision"
            )

        rounded = _round_fraction(
            exact_value,
            validated_precision,
            validated_rounding,
        )
        return ConversionResult(
            quantity=Quantity(amount=rounded, unit=target),
            exact=False,
            precision=validated_precision,
            rounding=validated_rounding,
        )


@dataclass(frozen=True, slots=True)
class ConversionResult:
    """A converted quantity plus whether and how it was rounded.

    Exact results carry no rounding metadata. Rounded results must specify both
    the precision (decimal places) and the rounding mode.
    """

    quantity: Quantity
    exact: bool
    precision: int | None = None
    rounding: RoundingMode | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.quantity, Quantity):
            raise TypeError("quantity must be a Quantity")
        if not isinstance(self.exact, bool):
            raise TypeError("exact must be a bool")
        if self.quantity.original_unit is not None:
            raise ValueError("a converted quantity must not carry original_unit")

        if self.exact:
            if self.precision is not None or self.rounding is not None:
                raise ValueError(
                    "an exact result must not carry precision or rounding metadata"
                )
            return

        precision = _validate_precision(self.precision)
        if precision is None:
            raise ValueError("a rounded result must specify precision")
        if self.rounding is None:
            raise ValueError("a rounded result must specify a rounding mode")

        object.__setattr__(self, "rounding", _coerce_rounding(self.rounding))
