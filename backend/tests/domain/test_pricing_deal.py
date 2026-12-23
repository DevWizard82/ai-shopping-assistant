from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, Decimal, localcontext
from uuid import UUID

import pytest

from app.domain.money import Money
from app.domain.pricing import (
    ComparisonPolicy,
    DealEvaluationPolicy,
    DealVerdict,
    DealWarningCode,
    Offer,
    PriceObservation,
    StatisticsPolicy,
    calculate_price_statistics,
    compare_offers,
    evaluate_deal,
)
from app.fx import ExchangeRateSnapshot, FreshnessPolicy

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
PRODUCT = UUID("11111111-1111-1111-1111-111111111111")
OTHER_PRODUCT = UUID("22222222-2222-2222-2222-222222222222")
LISTING = UUID("33333333-3333-3333-3333-333333333333")
RETAILER = UUID("44444444-4444-4444-4444-444444444444")


def observation(price, index=0, *, at=NOW):
    return PriceObservation(
        listing_reference=LISTING,
        observation_key=f"key-{index}-{price}",
        amount=Money(Decimal(price), "MAD"),
        observed_at=at,
        recorded_at=at,
        source_kind="manual",
    )


def statistics(prices, *, max_age=None, at=NOW):
    policy = StatisticsPolicy(as_of=NOW, max_age=max_age)
    return calculate_price_statistics(
        tuple(
            observation(price, index, at=at)
            for index, price in enumerate(prices)
        ),
        policy,
    )


def offer(
    key,
    price,
    *,
    product=PRODUCT,
    condition="new",
    availability="in_stock",
    observed_at=NOW - timedelta(minutes=5),
    fx_snapshot=None,
):
    return Offer(
        offer_key=key,
        product_id=product,
        listing_id=UUID(int=sum(ord(char) for char in key) + 1),
        retailer_id=RETAILER,
        price=Money(Decimal(price), "MAD"),
        observed_at=observed_at,
        source="fixture",
        availability=availability,
        condition=condition,
        fx_snapshot=fx_snapshot,
    )


def comparison(target, competitors, *, approved=frozenset()):
    policy = ComparisonPolicy(
        target_product_id=target.product_id,
        target_currency="MAD",
        as_of=NOW,
        max_observation_age=timedelta(hours=1),
        allowed_conditions=frozenset({"new"}),
        allowed_availability=frozenset({"in_stock"}),
        fx_freshness=FreshnessPolicy(timedelta(hours=1)),
        approved_equivalent_product_ids=approved,
    )
    return compare_offers((target, *competitors), policy)


def deal_policy(**kwargs):
    return DealEvaluationPolicy(as_of=NOW, **kwargs)


def test_historical_only_evaluation():
    target = offer("target", "80")
    evaluation = evaluate_deal(
        target,
        statistics=statistics(("80", "90", "100", "110", "120")),
        policy=deal_policy(),
    )

    assert evaluation.verdict is DealVerdict.EXCELLENT_VALUE
    assert evaluation.evidence.historical.available is True
    assert evaluation.evidence.historical.benchmark == Money(Decimal("100.00"), "MAD")
    assert evaluation.evidence.historical.discount_vs_median == Decimal("0.200000")
    assert evaluation.evidence.market.available is False
    assert (
        DealWarningCode.MARKET_UNAVAILABLE
        in {warning.code for warning in evaluation.evidence.warnings}
    )


def test_market_only_evaluation():
    target = offer("target", "80")
    evaluation = evaluate_deal(
        target,
        comparison=comparison(target, (offer("a", "100"), offer("b", "120"))),
        policy=deal_policy(),
    )

    assert evaluation.verdict is DealVerdict.EXCELLENT_VALUE
    assert evaluation.evidence.market.available is True
    assert evaluation.evidence.market.cheapest == Money(Decimal(100), "MAD")
    assert evaluation.evidence.market.median == Money(Decimal(110), "MAD")
    assert evaluation.evidence.market.offer_count == 2
    assert evaluation.evidence.historical.available is False


