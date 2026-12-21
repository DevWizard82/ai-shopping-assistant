"""Minimal exchange-rate provider contract and manual implementation."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

from app.domain.landed_cost.exchange import ExchangeRate, ExchangeRates


class ExchangeRateProvider(Protocol):
    """Supplies one explicitly directed rate or reports the pair unavailable.

    Implementations must return ``None`` when the directed pair is not
    available. Provider failures must raise (ideally
    :class:`app.fx.errors.ExchangeRateProviderError`) instead of looking like an
    unavailable pair. Implementations must never invert a rate or invent one.
    """

    async def get_rate(self, base: str, quote: str) -> ExchangeRate | None: ...


class ManualExchangeRateProvider:
    """Deterministic provider backed by explicitly configured directed rates."""

    __slots__ = ("_rates",)

    def __init__(self, rates: ExchangeRates | Iterable[ExchangeRate] = ()):
        if isinstance(rates, ExchangeRates):
            self._rates = rates
        else:
            self._rates = ExchangeRates(tuple(rates))

    @property
    def rates(self) -> ExchangeRates:
        """Immutable configured rate set."""

        return self._rates

    async def get_rate(self, base: str, quote: str) -> ExchangeRate | None:
        return self._rates.get(base, quote)
