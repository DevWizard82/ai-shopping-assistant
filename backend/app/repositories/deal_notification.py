from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DealNotification, User


class DealNotificationRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_active_user_ids(self) -> list[UUID]:
        result = await self.session.execute(
            select(User.id).where(User.is_active.is_(True))
        )
        return list(result.scalars().all())

    async def create(self, notification: DealNotification) -> None:
        self.session.add(notification)

    async def get_by_user(
        self,
        user_id: UUID,
        *,
        skip: int,
        limit: int,
    ) -> list[DealNotification]:
        result = await self.session.execute(
            select(DealNotification)
            .where(DealNotification.user_id == user_id)
            .order_by(DealNotification.created_at.desc(), DealNotification.id.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def count_by_user(self, user_id: UUID) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(DealNotification)
            .where(DealNotification.user_id == user_id)
        )
        return int(result.scalar_one())

    async def count_unread_by_user(self, user_id: UUID) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(DealNotification)
            .where(
                DealNotification.user_id == user_id,
                DealNotification.is_read.is_(False),
            )
        )
        return int(result.scalar_one())

    async def mark_all_read(self, user_id: UUID, read_at: datetime) -> int:
        result = await self.session.execute(
            update(DealNotification)
            .where(
                DealNotification.user_id == user_id,
                DealNotification.is_read.is_(False),
            )
            .values(is_read=True, read_at=read_at)
        )
        return int(result.rowcount or 0)

    async def mark_one_read(
        self,
        notification_id: UUID,
        user_id: UUID,
        read_at: datetime,
    ) -> int:
        result = await self.session.execute(
            update(DealNotification)
            .where(
                DealNotification.id == notification_id,
                DealNotification.user_id == user_id,
            )
            .values(is_read=True, read_at=read_at)
        )
        return int(result.rowcount or 0)