def test_benchmarks_agree():
    target = offer("target", "90")
    evaluation = evaluate_deal(
        target,
        statistics=statistics(("80", "90", "100", "110", "120")),
        comparison=comparison(target, (offer("a", "100"),)),
        policy=deal_policy(),
    )

    assert evaluation.verdict is DealVerdict.GOOD_VALUE
    assert evaluation.evidence.historical.verdict is DealVerdict.GOOD_VALUE
    assert evaluation.evidence.market.verdict is DealVerdict.GOOD_VALUE
    assert (
        DealWarningCode.BENCHMARKS_DISAGREE
        not in {warning.code for warning in evaluation.evidence.warnings}
    )


def test_benchmarks_disagree_and_conservative_verdict_is_reported():
    target = offer("target", "90")
    evaluation = evaluate_deal(
        target,
        statistics=statistics(("80", "90", "100", "110", "120")),
        comparison=comparison(target, (offer("a", "80"),)),
        policy=deal_policy(),
    )

    assert evaluation.evidence.historical.verdict is DealVerdict.GOOD_VALUE
    assert evaluation.evidence.market.verdict is DealVerdict.OVERPRICED
    assert evaluation.verdict is DealVerdict.OVERPRICED
    assert (
        DealWarningCode.BENCHMARKS_DISAGREE
        in {warning.code for warning in evaluation.evidence.warnings}
    )


def test_insufficient_history_is_reported():
    target = offer("target", "90")
    evaluation = evaluate_deal(
        target,
        statistics=statistics(("100",)),
        policy=deal_policy(),
    )

    assert evaluation.verdict is DealVerdict.INSUFFICIENT_EVIDENCE
    assert evaluation.evidence.historical.available is False
    assert "confidence" in evaluation.evidence.historical.reason


def test_insufficient_market_offers_is_reported():
    target = offer("target", "90")
    evaluation = evaluate_deal(
        target,
        comparison=comparison(target, ()),
        policy=deal_policy(),
    )

    assert evaluation.evidence.market.available is False
    assert "below policy minimum" in evaluation.evidence.market.reason


def test_stale_history_is_rejected_by_default():
    target = offer("target", "90")
    stats = statistics(
        ("80", "90", "100", "110", "120"),
        max_age=timedelta(minutes=1),
        at=NOW - timedelta(hours=1),
    )
    evaluation = evaluate_deal(target, statistics=stats, policy=deal_policy())

    assert stats.is_stale is True
    assert evaluation.evidence.historical.available is False
    assert evaluation.evidence.historical.reason == "historical benchmark is stale"

    allowed = evaluate_deal(
        target,
        statistics=stats,
        policy=deal_policy(allow_stale_history=True),
    )
    assert allowed.evidence.historical.available is True
    assert (
        DealWarningCode.HISTORICAL_STALE
        in {warning.code for warning in allowed.evidence.warnings}
    )


def test_mixed_history_currency_is_not_converted():
    target = offer("target", "90")
    eur_observation = PriceObservation(
        listing_reference=LISTING,
        observation_key="eur",
        amount=Money(Decimal(10), "EUR"),
        observed_at=NOW,
        recorded_at=NOW,
        source_kind="manual",
    )
    stats = calculate_price_statistics(
        (eur_observation,), StatisticsPolicy(as_of=NOW)
    )
    evaluation = evaluate_deal(target, statistics=stats, policy=deal_policy())

    assert evaluation.evidence.historical.available is False
    assert "currency" in evaluation.evidence.historical.reason


def test_different_variant_and_excluded_offer_do_not_enter_market_benchmark():
    target = offer("target", "90")
    variant = offer("variant", "50", product=OTHER_PRODUCT)
    used = offer("used", "40", condition="used")
    market = comparison(target, (variant, used))

    evaluation = evaluate_deal(target, comparison=market, policy=deal_policy())

    assert evaluation.evidence.market.available is False
    assert evaluation.evidence.market.offer_count == 0


