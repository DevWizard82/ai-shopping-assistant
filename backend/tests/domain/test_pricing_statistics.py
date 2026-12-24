from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, Decimal, localcontext
from uuid import UUID

import pytest

from app.domain.money import Money
from app.domain.pricing import (
    Confidence,
    MixedCurrencyError,
    PriceObservation,
    StatisticsPolicy,
    calculate_price_statistics,
)

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
LISTING = UUID("11111111-1111-1111-1111-111111111111")


def observation(
    price: str,
    *,
    at=NOW,
    key=None,
    currency="MAD",
    source="manual",
):
    return PriceObservation(
        listing_reference=LISTING,
        observation_key=key or f"{price}-{at.isoformat()}-{source}",
        amount=Money(Decimal(price), currency),
        observed_at=at,
        recorded_at=at,
        source_kind=source,
    )


def policy(**kwargs):
    return StatisticsPolicy(as_of=NOW, **kwargs)


def test_empty_history_is_insufficient():
    result = calculate_price_statistics((), policy())

    assert result.currency is None
    assert result.raw_observation_count == 0
    assert result.eligible_observation_count == 0
    assert result.confidence is Confidence.INSUFFICIENT_DATA
    assert result.minimum is None
    assert result.mean is None
    assert result.latest is None
    assert result.standard_deviation is None


def test_one_observation_is_insufficient_but_keeps_facts():
    result = calculate_price_statistics((observation("10.00"),), policy())

    assert result.confidence is Confidence.INSUFFICIENT_DATA
    assert result.currency == "MAD"
    assert result.minimum == result.maximum == result.latest == Money(Decimal("10.00"), "MAD")
    assert result.mean == Money(Decimal("10.00000000"), "MAD")
    assert result.median == Money(Decimal("10.00000000"), "MAD")
    assert result.price_range == Money(Decimal("0.00"), "MAD")
    assert result.standard_deviation is None
    assert result.percentage_difference_from_mean is None


def test_two_observations_are_limited_and_have_population_sd():
    result = calculate_price_statistics(
        (observation("10"), observation("20")), policy()
    )

    assert result.confidence is Confidence.LIMITED_DATA
    assert result.mean == Money(Decimal("15.00000000"), "MAD")
    assert result.standard_deviation == Money(Decimal("5.00000000"), "MAD")
    assert result.percentage_difference_from_mean == Decimal("33.3333")


def test_five_observations_are_sufficient():
    result = calculate_price_statistics(
        tuple(observation(str(value)) for value in (10, 11, 12, 13, 14)),
        policy(),
    )

    assert result.confidence is Confidence.SUFFICIENT_DATA
    assert result.eligible_observation_count == 5


def test_thresholds_are_configurable():
    observations = tuple(observation(str(value)) for value in (10, 11, 12))

    assert (
        calculate_price_statistics(
            observations, policy(min_limited=4, min_sufficient=5)
        ).confidence
        is Confidence.INSUFFICIENT_DATA
    )
    assert (
        calculate_price_statistics(
            observations, policy(min_limited=3, min_sufficient=4)
        ).confidence
        is Confidence.LIMITED_DATA
    )
    assert (
        calculate_price_statistics(
            observations, policy(min_limited=2, min_sufficient=3)
        ).confidence
        is Confidence.SUFFICIENT_DATA
    )


def test_min_max_mean_and_median_are_exact():
    result = calculate_price_statistics(
        (
            observation("10.02"),
            observation("10.00"),
            observation("10.01"),
        ),
        policy(),
    )

    assert result.minimum == Money(Decimal("10.00"), "MAD")
    assert result.maximum == Money(Decimal("10.02"), "MAD")
    assert result.mean == Money(Decimal("10.01000000"), "MAD")
    assert result.median == Money(Decimal("10.01000000"), "MAD")
    assert result.price_range == Money(Decimal("0.02"), "MAD")


def test_median_is_independent_of_input_order():
    odd = calculate_price_statistics(
        (observation("30"), observation("10"), observation("20")), policy()
    )
    even = calculate_price_statistics(
        (
            observation("40"),
            observation("10"),
            observation("30"),
            observation("20"),
        ),
        policy(),
    )

    assert odd.median == Money(Decimal("20.00000000"), "MAD")
    assert even.median == Money(Decimal("25.00000000"), "MAD")


def test_even_median_and_mean_keep_extra_decimal():
    result = calculate_price_statistics(
        (observation("10.00"), observation("10.01")), policy()
    )

    assert result.median == Money(Decimal("10.00500000"), "MAD")
    assert result.mean == Money(Decimal("10.00500000"), "MAD")


def test_zero_mean_makes_percentage_undefined():
    result = calculate_price_statistics(
        (observation("0"), observation("0")), policy()
    )

    assert result.mean == Money(Decimal("0.00000000"), "MAD")
    assert result.percentage_difference_from_mean is None


def test_mixed_currencies_are_rejected():
    with pytest.raises(MixedCurrencyError, match="EUR, MAD"):
        calculate_price_statistics(
            (observation("10", currency="MAD"), observation("10", currency="EUR")),
            policy(),
        )


