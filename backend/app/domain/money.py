"""Framework-independent monetary value object.

:class:`Money` is the foundation for every financial calculation in the
Shopping Intelligence layer. It depends on nothing but the Python standard
library: no web framework, database, cache or HTTP client imports belong here.

Currency codes are validated for *syntax* only: exactly three uppercase ASCII
letters. That is not the same as being a registered ISO 4217 currency, and this
module makes no such claim. Which currencies are actually supported is decided
by the future FX service.

Amounts are always :class:`~decimal.Decimal`. Floats are rejected instead of
being silently converted, because binary floating point cannot represent
decimal money exactly.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import (
    ROUND_05UP,
    ROUND_CEILING,
    ROUND_DOWN,
    ROUND_FLOOR,
    ROUND_HALF_DOWN,
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
    ROUND_UP,
    Decimal,
    InvalidOperation,
)

__all__ = ["CurrencyMismatchError", "Money"]

CURRENCY_CODE_LENGTH = 3

ROUNDING_MODES = frozenset(
    {
        ROUND_05UP,
        ROUND_CEILING,
        ROUND_DOWN,
        ROUND_FLOOR,
        ROUND_HALF_DOWN,
        ROUND_HALF_EVEN,
        ROUND_HALF_UP,
        ROUND_UP,
    }
)


class CurrencyMismatchError(ValueError):
    """Raised when an operation mixes two different currencies."""


def _validate_currency(currency: object) -> str:
    if not isinstance(currency, str):
        raise TypeError(f"currency must be a string, got {type(currency).__name__}")

    is_ascii_uppercase = all("A" <= char <= "Z" for char in currency)
    if len(currency) != CURRENCY_CODE_LENGTH or not is_ascii_uppercase:
        raise ValueError(
            "currency must be exactly "
            f"{CURRENCY_CODE_LENGTH} uppercase ASCII letters, got {currency!r}"
        )

    return currency


def _coerce_amount(amount: object) -> Decimal:
    if isinstance(amount, bool):
        raise TypeError("amount must be Decimal, int or decimal string, not bool")

    if isinstance(amount, float):
        raise TypeError(
            "amount must not be a float: binary floating point cannot represent "
            "decimal money exactly; pass Decimal, int or a decimal string instead"
        )

    if isinstance(amount, Decimal):
        value = amount
    elif isinstance(amount, int):
        value = Decimal(amount)
    elif isinstance(amount, str):
        try:
            value = Decimal(amount.strip())
        except InvalidOperation as exc:
            raise ValueError(
                f"amount is not a valid decimal string: {amount!r}"
            ) from exc
    else:
        raise TypeError(
            "amount must be Decimal, int or decimal string, "
            f"got {type(amount).__name__}"
        )

    if not value.is_finite():
        raise ValueError(f"amount must be finite, got {value!r}")

    return value


def _coerce_rate(rate: object) -> Decimal:
    if isinstance(rate, float):
        raise TypeError(
            "FX rate must be a Decimal, not a float: binary floating point "
            "cannot represent a decimal rate exactly"
        )

    if not isinstance(rate, Decimal):
        raise TypeError(f"FX rate must be a Decimal, got {type(rate).__name__}")

    if not rate.is_finite():
        raise ValueError(f"FX rate must be finite, got {rate!r}")

    if rate <= 0:
        raise ValueError(f"FX rate must be positive, got {rate!r}")

    return rate


# Exact arithmetic helpers.
#
# Decimal operations normally honour the ambient context, whose default
# precision is 28 significant digits, so large sums or products can be rounded
# silently. Instead of temporarily raising the context precision (which would
# still depend on context limits and exceptions), these helpers operate on the
# signed integer coefficients and exponents directly. Python integers are
# arbitrary precision, and the Decimal tuple constructor is exact and does not
# consult the context, so results are exact and the caller's context is never
# read or modified.


def _coefficient_and_exponent(value: Decimal) -> tuple[int, int]:
    sign, digits, exponent = value.as_tuple()
    coefficient = int("".join(map(str, digits))) if digits else 0

    return (-coefficient if sign else coefficient), exponent


def _from_coefficient_and_exponent(coefficient: int, exponent: int) -> Decimal:
    digits = tuple(int(digit) for digit in str(abs(coefficient)))
    return Decimal((int(coefficient < 0), digits, exponent))


def _exact_add(left: Decimal, right: Decimal) -> Decimal:
    left_coefficient, left_exponent = _coefficient_and_exponent(left)
    right_coefficient, right_exponent = _coefficient_and_exponent(right)
    exponent = min(left_exponent, right_exponent)

    return _from_coefficient_and_exponent(
        left_coefficient * 10 ** (left_exponent - exponent)
        + right_coefficient * 10 ** (right_exponent - exponent),
        exponent,
    )


def _exact_subtract(left: Decimal, right: Decimal) -> Decimal:
    left_coefficient, left_exponent = _coefficient_and_exponent(left)
    right_coefficient, right_exponent = _coefficient_and_exponent(right)
    exponent = min(left_exponent, right_exponent)

    return _from_coefficient_and_exponent(
        left_coefficient * 10 ** (left_exponent - exponent)
        - right_coefficient * 10 ** (right_exponent - exponent),
        exponent,
    )


def _exact_multiply(left: Decimal, right: Decimal) -> Decimal:
    left_coefficient, left_exponent = _coefficient_and_exponent(left)
    right_coefficient, right_exponent = _coefficient_and_exponent(right)

    return _from_coefficient_and_exponent(
        left_coefficient * right_coefficient,
        left_exponent + right_exponent,
    )


@dataclass(frozen=True, slots=True)
class Money:
    """An immutable amount of money in a single currency.

    ``amount`` accepts a :class:`~decimal.Decimal`, an ``int`` or a decimal
    string and is stored as a finite ``Decimal``. ``currency`` must be three
    uppercase ASCII letters; this is a syntax check, not an ISO 4217 lookup.

    Equality is value equality: same currency and numerically equal amounts,
    so ``Money(Decimal("1.0"), "MAD") == Money(Decimal("1.00"), "MAD")``.
    The scale of an amount is preserved until :meth:`quantize` is called
    explicitly.
    """

    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "amount", _coerce_amount(self.amount))
        object.__setattr__(self, "currency", _validate_currency(self.currency))

    def __str__(self) -> str:
        return f"{self.amount} {self.currency}"

    def __add__(self, other: object) -> Money:
        if not isinstance(other, Money):
            return NotImplemented

        self._require_same_currency(other, "add")
        return Money(_exact_add(self.amount, other.amount), self.currency)

    def __sub__(self, other: object) -> Money:
        if not isinstance(other, Money):
            return NotImplemented

        self._require_same_currency(other, "subtract")
        return Money(_exact_subtract(self.amount, other.amount), self.currency)

    def convert(self, rate: Decimal, target_currency: str) -> Money:
        """Convert to ``target_currency`` using an explicit positive FX rate.

        The rate is applied as-is (``amount * rate``); no rounding happens here,
        regardless of the ambient decimal context precision. Call
        :meth:`quantize` when a final display scale is required.
        """
        validated_rate = _coerce_rate(rate)
        validated_currency = _validate_currency(target_currency)

        return Money(_exact_multiply(self.amount, validated_rate), validated_currency)

    def quantize(self, scale: int, rounding: str = ROUND_HALF_UP) -> Money:
        """Round to ``scale`` decimal places using an explicit rounding mode."""
        if isinstance(scale, bool) or not isinstance(scale, int):
            raise TypeError(f"scale must be an int, got {type(scale).__name__}")

        if scale < 0:
            raise ValueError(f"scale must be non-negative, got {scale}")

        if rounding not in ROUNDING_MODES:
            raise ValueError(f"unsupported rounding mode: {rounding!r}")

        exponent = Decimal(1).scaleb(-scale)
        return Money(self.amount.quantize(exponent, rounding=rounding), self.currency)

    def _require_same_currency(self, other: Money, operation: str) -> None:
        if self.currency != other.currency:
            raise CurrencyMismatchError(
                f"cannot {operation} {self.currency} and {other.currency}: "
                "currencies must match; convert explicitly first"
            )
