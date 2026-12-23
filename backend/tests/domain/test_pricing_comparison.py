from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, Decimal, localcontext
from uuid import UUID

import pytest

from app.domain.money import Money
from app.domain.pricing import (
    ComparisonPolicy,
    Offer,
    OfferExclusionReason,
    compare_offers,
)
from app.fx import ExchangeRateSnapshot, FreshnessPolicy, TimestampPolicy

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
PRODUCT = UUID("11111111-1111-1111-1111-111111111111")
OTHER_PRODUCT = UUID("22222222-2222-2222-2222-222222222222")
LISTING = UUID("33333333-3333-3333-3333-333333333333")
RETAILER = UUID("44444444-4444-4444-4444-444444444444")


def fx(
    base="EUR",
    quote="MAD",
    rate="10.85",
    observed_at=NOW - timedelta(minutes=5),
):
    return ExchangeRateSnapshot(
        base,
        quote,
        Decimal(rate),
        source="test",
        observed_at=observed_at,
        captured_at=NOW,
    )


def offer(
    key,
    price,
    currency="MAD",
    *,
    product=PRODUCT,
    condition="new",
    availability="in_stock",
    observed_at=NOW - timedelta(minutes=10),
    fx_snapshot=None,
    listing=LISTING,
    retailer=RETAILER,
):
    return Offer(
        offer_key=key,
        product_id=product,
        listing_id=listing,
        retailer_id=retailer,
        price=Money(Decimal(price), currency),
        observed_at=observed_at,
        source="fixture",
        availability=availability,
        condition=condition,
        fx_snapshot=fx_snapshot,
    )


def policy(**kwargs):
    values = {
        "target_product_id": PRODUCT,
        "target_currency": "MAD",
        "as_of": NOW,
        "max_observation_age": timedelta(hours=1),
        "allowed_conditions": frozenset({"new"}),
        "allowed_availability": frozenset({"in_stock"}),
        "fx_freshness": FreshnessPolicy(timedelta(hours=1)),
    }
    values.update(kwargs)
    return ComparisonPolicy(**values)


def test_same_currency_comparison_needs_no_fx():
    result = compare_offers(
        (offer("a", "20.00"), offer("b", "10.00")),
        policy(),
    )

    assert [item.offer.offer_key for item in result.comparable] == ["b", "a"]
    assert [item.rank for item in result.comparable] == [1, 2]
    assert all(item.fx_snapshot is None for item in result.comparable)
    assert result.has_comparable is True


def test_different_currencies_use_directed_rates_and_preserve_snapshots():
    eur_snapshot = fx("EUR", "MAD", "10.85")
    usd_snapshot = fx("USD", "MAD", "9.20")
    result = compare_offers(
        (
            offer("eur", "10.00", "EUR", fx_snapshot=eur_snapshot),
            offer("usd", "5.00", "USD", fx_snapshot=usd_snapshot),
            offer("mad", "50.00"),
        ),
        policy(),
    )

    assert [item.offer.offer_key for item in result.comparable] == [
        "usd",
        "mad",
        "eur",
    ]
    assert result.comparable[0].exact_comparison_price == Money(Decimal("46.0000"), "MAD")
    assert result.comparable[2].fx_snapshot == eur_snapshot
    assert result.comparable[0].fx_snapshot == usd_snapshot


def test_missing_fx_excludes_offer():
    result = compare_offers(
        (offer("eur", "10.00", "EUR"), offer("mad", "50.00")),
        policy(),
    )

    assert [item.offer.offer_key for item in result.comparable] == ["mad"]
    assert result.excluded[0].reason is OfferExclusionReason.FX_MISSING


def test_wrong_pair_fx_is_rejected_not_inverted():
    result = compare_offers(
        (offer("eur", "10.00", "EUR", fx_snapshot=fx("MAD", "EUR", "0.092")),),
        policy(),
    )

    assert result.comparable == ()
    assert result.excluded[0].reason is OfferExclusionReason.FX_WRONG_PAIR
    assert "EUR->MAD" in result.excluded[0].detail


def test_stale_fx_is_rejected():
    result = compare_offers(
        (
            offer(
                "eur",
                "10.00",
                "EUR",
                fx_snapshot=fx(observed_at=NOW - timedelta(hours=2)),
            ),
        ),
        policy(),
    )

    assert result.excluded[0].reason is OfferExclusionReason.FX_STALE


def test_missing_and_future_fx_timestamps_follow_policy():
    missing = offer(
        "eur",
        "10.00",
        "EUR",
        fx_snapshot=fx(observed_at=None),
    )
    result = compare_offers((missing,), policy())
    assert result.excluded[0].reason is OfferExclusionReason.FX_TIMESTAMP_MISSING

    accepted = compare_offers(
        (missing,),
        policy(
            fx_freshness=FreshnessPolicy(
                timedelta(hours=1),
                on_missing_timestamp=TimestampPolicy.ACCEPT,
            )
        ),
    )
    assert accepted.comparable

    future = offer(
        "eur2",
        "10.00",
        "EUR",
        fx_snapshot=fx(observed_at=NOW + timedelta(hours=1)),
    )
    future_result = compare_offers((future,), policy())
    assert future_result.excluded[0].reason is OfferExclusionReason.FX_TIMESTAMP_FUTURE


