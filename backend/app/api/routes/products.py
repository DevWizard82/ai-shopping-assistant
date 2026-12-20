from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CacheDep, CuratorUser, get_db
from app.api.mappers.normalized_product import (
    normalized_product_to_read,
    offer_to_read,
)
from app.core.exceptions import NotFoundError
from app.schemas.normalized_product import NormalizedProductRead, ProductOffersRead
from app.schemas.product import ProductCreate, ProductRead, ProductUpdate
from app.services import ProductService
from app.services.normalized_product import NormalizedProductService
from app.services.registries import UnsupportedCategoryError

router = APIRouter()


def get_product_service(
    session: Annotated[AsyncSession, Depends(get_db)],
    cache: CacheDep,
) -> ProductService:
    return ProductService(session, cache)


def get_normalized_product_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> NormalizedProductService:
    return NormalizedProductService(session)


@router.post(
    "/",
    response_model=ProductRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_product(
    data: ProductCreate,
    current_user: CuratorUser,
    service: Annotated[ProductService, Depends(get_product_service)],
):
    return await service.create_product(data)


@router.get("/", response_model=list[ProductRead])
async def get_products(
    service: Annotated[ProductService, Depends(get_product_service)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    category: str | None = Query(default=None),
    brand: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    retailer_id: UUID | None = None,
    q: str | None = Query(default=None),
):
    result = await service.get_products(
        skip=skip,
        limit=limit,
        category=category,
        brand=brand,
        status=status_filter,
        retailer_id=retailer_id,
        q=q,
    )
    return result["items"]


@router.get("/{product_id}", response_model=ProductRead)
async def get_product(
    product_id: UUID,
    service: Annotated[ProductService, Depends(get_product_service)],
):
    return await service.get_product(product_id)


@router.get("/{product_id}/normalized", response_model=NormalizedProductRead)
async def get_normalized_product(
    product_id: UUID,
    service: Annotated[
        NormalizedProductService,
        Depends(get_normalized_product_service),
    ],
):
    try:
        result = await service.get_normalized(product_id)
    except UnsupportedCategoryError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if result is None:
        raise NotFoundError("Product not found")

    product, attributes, identifiers = result
    return normalized_product_to_read(product, attributes, identifiers)


@router.get("/{product_id}/offers", response_model=ProductOffersRead)
async def get_product_offers(
    product_id: UUID,
    service: Annotated[
        NormalizedProductService,
        Depends(get_normalized_product_service),
    ],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
):
    result = await service.get_offers(product_id, skip=skip, limit=limit)
    if result is None:
        raise NotFoundError("Product not found")

    rows, total = result
    return ProductOffersRead(
        items=[offer_to_read(listing, retailer) for listing, retailer in rows],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.patch("/{product_id}", response_model=ProductRead)
async def update_product(
    product_id: UUID,
    data: ProductUpdate,
    current_user: CuratorUser,
    service: Annotated[ProductService, Depends(get_product_service)],
):
    return await service.update_product(product_id, data)


@router.delete(
    "/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_product(
    product_id: UUID,
    current_user: CuratorUser,
    service: Annotated[ProductService, Depends(get_product_service)],
):
    await service.delete_product(product_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