def test_zero_historical_mean_is_not_used():
    target = offer("target", "10")
    evaluation = evaluate_deal(
        target,
        statistics=statistics(("0", "0")),
        policy=deal_policy(),
    )

    assert evaluation.evidence.historical.available is False
    assert "median is missing or zero" in evaluation.evidence.historical.reason


@pytest.mark.parametrize(
    ("price", "expected"),
    [
        ("80", DealVerdict.EXCELLENT_VALUE),
        ("90", DealVerdict.GOOD_VALUE),
        ("105", DealVerdict.FAIR_VALUE),
        ("105.01", DealVerdict.OVERPRICED),
    ],
)
def test_threshold_boundaries(price, expected):
    target = offer("target", price)
    evaluation = evaluate_deal(
        target,
        statistics=statistics(("80", "90", "100", "110", "120")),
        policy=deal_policy(),
    )

    assert evaluation.verdict is expected


def test_fx_snapshot_provenance_is_preserved_in_market_evidence():
    eur = ExchangeRateSnapshot(
        "EUR",
        "MAD",
        Decimal("10.85"),
        source="ecb-test",
        observed_at=NOW - timedelta(minutes=5),
        captured_at=NOW,
    )
    target = Offer(
        offer_key="target",
        product_id=PRODUCT,
        listing_id=UUID(int=1),
        retailer_id=RETAILER,
        price=Money(Decimal(10), "EUR"),
        observed_at=NOW - timedelta(minutes=5),
        source="fixture",
        availability="in_stock",
        condition="new",
        fx_snapshot=eur,
    )
    competitor = Offer(
        offer_key="competitor",
        product_id=PRODUCT,
        listing_id=UUID(int=2),
        retailer_id=RETAILER,
        price=Money(Decimal(120), "MAD"),
        observed_at=NOW - timedelta(minutes=5),
        source="fixture",
        availability="in_stock",
        condition="new",
    )
    market = comparison(target, (competitor,))
    evaluation = evaluate_deal(target, comparison=market, policy=deal_policy())

    assert evaluation.evidence.market.fx_snapshots == (eur,)


def test_large_and_small_values_stay_exact():
    target = offer("target", "0.00000001")
    stats = statistics(
        (
            "1000000000000000000000000000000",
            "0.00000002",
            "0.00000003",
            "1000000000000000000000000000000",
            "0.00000004",
        )
    )
    evaluation = evaluate_deal(target, statistics=stats, policy=deal_policy())

    assert evaluation.verdict is DealVerdict.EXCELLENT_VALUE
    assert evaluation.evidence.historical.discount_vs_median == Decimal("0.750000")


def test_hostile_decimal_context_does_not_change_evaluation():
    target = offer("target", "90")
    with localcontext() as hostile:
        hostile.prec = 3
        hostile.rounding = ROUND_DOWN
        evaluation = evaluate_deal(
            target,
            statistics=statistics(("80", "90", "100", "110", "120")),
            comparison=comparison(target, (offer("a", "100"),)),
            policy=deal_policy(),
        )
        assert evaluation.verdict is DealVerdict.GOOD_VALUE
        assert hostile.prec == 3


def test_evaluation_is_deterministic():
    target = offer("target", "90")
    stats = statistics(("80", "90", "100", "110", "120"))
    market = comparison(target, (offer("a", "100"),))
    first = evaluate_deal(target, statistics=stats, comparison=market, policy=deal_policy())
    second = evaluate_deal(
        target, statistics=stats, comparison=market, policy=deal_policy()
    )

    assert first == second


def test_policy_validation():
    with pytest.raises(ValueError):
        DealEvaluationPolicy(as_of=datetime(2026, 1, 1))
    with pytest.raises(ValueError):
        deal_policy(excellent_threshold=Decimal("0.05"), good_threshold=Decimal("0.10"))
    with pytest.raises(ValueError):
        deal_policy(min_market_offers=0)
    with pytest.raises(ValueError):
        deal_policy(percentage_scale=-1)
    with pytest.raises(TypeError):
        deal_policy(minimum_history_confidence="limited_data")
