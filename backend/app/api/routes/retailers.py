from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CacheDep, CuratorUser, get_db
from app.schemas.retailer import RetailerCreate, RetailerRead, RetailerUpdate
from app.services import RetailerService

router = APIRouter()


def get_retailer_service(
    session: Annotated[AsyncSession, Depends(get_db)],
    cache: CacheDep,
) -> RetailerService:
    return RetailerService(session, cache)


@router.post(
    "/",
    response_model=RetailerRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_retailer(
    data: RetailerCreate,
    current_user: CuratorUser,
    service: Annotated[RetailerService, Depends(get_retailer_service)],
):
    return await service.create_retailer(data)


@router.get("/", response_model=list[RetailerRead])
async def get_retailers(
    service: Annotated[RetailerService, Depends(get_retailer_service)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    active_only: bool = True,
):
    result = await service.get_retailers(
        skip=skip,
        limit=limit,
        active_only=active_only,
    )
    return result["items"]


@router.get("/{retailer_id}", response_model=RetailerRead)
async def get_retailer(
    retailer_id: UUID,
    service: Annotated[RetailerService, Depends(get_retailer_service)],
):
    return await service.get_retailer(retailer_id)


@router.patch("/{retailer_id}", response_model=RetailerRead)
async def update_retailer(
    retailer_id: UUID,
    data: RetailerUpdate,
    current_user: CuratorUser,
    service: Annotated[RetailerService, Depends(get_retailer_service)],
):
    return await service.update_retailer(retailer_id, data)


@router.delete(
    "/{retailer_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_retailer(
    retailer_id: UUID,
    current_user: CuratorUser,
    service: Annotated[RetailerService, Depends(get_retailer_service)],
):
    await service.delete_retailer(retailer_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
