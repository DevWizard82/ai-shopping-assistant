from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db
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
    user_id: UUID,
    data: ShoppingSessionCreate,
    service: Annotated[ShoppingSessionService, Depends(get_shopping_service)],
):
    return await service.create_session(user_id, data)


@router.get("/", response_model=list[ShoppingSessionRead])
async def get_shopping_sessions(
    user_id: UUID,
    service: Annotated[ShoppingSessionService, Depends(get_shopping_service)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
):
    result = await service.get_user_sessions(
        user_id,
        skip=skip,
        limit=limit,
    )
    return result["items"]


@router.get("/{session_id}", response_model=ShoppingSessionRead)
async def get_shopping_session(
    session_id: UUID,
    user_id: UUID,
    service: Annotated[ShoppingSessionService, Depends(get_shopping_service)],
):
    return await service.get_session(session_id, user_id)


@router.patch("/{session_id}/status", response_model=ShoppingSessionRead)
async def update_shopping_session_status(
    session_id: UUID,
    user_id: UUID,
    new_status: str,
    service: Annotated[ShoppingSessionService, Depends(get_shopping_service)],
):
    return await service.update_session_status(
        session_id,
        user_id,
        new_status,
    )


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_shopping_session(
    session_id: UUID,
    user_id: UUID,
    service: Annotated[ShoppingSessionService, Depends(get_shopping_service)],
):
    await service.delete_session(session_id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
