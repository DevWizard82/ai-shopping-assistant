"""Explicit mappings for persisted landed-cost estimates and insights."""

from __future__ import annotations

from app.domain.pricing import LandedCostInsight
from app.models import LandedCostEstimate
from app.schemas.landed_cost import (
    ComparabilityRead,
    FxSnapshotRead,
    InsightWarningRead,
    LandedCostEstimateRead,
    LandedCostInsightRead,
    MoneyRead,
    RuleReferenceRead,
)


def _money_read(value) -> MoneyRead | None:
    if value is None:
        return None
    return MoneyRead(amount=str(value.amount), currency=value.currency)


def _comparability_read(value) -> ComparabilityRead:
    return ComparabilityRead(
        status=value.status.value,
        reasons=[reason.value for reason in value.reasons],
        estimate_id=value.estimate_id,
        target_offer_key=value.target_offer_key,
        owner_matches=value.owner_matches,
        listing_matches=value.listing_matches,
        product_matches=value.product_matches,
        quantity_comparable=value.quantity_comparable,
        destination_comparable=value.destination_comparable,
        import_regime_comparable=value.import_regime_comparable,
        hs_code_comparable=value.hs_code_comparable,
        origin_comparable=value.origin_comparable,
        currency_supported=value.currency_supported,
        estimate_complete=value.estimate_complete,
        estimate_fresh=value.estimate_fresh,
        fx_fresh=value.fx_fresh,
        estimate_age=(
            str(value.estimate_age) if value.estimate_age is not None else None
        ),
        evaluated_at=value.evaluated_at,
    )


def landed_cost_estimate_to_read(
    estimate: LandedCostEstimate,
) -> LandedCostEstimateRead:
    snapshot = estimate.input_snapshot or {}
    payload = estimate.calculation_snapshot or {}
    return LandedCostEstimateRead.model_validate(
        {
            **payload,
            "id": estimate.id,
            "listing_id": estimate.listing_id,
            "listing_title": snapshot.get("listing_title"),
            "product_id": snapshot.get("product_id"),
            "created_at": estimate.created_at,
        }
    )


def landed_cost_insight_to_read(
    insight: LandedCostInsight,
) -> LandedCostInsightRead:
    return LandedCostInsightRead(
        status=insight.status.value,
        absence_reason=(
            insight.absence_reason.value if insight.absence_reason else None
        ),
        target_offer_key=insight.target_offer_key,
        listing_id=insight.listing_id,
        product_id=insight.product_id,
        estimate_id=insight.estimate_id,
        estimate_listing_id=insight.estimate_listing_id,
        estimate_product_id=insight.estimate_product_id,
        comparability=(
            _comparability_read(insight.comparability)
            if insight.comparability
            else None
        ),
        listing_price=_money_read(insight.listing_price),
        exact_total=_money_read(insight.exact_total),
        display_total=_money_read(insight.display_total),
        display_currency=insight.display_currency,
        estimate_created_at=insight.estimate_created_at,
        estimate_as_of=insight.estimate_as_of,
        fx_snapshots=[
            FxSnapshotRead.model_validate(snapshot.to_dict())
            for snapshot in insight.fx_snapshots
        ],
        rule_references=[
            RuleReferenceRead(
                rule_id=reference.rule_id,
                version=reference.version,
                source=reference.source,
            )
            for reference in insight.rule_references
        ],
        difference_from_listing_price=_money_read(
            insight.difference_from_listing_price
        ),
        warnings=[
            InsightWarningRead(code=warning.code.value, detail=warning.detail)
            for warning in insight.warnings
        ],
    )