def test_legacy_duplicate_keys_do_not_inflate_the_sample():
    base = "a" * 64
    result = calculate_price_statistics(
        (
            observation("10", key=base, source="legacy"),
            observation("10", key=f"{base}:legacy:22222222-2222-2222-2222-222222222222", source="legacy"),
        ),
        policy(),
    )

    assert result.raw_observation_count == 2
    assert result.eligible_observation_count == 1
    assert result.excluded.duplicate == 1
    assert result.confidence is Confidence.INSUFFICIENT_DATA


def test_legacy_observations_can_be_excluded_by_policy():
    result = calculate_price_statistics(
        (observation("10", source="legacy"), observation("20", source="manual")),
        policy(include_legacy=False),
    )

    assert result.eligible_observation_count == 1
    assert result.excluded.legacy == 1


def test_window_is_inclusive_start_exclusive_end_and_as_of_bound():
    observations = (
        observation("9", at=datetime(2026, 1, 10, 9, tzinfo=UTC)),
        observation("10", at=datetime(2026, 1, 10, 10, tzinfo=UTC)),
        observation("11", at=datetime(2026, 1, 10, 11, tzinfo=UTC)),
        observation("12", at=datetime(2026, 1, 10, 12, tzinfo=UTC)),
        observation("13", at=datetime(2026, 1, 10, 13, tzinfo=UTC)),
    )
    result = calculate_price_statistics(
        observations,
        policy(
            window_from=datetime(2026, 1, 10, 10, tzinfo=UTC),
            window_to=datetime(2026, 1, 10, 12, tzinfo=UTC),
        ),
    )

    assert result.eligible_observation_count == 2
    assert result.excluded.before_window == 1
    assert result.excluded.at_or_after_window == 1
    assert result.excluded.future == 1


def test_timestamps_must_be_timezone_aware():
    with pytest.raises(ValueError, match="timezone-aware"):
        PriceObservation(
            LISTING,
            "key",
            Money(Decimal(1), "MAD"),
            datetime(2026, 1, 1),
            datetime(2026, 1, 1),
            "manual",
        )
    with pytest.raises(ValueError, match="timezone-aware"):
        StatisticsPolicy(as_of=datetime(2026, 1, 1))


def test_freshness_is_explicit_and_configurable():
    observations = (
        observation("10", at=NOW - timedelta(hours=1)),
        observation("20", at=NOW - timedelta(minutes=30)),
    )

    assert calculate_price_statistics(observations, policy()).is_stale is False
    assert (
        calculate_price_statistics(
            observations, policy(max_age=timedelta(minutes=15))
        ).is_stale
        is True
    )
    assert (
        calculate_price_statistics(
            observations, policy(max_age=timedelta(hours=1))
        ).is_stale
        is False
    )
    assert calculate_price_statistics(observations, policy()).latest_age == timedelta(
        minutes=30
    )


def test_out_of_order_input_uses_observed_time_for_latest():
    result = calculate_price_statistics(
        (
            observation("30", at=NOW - timedelta(minutes=10)),
            observation("10", at=NOW - timedelta(hours=1)),
            observation("20", at=NOW - timedelta(minutes=30)),
        ),
        policy(),
    )

    assert result.latest == Money(Decimal(30), "MAD")
    assert result.latest_observed_at == NOW - timedelta(minutes=10)


def test_identical_prices_have_zero_volatility():
    result = calculate_price_statistics(
        (
            observation("10", key="a"),
            observation("10", key="b"),
            observation("10", key="c"),
        ),
        policy(),
    )

    assert result.standard_deviation == Money(Decimal("0.00000000"), "MAD")


def test_population_standard_deviation_rounding_is_explicit():
    result = calculate_price_statistics(
        (observation("10"), observation("20"), observation("30")), policy()
    )

    assert result.mean == Money(Decimal("20.00000000"), "MAD")
    assert result.standard_deviation == Money(Decimal("8.16496581"), "MAD")


def test_calculation_is_exact_under_hostile_decimal_context():
    with localcontext() as hostile:
        hostile.prec = 3
        hostile.rounding = ROUND_DOWN
        result = calculate_price_statistics(
            (observation("10"), observation("20"), observation("30")), policy()
        )
        assert result.mean == Money(Decimal("20.00000000"), "MAD")
        assert result.standard_deviation == Money(Decimal("8.16496581"), "MAD")
        assert result.percentage_difference_from_mean == Decimal("50.0000")
        assert hostile.prec == 3


def test_results_are_deterministic_for_shuffled_input():
    observations = (observation("10"), observation("20"), observation("30"))

    assert calculate_price_statistics(
        observations, policy()
    ) == calculate_price_statistics(tuple(reversed(observations)), policy())


def test_negative_observation_is_rejected():
    with pytest.raises(ValueError, match="negative"):
        observation("-1")


def test_policy_validation():
    with pytest.raises(ValueError):
        policy(min_limited=1)
    with pytest.raises(ValueError):
        policy(min_limited=4, min_sufficient=3)
    with pytest.raises(ValueError):
        policy(
            window_from=datetime(2026, 1, 2, tzinfo=UTC),
            window_to=datetime(2026, 1, 1, tzinfo=UTC),
        )
    with pytest.raises(ValueError):
        policy(result_scale=-1)
    with pytest.raises(ValueError):
        policy(max_age=timedelta(0))
