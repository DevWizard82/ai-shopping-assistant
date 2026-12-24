from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_DOWN, Decimal, localcontext
from uuid import UUID

import pytest

from app.customs import ImportRegime
from app.domain.landed_cost import CostStatus, EstimateStatus
from app.domain.money import Money
from app.domain.pricing import (
    ComparabilityPolicy,
    ComparabilityReason,
    ComparabilityStatus,
    EstimateComparability,
    LandedCostEstimateReference,
    Offer,
    TargetOfferContext,
    assess_estimate_comparability,
)
from app.fx import ExchangeRateSnapshot, FreshnessPolicy

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
USER = UUID("11111111-1111-1111-1111-111111111111")
OTHER_USER = UUID("99999999-9999-9999-9999-999999999999")
PRODUCT = UUID("22222222-2222-2222-2222-222222222222")
LISTING = UUID("33333333-3333-3333-3333-333333333333")
RETAILER = UUID("44444444-4444-4444-4444-444444444444")


def fx(observed_at=NOW - timedelta(hours=1)):
    return ExchangeRateSnapshot(
        "EUR",
        "MAD",
        Decimal("10.85"),
        source="test",
        observed_at=observed_at,
        captured_at=NOW - timedelta(hours=2),
    )


def offer():
    return Offer(
        offer_key="target",
        product_id=PRODUCT,
        listing_id=LISTING,
        retailer_id=RETAILER,
        price=Money(Decimal("100.00"), "MAD"),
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
        "line_statuses": (
            CostStatus.KNOWN,
            CostStatus.EXEMPT,
            CostStatus.NOT_APPLICABLE,
        ),
        "customs_status": "resolved",
        "created_at": NOW - timedelta(hours=1),
        "as_of": date(2026, 1, 10),
        "fx_snapshots": (fx(),),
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


def policy(**kwargs):
    values = {
        "as_of": NOW,
        "estimate_freshness": FreshnessPolicy(timedelta(hours=2)),
        "fx_freshness": FreshnessPolicy(timedelta(hours=2)),
    }
    values.update(kwargs)
    return ComparabilityPolicy(**values)


def assess(estimate_value=None, target_value=None, policy_value=None):
    return assess_estimate_comparability(
        estimate_value or estimate(),
        target_value or target(),
        policy_value or policy(),
    )


def test_complete_matching_estimate_is_comparable():
    result = assess()

    assert result.status is ComparabilityStatus.COMPARABLE
    assert result.reasons == ()
    assert result.owner_matches is True
    assert result.listing_matches is True
    assert result.product_matches is True
    assert result.quantity_comparable is True
    assert result.destination_comparable is True
    assert result.import_regime_comparable is True
    assert result.hs_code_comparable is True
    assert result.origin_comparable is True
    assert result.currency_supported is True
    assert result.estimate_complete is True
    assert result.estimate_fresh is True
    assert result.fx_fresh is True


def test_partial_and_unavailable_estimates_are_rejected():
    partial = assess(estimate_value=estimate(status=EstimateStatus.PARTIAL))
    unavailable = assess(
        estimate_value=estimate(
            status=EstimateStatus.UNAVAILABLE,
            exact_total=None,
            total=None,
        )
    )

    assert ComparabilityReason.ESTIMATE_NOT_COMPLETE in partial.reasons
    assert ComparabilityReason.ESTIMATE_NOT_COMPLETE in unavailable.reasons
    assert ComparabilityReason.TOTAL_MISSING in unavailable.reasons


def test_unknown_and_estimated_lines_are_rejected():
    unknown = assess(
        estimate_value=estimate(line_statuses=(CostStatus.KNOWN, CostStatus.UNKNOWN))
    )
    estimated = assess(
        estimate_value=estimate(
            line_statuses=(CostStatus.KNOWN, CostStatus.ESTIMATED)
        )
    )

    assert ComparabilityReason.UNKNOWN_LINE in unknown.reasons
    assert ComparabilityReason.ESTIMATED_LINE in estimated.reasons


def test_exempt_and_not_applicable_lines_are_resolved_outcomes():
    result = assess(
        estimate_value=estimate(
            line_statuses=(
                CostStatus.KNOWN,
                CostStatus.EXEMPT,
                CostStatus.NOT_APPLICABLE,
            )
        )
    )

    assert result.status is ComparabilityStatus.COMPARABLE


def test_missing_quantity_is_unknown_not_inferred_from_listing():
    result = assess(estimate_value=estimate(quantity=None))

    assert result.quantity_comparable is None
    assert ComparabilityReason.QUANTITY_MISSING in result.reasons


def test_quantity_can_be_optional_when_policy_says_so():
    result = assess(
        estimate_value=estimate(quantity=None),
        policy_value=policy(require_quantity=False),
    )

    assert result.quantity_comparable is None
    assert ComparabilityReason.QUANTITY_MISSING not in result.reasons
    assert result.status is ComparabilityStatus.COMPARABLE


def test_missing_destination_is_rejected_when_required():
    result = assess(estimate_value=estimate(destination_country=None))

    assert result.destination_comparable is None
    assert ComparabilityReason.DESTINATION_MISSING in result.reasons


def test_quantity_and_destination_mismatches_are_rejected():
    result = assess(
        estimate_value=estimate(quantity=2, destination_country="FR")
    )

    assert result.quantity_comparable is False
    assert result.destination_comparable is False
    assert ComparabilityReason.QUANTITY_MISMATCH in result.reasons
    assert ComparabilityReason.DESTINATION_MISMATCH in result.reasons


def test_listing_and_product_identity():
    missing = assess(estimate_value=estimate(listing_id=None, product_id=None))
    mismatch = assess(
        estimate_value=estimate(
            listing_id=UUID(int=100),
            product_id=UUID(int=101),
        )
    )

    assert ComparabilityReason.LISTING_MISSING in missing.reasons
    assert ComparabilityReason.PRODUCT_MISSING in missing.reasons
    assert ComparabilityReason.LISTING_MISMATCH in mismatch.reasons
    assert ComparabilityReason.PRODUCT_MISMATCH in mismatch.reasons


def test_regime_hs_and_origin_mismatches():
    result = assess(
        estimate_value=estimate(
            import_regime=ImportRegime.COMMERCIAL,
            hs_code="9999.99",
            country_of_origin="ES",
        )
    )

    assert ComparabilityReason.REGIME_MISMATCH in result.reasons
    assert ComparabilityReason.HS_MISMATCH in result.reasons
    assert ComparabilityReason.ORIGIN_MISMATCH in result.reasons


def test_missing_regime_hs_and_origin():
    result = assess(
        estimate_value=estimate(
            import_regime=None,
            hs_code=None,
            country_of_origin=None,
        )
    )

    assert ComparabilityReason.REGIME_MISSING in result.reasons
    assert ComparabilityReason.HS_MISSING in result.reasons
    assert ComparabilityReason.ORIGIN_MISSING in result.reasons


def test_currency_must_be_mad():
    result = assess(
        estimate_value=estimate(
            display_currency="EUR",
            exact_total=Money(Decimal(100), "EUR"),
            total=Money(Decimal(100), "EUR"),
        )
    )

    assert result.currency_supported is False
    assert ComparabilityReason.CURRENCY_UNSUPPORTED in result.reasons


def test_customs_must_be_resolved():
    result = assess(estimate_value=estimate(customs_status="unsupported"))

    assert ComparabilityReason.CUSTOMS_UNRESOLVED in result.reasons


def test_stale_estimate_is_rejected_and_boundary_is_accepted():
    stale = assess(
        estimate_value=estimate(created_at=NOW - timedelta(hours=3))
    )
    boundary = assess(
        estimate_value=estimate(created_at=NOW - timedelta(hours=2))
    )

    assert ComparabilityReason.ESTIMATE_STALE in stale.reasons
    assert boundary.estimate_fresh is True
    assert ComparabilityReason.ESTIMATE_STALE not in boundary.reasons


def test_future_estimate_timestamp_is_rejected():
    result = assess(
        estimate_value=estimate(created_at=NOW + timedelta(minutes=1))
    )

    assert ComparabilityReason.ESTIMATE_FUTURE_TIMESTAMP in result.reasons


def test_fx_snapshot_freshness():
    missing = assess(estimate_value=estimate(fx_snapshots=(fx(observed_at=None),)))
    stale = assess(
        estimate_value=estimate(
            fx_snapshots=(fx(observed_at=NOW - timedelta(hours=3)),)
        )
    )
    future = assess(
        estimate_value=estimate(
            fx_snapshots=(fx(observed_at=NOW + timedelta(hours=1)),)
        )
    )

    assert ComparabilityReason.FX_MISSING_TIMESTAMP in missing.reasons
    assert ComparabilityReason.FX_STALE in stale.reasons
    assert ComparabilityReason.FX_FUTURE_TIMESTAMP in future.reasons


def test_owner_mismatch_is_context_only():
    result = assess(target_value=target(requester_id=OTHER_USER))

    assert result.owner_matches is False
    assert ComparabilityReason.OWNER_MISMATCH in result.reasons
    # The pure contract still evaluates and returns a result; it does not authorize.


def test_result_is_deterministic():
    assert assess() == assess()


def test_result_contract_rejects_inconsistent_status():
    with pytest.raises(ValueError, match="must not carry"):
        EstimateComparability(
            status=ComparabilityStatus.COMPARABLE,
            reasons=(ComparabilityReason.FX_STALE,),
            estimate_id=UUID(int=1),
            target_offer_key="target",
            owner_matches=True,
            listing_matches=True,
            product_matches=True,
            quantity_comparable=True,
            destination_comparable=True,
            import_regime_comparable=True,
            hs_code_comparable=True,
            origin_comparable=True,
            currency_supported=True,
            estimate_complete=True,
            estimate_fresh=True,
            fx_fresh=True,
            estimate_age=timedelta(0),
            evaluated_at=NOW,
        )
    with pytest.raises(ValueError, match="require at least one reason"):
        EstimateComparability(
            status=ComparabilityStatus.REJECTED,
            reasons=(),
            estimate_id=UUID(int=1),
            target_offer_key="target",
            owner_matches=True,
            listing_matches=True,
            product_matches=True,
            quantity_comparable=True,
            destination_comparable=True,
            import_regime_comparable=True,
            hs_code_comparable=True,
            origin_comparable=True,
            currency_supported=True,
            estimate_complete=True,
            estimate_fresh=True,
            fx_fresh=True,
            estimate_age=timedelta(0),
            evaluated_at=NOW,
        )


def test_hostile_decimal_context_is_untouched():
    with localcontext() as hostile:
        hostile.prec = 3
        hostile.rounding = ROUND_DOWN
        result = assess()
        assert result.estimate_age == timedelta(hours=1)
        assert hostile.prec == 3
