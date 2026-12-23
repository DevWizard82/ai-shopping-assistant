from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.domain.landed_cost import (
    ExchangeRate,
    ExchangeRates,
    LandedCostCalculator,
)
from app.domain.money import Money
from app.fx import (
    ExchangeRateFreshnessError,
    ExchangeRateProviderError,
    ExchangeRateSnapshot,
    ExchangeRateUnavailableError,
    FreshnessPolicy,
    FreshnessStatus,
    FxRateResolver,
    InvalidExchangeRateError,
    InvalidTimestampError,
    ManualExchangeRateProvider,
    TimestampPolicy,
)

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def make_rate(
    base="EUR",
    quote="MAD",
    value="10.8500",
    observed_at=NOW - timedelta(hours=1),
    source="test-provider",
):
    return ExchangeRate(
        base,
        quote,
        Decimal(value),
        as_of=observed_at,
        source=source,
    )


def make_policy(max_age=timedelta(hours=2), **kwargs):
    return FreshnessPolicy(max_age=max_age, **kwargs)


def make_resolver(provider, policy=None, clock=lambda: NOW):
    return FxRateResolver(provider, policy or make_policy(), clock=clock)


async def test_manual_provider_returns_directed_rate_and_missing_pair():
    provider = ManualExchangeRateProvider((make_rate(),))

    assert await provider.get_rate("EUR", "MAD") == make_rate()
    assert await provider.get_rate("MAD", "EUR") is None
    assert await provider.get_rate("USD", "MAD") is None


async def test_manual_provider_supports_multiple_pairs():
    eur_mad = make_rate()
    usd_mad = make_rate("USD", "MAD", "9.20")
    provider = ManualExchangeRateProvider((eur_mad, usd_mad))

    assert await provider.get_rate("EUR", "MAD") == eur_mad
    assert await provider.get_rate("USD", "MAD") == usd_mad


def test_manual_provider_rejects_duplicate_directions():
    with pytest.raises(ValueError, match="duplicate"):
        ManualExchangeRateProvider((make_rate(), make_rate()))


def test_manual_provider_exposes_immutable_rates():
    provider = ManualExchangeRateProvider((make_rate(),))

    assert isinstance(provider.rates, ExchangeRates)
    with pytest.raises(FrozenInstanceError):
        provider.rates.entries = ()


@pytest.mark.parametrize(
    "value",
    [Decimal(0), Decimal(-1), Decimal("NaN"), Decimal("Infinity"), 10.85],
)
def test_exchange_rate_rejects_invalid_values(value):
    with pytest.raises((TypeError, ValueError)):
        ExchangeRate("EUR", "MAD", value)


def test_snapshot_from_rate_roundtrips_exactly():
    rate = make_rate(value="10.1234567890123456789")
    snapshot = ExchangeRateSnapshot.from_rate(
        rate,
        captured_at=NOW,
        provider_id="manual",
        metadata=(("region", "MA"),),
    )

    assert snapshot.base == "EUR"
    assert snapshot.quote == "MAD"
    assert snapshot.rate == Decimal("10.1234567890123456789")
    assert snapshot.source == "test-provider"
    assert snapshot.observed_at == rate.as_of
    assert snapshot.captured_at == NOW
    assert snapshot.provider_id == "manual"
    assert snapshot.to_exchange_rate() == rate


def test_snapshot_is_immutable():
    snapshot = ExchangeRateSnapshot.from_rate(make_rate(), captured_at=NOW)

    with pytest.raises(FrozenInstanceError):
        snapshot.rate = Decimal(1)


def test_snapshot_serialization_is_deterministic():
    snapshot = ExchangeRateSnapshot.from_rate(
        make_rate(),
        captured_at=NOW,
        provider_id="manual",
        metadata=(("b", "2"), ("a", "1")),
    )

    assert list(snapshot.to_dict()) == [
        "base",
        "quote",
        "rate",
        "source",
        "observed_at",
        "captured_at",
        "provider_id",
        "metadata",
    ]
    assert snapshot.to_json() == snapshot.to_json()
    assert '"rate":"10.8500"' in snapshot.to_json()
    assert '"base":"EUR"' in snapshot.to_json()


def test_snapshot_rejects_naive_timestamps():
    with pytest.raises(ValueError, match="timezone-aware"):
        ExchangeRateSnapshot.from_rate(
            make_rate(observed_at=datetime(2026, 1, 1, 11, 0)),
            captured_at=NOW,
        )
    with pytest.raises(ValueError, match="timezone-aware"):
        ExchangeRateSnapshot.from_rate(
            make_rate(),
            captured_at=datetime(2026, 1, 1, 12, 0),
        )


