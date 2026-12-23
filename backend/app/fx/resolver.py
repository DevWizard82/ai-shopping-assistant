"""Application-level resolution of one fresh, directed FX snapshot."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal

from app.domain.landed_cost.exchange import ExchangeRate
from app.domain.money import Money
from app.fx.errors import (
    ExchangeRateFreshnessError,
    ExchangeRateProviderError,
    ExchangeRateUnavailableError,
    FxError,
    InvalidExchangeRateError,
    InvalidTimestampError,
)
from app.fx.freshness import FreshnessPolicy
from app.fx.providers import ExchangeRateProvider
from app.fx.snapshot import ExchangeRateSnapshot

Clock = Callable[[], datetime]


class FxRateResolver:
    """Resolve, validate, freshness-check and snapshot one directed rate."""

    def __init__(
        self,
        provider: ExchangeRateProvider,
        policy: FreshnessPolicy,
        *,
        clock: Clock | None = None,
        provider_id: str | None = None,
    ):
        if not isinstance(policy, FreshnessPolicy):
            raise TypeError("policy must be a FreshnessPolicy")
        if clock is not None and not callable(clock):
            raise TypeError("clock must be callable")
        if provider_id is not None and (
            not isinstance(provider_id, str) or not provider_id.strip()
        ):
            raise ValueError("provider_id must be a non-empty string or None")

        self.provider = provider
        self.policy = policy
        self.clock = clock or (lambda: datetime.now(UTC))
        self.provider_id = provider_id

    async def resolve(self, base: str, quote: str) -> ExchangeRateSnapshot:
        base = Money(Decimal(0), base).currency
        quote = Money(Decimal(0), quote).currency
        if base == quote:
            raise InvalidExchangeRateError(
                "base and quote must differ; no FX rate is needed for identical currencies"
            )

        now = self.clock()
        if (
            not isinstance(now, datetime)
            or now.tzinfo is None
            or now.utcoffset() is None
        ):
            raise InvalidTimestampError("clock must return a timezone-aware datetime")

        try:
            rate = await self.provider.get_rate(base, quote)
        except FxError:
            raise
        except Exception as exc:  # provider bugs must not look like missing pairs
            raise ExchangeRateProviderError(
                f"exchange-rate provider failed for {base}->{quote}"
            ) from exc

        if rate is None:
            raise ExchangeRateUnavailableError(
                f"no exchange rate available for {base}->{quote}"
            )
        if not isinstance(rate, ExchangeRate):
            raise InvalidExchangeRateError(
                "provider returned something other than an ExchangeRate"
            )
        if rate.base != base or rate.quote != quote:
            raise InvalidExchangeRateError(
                "provider returned the wrong pair: "
                f"requested {base}->{quote}, got {rate.base}->{rate.quote}"
            )

        decision = self.policy.evaluate(rate.as_of, now)
        if not decision.accepted:
            raise ExchangeRateFreshnessError(decision)

        return ExchangeRateSnapshot.from_rate(
            rate,
            captured_at=now,
            provider_id=self.provider_id or type(self.provider).__name__,
        )
