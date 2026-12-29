from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CacheDep, CuratorUser, get_db
from app.schemas.listing import (
    DiscoveryListingPageRead,
    ListingCreate,
    ListingRead,
    ListingUpdate,
)
from app.services import ListingService

router = APIRouter()


def get_listing_service(
    session: Annotated[AsyncSession, Depends(get_db)],
    cache: CacheDep,
) -> ListingService:
    return ListingService(session, cache)


@router.post(
    "/",
    response_model=ListingRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_listing(
    data: ListingCreate,
    current_user: CuratorUser,
    service: Annotated[ListingService, Depends(get_listing_service)],
):
    return await service.create_listing(data)


@router.get("/", response_model=list[ListingRead])
async def get_listings(
    service: Annotated[ListingService, Depends(get_listing_service)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
):
    result = await service.get_listings(skip=skip, limit=limit)
    return result["items"]


@router.get("/search", response_model=list[ListingRead])
async def search_listings(
    service: Annotated[ListingService, Depends(get_listing_service)],
    q: str = Query(min_length=1),
    limit: int = Query(default=20, ge=1, le=100),
):
    return await service.search_listings(q, limit=limit)


@router.get("/discovery", response_model=DiscoveryListingPageRead)
async def get_discoveries(
    service: Annotated[ListingService, Depends(get_listing_service)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=24, ge=1, le=100),
    q: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=150),
    brand: str | None = Query(default=None, max_length=150),
    retailer_id: UUID | None = None,
    min_price: Decimal | None = Query(default=None, gt=0),
    max_price: Decimal | None = Query(default=None, gt=0),
    in_stock: bool | None = None,
    sort: str = Query(default="newest", pattern="^(newest|price_asc|price_desc)$"),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(
            status_code=422,
            detail="min_price must not exceed max_price",
        )
    return await service.get_discoveries(
        skip=skip,
        limit=limit,
        q=q,
        category=category,
        brand=brand,
        retailer_id=retailer_id,
        min_price=min_price,
        max_price=max_price,
        in_stock=in_stock,
        sort=sort,
    )


@router.get("/product/{product_id}", response_model=list[ListingRead])
async def get_product_listings(
    product_id: UUID,
    service: Annotated[ListingService, Depends(get_listing_service)],
):
    return await service.get_product_listings(product_id)


@router.get("/{listing_id}", response_model=ListingRead)
async def get_listing(
    listing_id: UUID,
    service: Annotated[ListingService, Depends(get_listing_service)],
):
    return await service.get_listing(listing_id)


@router.patch("/{listing_id}", response_model=ListingRead)
async def update_listing(
    listing_id: UUID,
    data: ListingUpdate,
    current_user: CuratorUser,
    service: Annotated[ListingService, Depends(get_listing_service)],
):
    return await service.update_listing(listing_id, data)


@router.delete(
    "/{listing_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_listing(
    listing_id: UUID,
    current_user: CuratorUser,
    service: Annotated[ListingService, Depends(get_listing_service)],
):
    await service.delete_listing(listing_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