def test_freshness_accepts_fresh_rate():
    decision = make_policy().evaluate(NOW - timedelta(hours=1), NOW)

    assert decision.status is FreshnessStatus.FRESH
    assert decision.accepted is True
    assert decision.age == timedelta(hours=1)


def test_freshness_rejects_stale_rate():
    decision = make_policy().evaluate(NOW - timedelta(hours=3), NOW)

    assert decision.status is FreshnessStatus.STALE
    assert decision.accepted is False


def test_freshness_boundary_is_exactly_max_age():
    decision = make_policy().evaluate(NOW - timedelta(hours=2), NOW)

    assert decision.status is FreshnessStatus.FRESH
    assert decision.accepted is True


def test_freshness_missing_timestamp_defaults_to_reject():
    decision = make_policy().evaluate(None, NOW)

    assert decision.status is FreshnessStatus.MISSING_TIMESTAMP
    assert decision.accepted is False


def test_freshness_missing_timestamp_can_be_accepted():
    decision = make_policy(
        on_missing_timestamp=TimestampPolicy.ACCEPT
    ).evaluate(None, NOW)

    assert decision.status is FreshnessStatus.MISSING_TIMESTAMP
    assert decision.accepted is True


def test_freshness_future_timestamp_defaults_to_reject():
    decision = make_policy().evaluate(NOW + timedelta(hours=1), NOW)

    assert decision.status is FreshnessStatus.FUTURE_TIMESTAMP
    assert decision.accepted is False
    assert decision.age == timedelta(hours=-1)


def test_freshness_future_timestamp_can_be_accepted():
    decision = make_policy(
        on_future_timestamp=TimestampPolicy.ACCEPT
    ).evaluate(NOW + timedelta(hours=1), NOW)

    assert decision.status is FreshnessStatus.FUTURE_TIMESTAMP
    assert decision.accepted is True


def test_freshness_naive_observation_is_invalid():
    decision = make_policy().evaluate(datetime(2026, 1, 1, 11, 0), NOW)

    assert decision.status is FreshnessStatus.INVALID_TIMESTAMP
    assert decision.accepted is False


def test_freshness_naive_now_raises():
    with pytest.raises(ValueError, match="timezone-aware"):
        make_policy().evaluate(NOW, datetime(2026, 1, 1, 12, 0))


def test_freshness_compares_aware_timestamps_across_offsets():
    observed = datetime(
        2026, 1, 1, 13, 0, tzinfo=timezone(timedelta(hours=1))
    )  # 12:00 UTC
    decision = make_policy().evaluate(observed, NOW)

    assert decision.age == timedelta(0)
    assert decision.accepted is True


def test_freshness_policy_validates_configuration():
    with pytest.raises(ValueError):
        FreshnessPolicy(timedelta(0))
    with pytest.raises(ValueError):
        FreshnessPolicy(timedelta(seconds=-1))
    with pytest.raises(TypeError):
        FreshnessPolicy(60)
    with pytest.raises(TypeError):
        FreshnessPolicy(timedelta(hours=1), on_missing_timestamp="accept")


async def test_resolver_returns_snapshot_for_fresh_rate():
    snapshot = await make_resolver(ManualExchangeRateProvider((make_rate(),))).resolve(
        "EUR", "MAD"
    )

    assert snapshot.base == "EUR"
    assert snapshot.quote == "MAD"
    assert snapshot.rate == Decimal("10.8500")
    assert snapshot.observed_at == NOW - timedelta(hours=1)
    assert snapshot.captured_at == NOW
    assert snapshot.provider_id == "ManualExchangeRateProvider"


async def test_resolver_rejects_stale_rate():
    resolver = make_resolver(
        ManualExchangeRateProvider(
            (make_rate(observed_at=NOW - timedelta(hours=3)),)
        )
    )

    with pytest.raises(ExchangeRateFreshnessError) as excinfo:
        await resolver.resolve("EUR", "MAD")

    assert excinfo.value.decision.status is FreshnessStatus.STALE


async def test_resolver_missing_timestamp_rejected_by_default():
    resolver = make_resolver(
        ManualExchangeRateProvider((make_rate(observed_at=None),))
    )

    with pytest.raises(ExchangeRateFreshnessError) as excinfo:
        await resolver.resolve("EUR", "MAD")

    assert excinfo.value.decision.status is FreshnessStatus.MISSING_TIMESTAMP


