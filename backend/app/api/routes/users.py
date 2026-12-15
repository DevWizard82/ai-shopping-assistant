from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser, get_db
from app.core.exceptions import NotFoundError
from app.schemas.user import UserRead, UserUpdate
from app.services import UserService

router = APIRouter()


def get_user_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> UserService:
    return UserService(session)


def ensure_self(user_id: UUID, current_user: CurrentUser) -> None:
    if user_id != current_user.id:
        raise NotFoundError("User not found")


@router.get("/{user_id}", response_model=UserRead)
async def get_user(
    user_id: UUID,
    current_user: CurrentUser,
    service: Annotated[UserService, Depends(get_user_service)],
):
    ensure_self(user_id, current_user)
    return await service.get_user(user_id)


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    user_id: UUID,
    data: UserUpdate,
    current_user: CurrentUser,
    service: Annotated[UserService, Depends(get_user_service)],
):
    ensure_self(user_id, current_user)
    return await service.update_user(user_id, data)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_user(
    user_id: UUID,
    current_user: CurrentUser,
    service: Annotated[UserService, Depends(get_user_service)],
):
    ensure_self(user_id, current_user)
    await service.delete_user(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
