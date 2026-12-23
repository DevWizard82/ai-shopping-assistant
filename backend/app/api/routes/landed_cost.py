from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser, get_db
from app.core.config import settings
from app.customs import PRODUCTION_RULE_REGISTRY
from app.fx import (
    ExchangeRateProviderError,
    InvalidExchangeRateError,
    ManualExchangeRateProvider,
)
from app.schemas.landed_cost import (
    ComparabilityRead,
    FxSnapshotRead,
    InsightWarningRead,
    LandedCostEstimateCreate,
    LandedCostEstimateListRead,
    LandedCostEstimateRead,
    LandedCostEstimateSummaryRead,
    LandedCostInsightCreate,
    LandedCostInsightRead,
    MoneyRead,
    RuleReferenceRead,
)
from app.services.landed_cost import LandedCostService
from app.services.landed_cost_insight import LandedCostInsightService

router = APIRouter()


def get_landed_cost_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> LandedCostService:
    return LandedCostService(
        session,
        ManualExchangeRateProvider(),
        PRODUCTION_RULE_REGISTRY,
        fx_max_age=timedelta(seconds=settings.fx_max_age_seconds),
    )


def get_landed_cost_insight_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> LandedCostInsightService:
    return LandedCostInsightService(session)


def _snapshot_fields(estimate) -> dict:
    snapshot = estimate.input_snapshot or {}
    return {
        "listing_title": snapshot.get("listing_title"),
        "product_id": snapshot.get("product_id"),
    }


def _to_read(estimate) -> LandedCostEstimateRead:
    payload = estimate.calculation_snapshot
    return LandedCostEstimateRead.model_validate(
        {
            **payload,
            "id": estimate.id,
            "listing_id": estimate.listing_id,
            **_snapshot_fields(estimate),
            "created_at": estimate.created_at,
        }
    )


def _to_summary(estimate) -> LandedCostEstimateSummaryRead:
    payload = estimate.calculation_snapshot
    return LandedCostEstimateSummaryRead(
        id=estimate.id,
        listing_id=estimate.listing_id,
        status=estimate.status,
        total=payload.get("total"),
        created_at=estimate.created_at,
        **_snapshot_fields(estimate),
    )


@router.post(
    "/estimates",
    response_model=LandedCostEstimateRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_estimate(
    data: LandedCostEstimateCreate,
    current_user: CurrentUser,
    service: Annotated[LandedCostService, Depends(get_landed_cost_service)],
):
    try:
        estimate = await service.create_estimate(current_user.id, data)
    except ExchangeRateProviderError as exc:
        raise HTTPException(
            status_code=502,
            detail="Exchange rate provider unavailable",
        ) from exc
    except InvalidExchangeRateError as exc:
        raise HTTPException(
            status_code=502,
            detail="Exchange rate provider returned invalid data",
        ) from exc
    return _to_read(estimate)


@router.get("/estimates", response_model=LandedCostEstimateListRead)
async def list_estimates(
    current_user: CurrentUser,
    service: Annotated[LandedCostService, Depends(get_landed_cost_service)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
):
    estimates = await service.list_estimates(
        current_user.id,
        skip=skip,
        limit=limit,
    )
    return LandedCostEstimateListRead(
        items=[_to_summary(estimate) for estimate in estimates],
        total_returned=len(estimates),
        skip=skip,
        limit=limit,
    )


@router.get(
    "/estimates/{estimate_id}",
    response_model=LandedCostEstimateRead,
)
async def get_estimate(
    estimate_id: UUID,
    current_user: CurrentUser,
    service: Annotated[LandedCostService, Depends(get_landed_cost_service)],
):
    estimate = await service.get_estimate(current_user.id, estimate_id)
    return _to_read(estimate)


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


def _insight_to_read(insight) -> LandedCostInsightRead:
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


@router.post("/insights", response_model=LandedCostInsightRead)
async def create_landed_cost_insight(
    data: LandedCostInsightCreate,
    current_user: CurrentUser,
    service: Annotated[
        LandedCostInsightService,
        Depends(get_landed_cost_insight_service),
    ],
):
    insight = await service.get_insight(
        current_user.id,
        data.estimate_id,
        data.target_listing_id,
    )
    return _insight_to_read(insight)
