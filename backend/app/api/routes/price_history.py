from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CuratorUser, get_db
from app.schemas.price_history import PriceHistoryCreate, PriceHistoryRead
from app.services import PriceHistoryService

router = APIRouter()


def get_price_history_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> PriceHistoryService:
    return PriceHistoryService(session)


@router.post(
    "/",
    response_model=PriceHistoryRead,
    status_code=status.HTTP_201_CREATED,
)
async def record_price(
    data: PriceHistoryCreate,
    current_user: CuratorUser,
    service: Annotated[
        PriceHistoryService,
        Depends(get_price_history_service),
    ],
):
    return await service.record_price(
        listing_id=data.listing_id,
        price=data.price,
        currency=data.currency,
    )


@router.get(
    "/listing/{listing_id}",
    response_model=list[PriceHistoryRead],
)
async def get_listing_price_history(
    listing_id: UUID,
    service: Annotated[
        PriceHistoryService,
        Depends(get_price_history_service),
    ],
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    from_timestamp: Annotated[datetime | None, Query(alias="from")] = None,
    to_timestamp: Annotated[datetime | None, Query(alias="to")] = None,
):
    for name, value in (("from", from_timestamp), ("to", to_timestamp)):
        if value is not None and (
            value.tzinfo is None or value.utcoffset() is None
        ):
            raise HTTPException(
                status_code=422,
                detail=f"{name} must be a timezone-aware timestamp",
            )
    if (
        from_timestamp is not None
        and to_timestamp is not None
        and from_timestamp > to_timestamp
    ):
        raise HTTPException(status_code=422, detail="from must not be after to")

    return await service.get_listing_history(
        listing_id,
        skip=skip,
        limit=limit,
        from_at=from_timestamp,
        to_at=to_timestamp,
    )


@router.get("/{history_id}", response_model=PriceHistoryRead)
async def get_price_history_record(
    history_id: UUID,
    service: Annotated[
        PriceHistoryService,
        Depends(get_price_history_service),
    ],
):
    return await service.get_history(history_id)


@router.delete("/{history_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_price_history_record(
    history_id: UUID,
    current_user: CuratorUser,
    service: Annotated[
        PriceHistoryService,
        Depends(get_price_history_service),
    ],
):
    await service.delete_history(history_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
