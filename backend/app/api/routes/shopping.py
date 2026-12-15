from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser, get_db
from app.schemas.shopping import ShoppingSessionCreate, ShoppingSessionRead
from app.services import ShoppingSessionService

router = APIRouter()


def get_shopping_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ShoppingSessionService:
    return ShoppingSessionService(session)


@router.post(
    "/",
    response_model=ShoppingSessionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_shopping_session(
    data: ShoppingSessionCreate,
    current_user: CurrentUser,
    service: Annotated[ShoppingSessionService, Depends(get_shopping_service)],
):
    return await service.create_session(current_user.id, data)


@router.get("/", response_model=list[ShoppingSessionRead])
async def get_shopping_sessions(
    current_user: CurrentUser,
    service: Annotated[ShoppingSessionService, Depends(get_shopping_service)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
):
    result = await service.get_user_sessions(
        current_user.id,
        skip=skip,
        limit=limit,
    )
    return result["items"]


@router.get("/{session_id}", response_model=ShoppingSessionRead)
async def get_shopping_session(
    session_id: UUID,
    current_user: CurrentUser,
    service: Annotated[ShoppingSessionService, Depends(get_shopping_service)],
):
    return await service.get_session(session_id, current_user.id)


@router.patch("/{session_id}/status", response_model=ShoppingSessionRead)
async def update_shopping_session_status(
    session_id: UUID,
    new_status: str,
    current_user: CurrentUser,
    service: Annotated[ShoppingSessionService, Depends(get_shopping_service)],
):
    return await service.update_session_status(
        session_id,
        current_user.id,
        new_status,
    )


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_shopping_session(
    session_id: UUID,
    current_user: CurrentUser,
    service: Annotated[ShoppingSessionService, Depends(get_shopping_service)],
):
    await service.delete_session(session_id, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