def test_different_product_variant_is_excluded_unless_approved():
    variant = offer("variant", "10.00", product=OTHER_PRODUCT)

    excluded = compare_offers((variant,), policy())
    approved = compare_offers(
        (variant,),
        policy(approved_equivalent_product_ids=frozenset({OTHER_PRODUCT})),
    )

    assert excluded.excluded[0].reason is OfferExclusionReason.DIFFERENT_PRODUCT
    assert approved.comparable[0].offer.offer_key == "variant"


def test_used_condition_and_unavailable_offers_are_excluded():
    result = compare_offers(
        (
            offer("used", "10.00", condition="used"),
            offer("oos", "10.00", availability="out_of_stock"),
            offer("unknown", "10.00", availability="unknown"),
        ),
        policy(),
    )

    reasons = {item.offer_key: item.reason for item in result.excluded}
    assert reasons == {
        "used": OfferExclusionReason.CONDITION_NOT_ALLOWED,
        "oos": OfferExclusionReason.AVAILABILITY_NOT_ALLOWED,
        "unknown": OfferExclusionReason.AVAILABILITY_NOT_ALLOWED,
    }


def test_stale_and_future_observations_are_excluded():
    result = compare_offers(
        (
            offer("stale", "10.00", observed_at=NOW - timedelta(hours=2)),
            offer("future", "10.00", observed_at=NOW + timedelta(minutes=1)),
        ),
        policy(),
    )

    reasons = {item.offer_key: item.reason for item in result.excluded}
    assert reasons == {
        "stale": OfferExclusionReason.STALE_OBSERVATION,
        "future": OfferExclusionReason.FUTURE_OBSERVATION,
    }


def test_ranking_tie_breaks_by_freshness_then_identity():
    older = offer(
        "older",
        "10.00",
        observed_at=NOW - timedelta(minutes=20),
        listing=UUID(int=2),
    )
    newer = offer(
        "newer",
        "10.00",
        observed_at=NOW - timedelta(minutes=5),
        listing=UUID(int=1),
    )

    result = compare_offers((older, newer), policy())

    assert [item.offer.offer_key for item in result.comparable] == ["newer", "older"]


def test_equal_price_and_time_tie_breaks_by_listing_id():
    second = offer("second", "10.00", listing=UUID(int=2))
    first = offer("first", "10.00", listing=UUID(int=1))

    result = compare_offers((second, first), policy())

    assert [item.offer.offer_key for item in result.comparable] == ["first", "second"]


def test_exact_decimal_is_preserved_before_display_rounding():
    result = compare_offers(
        (offer("eur", "10.005", "EUR", fx_snapshot=fx(rate="10.85")),),
        policy(),
    )

    item = result.comparable[0]
    assert item.offer.price == Money(Decimal("10.005"), "EUR")
    assert item.exact_comparison_price == Money(Decimal("108.55425"), "MAD")
    assert item.comparison_price == Money(Decimal("108.55"), "MAD")


def test_large_and_small_amounts_are_ranked_exactly():
    result = compare_offers(
        (
            offer("large", "1000000000000000000000000000000"),
            offer("small", "0.00000001"),
        ),
        policy(),
    )

    assert [item.offer.offer_key for item in result.comparable] == ["small", "large"]
    assert result.comparable[1].exact_comparison_price.amount == Decimal(1000000000000000000000000000000)


def test_hostile_decimal_context_does_not_change_result():
    with localcontext() as hostile:
        hostile.prec = 3
        hostile.rounding = ROUND_DOWN
        result = compare_offers(
            (offer("eur", "10.00", "EUR", fx_snapshot=fx()),),
            policy(),
        )
        assert result.comparable[0].comparison_price == Money(Decimal("108.50"), "MAD")
        assert hostile.prec == 3


def test_empty_and_partially_comparable_sets():
    empty = compare_offers((), policy())
    assert empty.comparable == ()
    assert empty.excluded == ()
    assert empty.has_comparable is False

    partial = compare_offers(
        (offer("good", "10.00"), offer("used", "5.00", condition="used")),
        policy(),
    )
    assert len(partial.comparable) == 1
    assert len(partial.excluded) == 1


def test_duplicate_offer_keys_are_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        compare_offers((offer("same", "1"), offer("same", "2")), policy())


def test_offer_rejects_negative_price():
    with pytest.raises(ValueError, match="negative"):
        offer("negative", "-1")


def test_policy_validation():
    with pytest.raises(ValueError):
        policy(as_of=datetime(2026, 1, 1))
    with pytest.raises(ValueError):
        policy(max_observation_age=timedelta(0))
    with pytest.raises(TypeError):
        policy(allowed_conditions={"new"})
    with pytest.raises(ValueError):
        policy(comparison_scale=-1)
