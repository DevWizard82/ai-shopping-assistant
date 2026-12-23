"""Explicit FX failure types.

Unavailable pairs, provider failures, invalid rate data and freshness
rejections are deliberately distinct.
"""

from __future__ import annotations

from app.fx.freshness import FreshnessDecision


class FxError(Exception):
    """Base class for FX application errors."""


class ExchangeRateUnavailableError(FxError, LookupError):
    """The provider has no rate for the requested directed pair."""


class ExchangeRateProviderError(FxError, RuntimeError):
    """The provider failed while resolving a rate."""


class InvalidExchangeRateError(FxError, ValueError):
    """The provider returned malformed, mismatched or invalid rate data."""


class InvalidTimestampError(FxError, ValueError):
    """A timestamp is naive or otherwise unusable for comparison."""


class ExchangeRateFreshnessError(FxError, ValueError):
    """The resolved rate was rejected by the freshness policy."""

    def __init__(self, decision: FreshnessDecision):
        if not isinstance(decision, FreshnessDecision):
            raise TypeError("decision must be a FreshnessDecision")
        if decision.accepted:
            raise ValueError("cannot raise a freshness error for an accepted rate")
        self.decision = decision
        super().__init__(f"exchange rate rejected: {decision.reason}")
