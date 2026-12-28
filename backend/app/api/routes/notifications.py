from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser, get_db
from app.schemas.deal_notification import (
    DealNotificationListRead,
    DealNotificationMarkReadRead,
    DealNotificationUnreadCountRead,
)
from app.services.deal_notification import DealNotificationService

router = APIRouter()


def get_deal_notification_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> DealNotificationService:
    return DealNotificationService(session)


@router.get("/deals", response_model=DealNotificationListRead)
async def get_deal_notifications(
    current_user: CurrentUser,
    service: Annotated[
        DealNotificationService, Depends(get_deal_notification_service)
    ],
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
):
    return await service.get_for_user(current_user.id, skip=skip, limit=limit)


@router.get("/deals/unread-count", response_model=DealNotificationUnreadCountRead)
async def get_unread_deal_notification_count(
    current_user: CurrentUser,
    service: Annotated[
        DealNotificationService, Depends(get_deal_notification_service)
    ],
):
    return {"unread_count": await service.get_unread_count(current_user.id)}


@router.patch("/deals/read", response_model=DealNotificationMarkReadRead)
async def mark_deal_notifications_read(
    current_user: CurrentUser,
    service: Annotated[
        DealNotificationService, Depends(get_deal_notification_service)
    ],
):
    return {"updated_count": await service.mark_all_read(current_user.id)}
