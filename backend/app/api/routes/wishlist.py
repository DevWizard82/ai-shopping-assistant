from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser, get_db
from app.schemas.wishlist import WishlistItemCreate, WishlistItemRead
from app.services import WishlistService

router = APIRouter()


def get_wishlist_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> WishlistService:
    return WishlistService(session)


@router.get("/", response_model=list[WishlistItemRead])
async def get_wishlist(
    current_user: CurrentUser,
    service: Annotated[WishlistService, Depends(get_wishlist_service)],
):
    return await service.get_wishlist(current_user.id)


@router.post(
    "/",
    response_model=WishlistItemRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_to_wishlist(
    data: WishlistItemCreate,
    current_user: CurrentUser,
    service: Annotated[WishlistService, Depends(get_wishlist_service)],
):
    return await service.add_to_wishlist(current_user.id, data)


@router.delete(
    "/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_from_wishlist(
    item_id: UUID,
    current_user: CurrentUser,
    service: Annotated[WishlistService, Depends(get_wishlist_service)],
):
    await service.remove_from_wishlist(item_id, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