async def test_resolver_missing_timestamp_can_be_accepted():
    resolver = make_resolver(
        ManualExchangeRateProvider((make_rate(observed_at=None),)),
        make_policy(on_missing_timestamp=TimestampPolicy.ACCEPT),
    )

    snapshot = await resolver.resolve("EUR", "MAD")
    assert snapshot.observed_at is None


async def test_resolver_future_timestamp_rejected_by_default():
    resolver = make_resolver(
        ManualExchangeRateProvider((make_rate(observed_at=NOW + timedelta(hours=1)),))
    )

    with pytest.raises(ExchangeRateFreshnessError) as excinfo:
        await resolver.resolve("EUR", "MAD")

    assert excinfo.value.decision.status is FreshnessStatus.FUTURE_TIMESTAMP


async def test_resolver_unavailable_pair_is_not_a_provider_failure():
    resolver = make_resolver(ManualExchangeRateProvider())

    with pytest.raises(ExchangeRateUnavailableError):
        await resolver.resolve("EUR", "MAD")


class FailingProvider:
    async def get_rate(self, base, quote):
        raise RuntimeError("boom")


class RaisingFxProvider:
    async def get_rate(self, base, quote):
        raise ExchangeRateProviderError("provider is down")


class WrongPairProvider:
    async def get_rate(self, base, quote):
        return make_rate("USD", "MAD")


class NonRateProvider:
    async def get_rate(self, base, quote):
        return "10.85"


async def test_resolver_wraps_unexpected_provider_failure():
    with pytest.raises(ExchangeRateProviderError) as excinfo:
        await make_resolver(FailingProvider()).resolve("EUR", "MAD")

    assert isinstance(excinfo.value.__cause__, RuntimeError)


async def test_resolver_preserves_explicit_fx_provider_error():
    with pytest.raises(ExchangeRateProviderError, match="provider is down"):
        await make_resolver(RaisingFxProvider()).resolve("EUR", "MAD")


async def test_resolver_rejects_wrong_pair():
    with pytest.raises(InvalidExchangeRateError, match="wrong pair"):
        await make_resolver(WrongPairProvider()).resolve("EUR", "MAD")


async def test_resolver_rejects_non_rate_result():
    with pytest.raises(InvalidExchangeRateError):
        await make_resolver(NonRateProvider()).resolve("EUR", "MAD")


async def test_resolver_rejects_same_currency_pair():
    with pytest.raises(InvalidExchangeRateError, match="must differ"):
        await make_resolver(ManualExchangeRateProvider()).resolve("MAD", "MAD")


async def test_resolver_rejects_naive_clock():
    resolver = make_resolver(
        ManualExchangeRateProvider((make_rate(),)),
        clock=lambda: datetime(2026, 1, 1, 12, 0),
    )

    with pytest.raises(InvalidTimestampError):
        await resolver.resolve("EUR", "MAD")


async def test_resolver_never_inverts_a_rate():
    provider = ManualExchangeRateProvider(
        (make_rate("MAD", "EUR", "0.0921658986175"),)
    )

    with pytest.raises(ExchangeRateUnavailableError):
        await make_resolver(provider).resolve("EUR", "MAD")


async def test_resolver_preserves_decimal_precision():
    rate = make_rate(value="10.1234567890123456789")
    snapshot = await make_resolver(
        ManualExchangeRateProvider((rate,))
    ).resolve("EUR", "MAD")

    assert snapshot.rate == Decimal("10.1234567890123456789")
    assert snapshot.rate.as_tuple() == Decimal("10.1234567890123456789").as_tuple()


async def test_snapshot_is_compatible_with_the_a3_2_calculator():
    snapshot = await make_resolver(
        ManualExchangeRateProvider((make_rate(value="10.8500"),))
    ).resolve("EUR", "MAD")

    calculator = LandedCostCalculator(
        ExchangeRates((snapshot.to_exchange_rate(),))
    )
    result = calculator.calculate(Money(Decimal("100.00"), "EUR"))

    assert result.total == Money(Decimal("1085.00"), "MAD")
    assert result.status.value == "complete"


async def test_resolver_is_deterministic_with_injected_clock():
    resolver = make_resolver(ManualExchangeRateProvider((make_rate(),)))

    assert await resolver.resolve("EUR", "MAD") == await resolver.resolve(
        "EUR", "MAD"
    )
