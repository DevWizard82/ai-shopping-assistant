"""Explicit, direction-preserving exchange rates for landed-cost calculation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.domain.money import Money

__all__ = ["ExchangeRate", "ExchangeRates", "MissingExchangeRateError"]


class MissingExchangeRateError(ValueError):
    """Raised when no explicitly supplied rate converts one currency to another."""


def _validated_currency(code: object) -> str:
    """Reuse Money's currency syntax rules without duplicating them."""

    return Money(Decimal(0), code).currency  # type: ignore[arg-type]


@dataclass(frozen=True, slots=True)
class ExchangeRate:
    """One explicit rate: ``1 base = rate quote``.

    The direction is part of the value. The engine never inverts a rate
    implicitly, because a customs or reference rate is not interchangeable with
    its mathematical inverse.
    """

    base: str
    quote: str
    rate: Decimal
    as_of: datetime | None = None
    source: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "base", _validated_currency(self.base))
        object.__setattr__(self, "quote", _validated_currency(self.quote))
        if self.base == self.quote:
            raise ValueError("exchange-rate base and quote must differ")
        if isinstance(self.rate, bool) or not isinstance(self.rate, Decimal):
            raise TypeError("exchange rate must be a Decimal")
        if not self.rate.is_finite() or self.rate <= 0:
            raise ValueError("exchange rate must be finite and positive")
        if self.as_of is not None and not isinstance(self.as_of, datetime):
            raise TypeError("as_of must be a datetime or None")
        if self.source is not None:
            if not isinstance(self.source, str) or not self.source.strip():
                raise ValueError("source must be a non-empty string or None")
            object.__setattr__(self, "source", self.source.strip())


@dataclass(frozen=True, slots=True)
class ExchangeRates:
    """An immutable set of explicitly directed rates."""

    entries: tuple[ExchangeRate, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.entries, tuple):
            raise TypeError("entries must be a tuple of ExchangeRate values")
        seen: set[tuple[str, str]] = set()
        for entry in self.entries:
            if not isinstance(entry, ExchangeRate):
                raise TypeError("entries must contain ExchangeRate values")
            pair = (entry.base, entry.quote)
            if pair in seen:
                raise ValueError(f"duplicate exchange rate for {entry.base}->{entry.quote}")
            seen.add(pair)

    def get(self, base: str, quote: str) -> ExchangeRate | None:
        for entry in self.entries:
            if entry.base == base and entry.quote == quote:
                return entry
        return None

    def convert(self, money: Money, target_currency: str) -> tuple[Money, ExchangeRate | None]:
        """Convert ``money`` using an exact directed rate.

        Same-currency conversion returns the input unchanged with no rate.
        A missing direction raises :class:`MissingExchangeRateError`; the
        inverse is never tried.
        """

        if not isinstance(money, Money):
            raise TypeError("money must be a Money value")
        target = _validated_currency(target_currency)
        if money.currency == target:
            return money, None

        rate = self.get(money.currency, target)
        if rate is None:
            raise MissingExchangeRateError(
                f"no exchange rate supplied for {money.currency}->{target}"
            )
        return money.convert(rate.rate, target), rate
