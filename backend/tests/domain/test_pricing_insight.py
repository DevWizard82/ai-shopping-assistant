import inspect
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest

from app.customs import ImportRegime
from app.domain.landed_cost import CostStatus, EstimateStatus, RuleReference
from app.domain.money import Money
from app.domain.pricing import (
    ComparabilityPolicy,
    ComparabilityStatus,
    ComparisonPolicy,
    DealEvaluationPolicy,
    InsightAbsenceReason,
    InsightStatus,
    InsightWarningCode,
    LandedCostEstimateReference,
    Offer,
    PriceObservation,
    StatisticsPolicy,
    TargetOfferContext,
    build_landed_cost_insight,
    calculate_price_statistics,
    compare_offers,
    evaluate_deal,
)
from app.fx import ExchangeRateSnapshot, FreshnessPolicy

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
USER = UUID("11111111-1111-1111-1111-111111111111")
PRODUCT = UUID("22222222-2222-2222-2222-222222222222")
LISTING = UUID("33333333-3333-3333-3333-333333333333")
RETAILER = UUID("44444444-4444-4444-4444-444444444444")
RULE = RuleReference("test.rule", "1", "https://example.invalid/rule")


def fx():
    return ExchangeRateSnapshot(
        "EUR",
        "MAD",
        Decimal("10.85"),
        source="test",
        observed_at=NOW - timedelta(hours=1),
        captured_at=NOW - timedelta(hours=2),
    )


def offer(price="100.00", currency="MAD", key="target"):
    return Offer(
        offer_key=key,
        product_id=PRODUCT,
        listing_id=LISTING,
        retailer_id=RETAILER,
        price=Money(Decimal(price), currency),
        observed_at=NOW - timedelta(minutes=5),
        source="fixture",
        availability="in_stock",
        condition="new",
    )


def estimate(**kwargs):
    values = {
        "estimate_id": UUID("55555555-5555-5555-5555-555555555555"),
        "owner_id": USER,
        "listing_id": LISTING,
        "product_id": PRODUCT,
        "status": EstimateStatus.COMPLETE,
        "display_currency": "MAD",
        "exact_total": Money(Decimal("1200.00"), "MAD"),
        "total": Money(Decimal("1200.00"), "MAD"),
        "line_statuses": (CostStatus.KNOWN, CostStatus.EXEMPT),
        "customs_status": "resolved",
        "created_at": NOW - timedelta(hours=1),
        "as_of": date(2026, 1, 10),
        "fx_snapshots": (fx(),),
        "rule_references": (RULE,),
        "quantity": 1,
        "destination_country": "MA",
        "import_regime": ImportRegime.PERSONAL,
        "hs_code": "8517.13",
        "country_of_origin": "FR",
    }
    values.update(kwargs)
    return LandedCostEstimateReference(**values)


def target(**kwargs):
    values = {
        "offer": offer(),
        "requester_id": USER,
        "quantity": 1,
        "destination_country": "MA",
        "import_regime": ImportRegime.PERSONAL,
        "hs_code": "8517.13",
        "country_of_origin": "FR",
    }
    values.update(kwargs)
    return TargetOfferContext(**values)


def policy():
    return ComparabilityPolicy(
        as_of=NOW,
        estimate_freshness=FreshnessPolicy(timedelta(hours=2)),
        fx_freshness=FreshnessPolicy(timedelta(hours=2)),
    )


def insight(estimate_value=None, target_value=None):
    return build_landed_cost_insight(
        target_value or target(),
        estimate_value,
        policy(),
    )


def test_complete_comparable_estimate_produces_available_insight():
    estimate_value = estimate(
        exact_total=Money(Decimal("1234.567890123456789"), "MAD"),
        total=Money(Decimal("1234.57"), "MAD"),
    )
    result = insight(
        estimate_value,
        target(offer=offer(price="1200.00")),
    )

    assert result.status is InsightStatus.AVAILABLE
    assert result.absence_reason is None
    assert result.comparability.status is ComparabilityStatus.COMPARABLE
    assert result.estimate_id == estimate_value.estimate_id
    assert result.listing_id == LISTING
    assert result.product_id == PRODUCT
    assert result.estimate_listing_id == LISTING
    assert result.estimate_product_id == PRODUCT
    assert result.listing_price == Money(Decimal("1200.00"), "MAD")
    assert result.exact_total == Money(Decimal("1234.567890123456789"), "MAD")
    assert result.display_total == Money(Decimal("1234.57"), "MAD")
    assert result.exact_total != result.display_total
    assert result.display_currency == "MAD"
    assert result.difference_from_listing_price == Money(
        Decimal("34.567890123456789"), "MAD"
    )
    assert result.fx_snapshots == estimate_value.fx_snapshots
    assert result.rule_references == estimate_value.rule_references
    assert result.estimate_created_at == estimate_value.created_at
    assert result.estimate_as_of == estimate_value.as_of


