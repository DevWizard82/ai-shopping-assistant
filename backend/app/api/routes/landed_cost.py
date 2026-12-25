from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser, get_db
from app.api.mappers.landed_cost import (
    landed_cost_estimate_to_read,
    landed_cost_insight_to_read,
)
from app.core.config import settings
from app.customs import PRODUCTION_RULE_REGISTRY
from app.fx import (
    ExchangeRateProviderError,
    InvalidExchangeRateError,
    ManualExchangeRateProvider,
)
from app.schemas.landed_cost import (
    LandedCostEstimateCreate,
    LandedCostEstimateListRead,
    LandedCostEstimateRead,
    LandedCostEstimateSummaryRead,
    LandedCostInsightCreate,
    LandedCostInsightRead,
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
    return landed_cost_estimate_to_read(estimate)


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
    return landed_cost_estimate_to_read(estimate)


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
    return landed_cost_insight_to_read(insight)
