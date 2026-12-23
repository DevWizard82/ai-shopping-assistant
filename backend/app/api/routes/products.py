from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import AdminUser, CacheDep, get_db
from app.schemas.product import ProductCreate, ProductRead, ProductUpdate
from app.services import ProductService

router = APIRouter()


def get_product_service(
    session: Annotated[AsyncSession, Depends(get_db)],
    cache: CacheDep,
) -> ProductService:
    return ProductService(session, cache)


@router.post(
    "/",
    response_model=ProductRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_product(
    data: ProductCreate,
    _admin: AdminUser,
    service: Annotated[ProductService, Depends(get_product_service)],
):
    return await service.create_product(data)


@router.get("/", response_model=list[ProductRead])
async def get_products(
    service: Annotated[ProductService, Depends(get_product_service)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
):
    result = await service.get_products(skip=skip, limit=limit)
    return result["items"]


@router.get("/{product_id}", response_model=ProductRead)
async def get_product(
    product_id: UUID,
    service: Annotated[ProductService, Depends(get_product_service)],
):
    return await service.get_product(product_id)


@router.patch("/{product_id}", response_model=ProductRead)
async def update_product(
    product_id: UUID,
    data: ProductUpdate,
    _admin: AdminUser,
    service: Annotated[ProductService, Depends(get_product_service)],
):
    return await service.update_product(product_id, data)


@router.delete(
    "/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_product(
    product_id: UUID,
    _admin: AdminUser,
    service: Annotated[ProductService, Depends(get_product_service)],
):
    await service.delete_product(product_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
