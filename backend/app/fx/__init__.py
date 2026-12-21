"""Application-level foreign-exchange abstraction.

Rates are always explicitly directed (``1 base = rate quote``), and a resolved
rate is captured as an immutable snapshot with its freshness decision.
"""

from app.fx.errors import (
    ExchangeRateFreshnessError,
    ExchangeRateProviderError,
    ExchangeRateUnavailableError,
    FxError,
    InvalidExchangeRateError,
    InvalidTimestampError,
)
from app.fx.freshness import (
    FreshnessDecision,
    FreshnessPolicy,
    FreshnessStatus,
    TimestampPolicy,
)
from app.fx.providers import ExchangeRateProvider, ManualExchangeRateProvider
from app.fx.resolver import Clock, FxRateResolver
from app.fx.snapshot import ExchangeRateSnapshot

__all__ = [
    "Clock",
    "ExchangeRateFreshnessError",
    "ExchangeRateProvider",
    "ExchangeRateProviderError",
    "ExchangeRateSnapshot",
    "ExchangeRateUnavailableError",
    "FreshnessDecision",
    "FreshnessPolicy",
    "FreshnessStatus",
    "FxError",
    "FxRateResolver",
    "InvalidExchangeRateError",
    "InvalidTimestampError",
    "ManualExchangeRateProvider",
    "TimestampPolicy",
]