def test_rejected_comparability_is_unavailable_with_all_reasons():
    estimate_value = estimate(
        status=EstimateStatus.PARTIAL,
        quantity=None,
        destination_country=None,
        hs_code="9999.99",
        line_statuses=(CostStatus.KNOWN, CostStatus.UNKNOWN),
    )
    result = insight(estimate_value)

    assert result.status is InsightStatus.UNAVAILABLE
    assert result.absence_reason is InsightAbsenceReason.COMPARABILITY_REJECTED
    assert result.comparability is not None
    assert len(result.comparability.reasons) >= 4
    assert result.exact_total is None
    assert result.display_total is None
    assert result.difference_from_listing_price is None
    assert result.fx_snapshots == estimate_value.fx_snapshots
    assert result.rule_references == estimate_value.rule_references
    assert any(
        warning.code is InsightWarningCode.COMPARABILITY_REJECTED
        for warning in result.warnings
    )


def test_missing_estimate_is_typed_unavailable():
    result = insight(None)

    assert result.status is InsightStatus.UNAVAILABLE
    assert result.absence_reason is InsightAbsenceReason.ESTIMATE_NOT_PROVIDED
    assert result.comparability is None
    assert result.estimate_id is None
    assert result.exact_total is None
    assert result.display_total is None
    assert result.fx_snapshots == ()
    assert result.rule_references == ()
    assert any(
        warning.code is InsightWarningCode.ESTIMATE_IS_NOT_FINAL_COST
        for warning in result.warnings
    )


@pytest.mark.parametrize(
    "estimate_value",
    [
        estimate(status=EstimateStatus.PARTIAL),
        estimate(status=EstimateStatus.UNAVAILABLE, exact_total=None, total=None),
    ],
)
def test_non_complete_a3_estimates_cannot_be_available(estimate_value):
    result = insight(estimate_value)

    assert result.status is InsightStatus.UNAVAILABLE
    assert result.exact_total is None


def test_listing_currency_stays_distinct_from_mad_total():
    result = insight(
        estimate(),
        target(offer=offer(price="100.00", currency="EUR")),
    )

    assert result.status is InsightStatus.AVAILABLE
    assert result.listing_price == Money(Decimal("100.00"), "EUR")
    assert result.exact_total.currency == "MAD"
    assert result.difference_from_listing_price is None
    assert any(
        warning.code is InsightWarningCode.LISTING_CURRENCY_DIFFERS
        for warning in result.warnings
    )


def test_a4_5_verdict_remains_unchanged():
    price_offers = (offer(price="90.00"), offer(price="100.00", key="competitor"))
    comparison = compare_offers(
        price_offers,
        ComparisonPolicy(
            target_product_id=PRODUCT,
            target_currency="MAD",
            as_of=NOW,
            max_observation_age=timedelta(hours=1),
            allowed_conditions=frozenset({"new"}),
            allowed_availability=frozenset({"in_stock"}),
            fx_freshness=FreshnessPolicy(timedelta(hours=1)),
        ),
    )
    statistics = calculate_price_statistics(
        tuple(
            PriceObservation(
                listing_reference=LISTING,
                observation_key=f"k-{index}",
                amount=Money(Decimal(price), "MAD"),
                observed_at=NOW,
                recorded_at=NOW,
                source_kind="manual",
            )
            for index, price in enumerate(("80", "90", "100", "110", "120"))
        ),
        StatisticsPolicy(as_of=NOW),
    )
    deal_policy = DealEvaluationPolicy(as_of=NOW)

    before = evaluate_deal(
        price_offers[0],
        statistics=statistics,
        comparison=comparison,
        policy=deal_policy,
    )
    insight(estimate())
    after = evaluate_deal(
        price_offers[0],
        statistics=statistics,
        comparison=comparison,
        policy=deal_policy,
    )

    assert before == after
    assert before.verdict.value == "good_value"


def test_insight_is_deterministic_and_immutable():
    first = insight(estimate())
    second = insight(estimate())

    assert first == second
    with pytest.raises(FrozenInstanceError):
        first.status = InsightStatus.UNAVAILABLE


def test_builder_has_no_database_or_provider_parameters():
    parameters = set(inspect.signature(build_landed_cost_insight).parameters)

    assert parameters == {"target", "estimate", "policy"}


def test_contract_rejects_inconsistent_payloads():
    available = insight(estimate())
    with pytest.raises(ValueError, match="exact and display totals"):
        replace(available, exact_total=None)

    missing = insight(None)
    with pytest.raises(ValueError):
        replace(missing, exact_total=Money(Decimal(1), "MAD"))

    rejected = insight(estimate(status=EstimateStatus.PARTIAL))
    with pytest.raises(ValueError):
        replace(rejected, comparability=None)
