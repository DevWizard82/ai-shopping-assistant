from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ShoppingSession
from app.schemas.shopping import ShoppingSessionCreate


class ShoppingSessionRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(
        self,
        session_id: UUID,
    ) -> ShoppingSession | None:
        result = await self.session.execute(
            select(ShoppingSession).where(ShoppingSession.id == session_id)
        )
        return result.scalar_one_or_none()

    async def get_by_user(
        self,
        user_id: UUID,
        skip: int = 0,
        limit: int = 20,
    ) -> list[ShoppingSession]:
        result = await self.session.execute(
            select(ShoppingSession)
            .where(ShoppingSession.user_id == user_id)
            .order_by(ShoppingSession.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_all(
        self,
        skip: int = 0,
        limit: int = 20,
    ) -> list[ShoppingSession]:
        result = await self.session.execute(
            select(ShoppingSession)
            .order_by(ShoppingSession.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def count_by_user(self, user_id: UUID) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(ShoppingSession)
            .where(ShoppingSession.user_id == user_id)
        )
        return result.scalar_one()

    async def create(
        self,
        session_data: ShoppingSessionCreate,
        user_id: UUID | None = None,
    ) -> ShoppingSession:
        shopping_session = ShoppingSession(
            **session_data.model_dump(),
            user_id=user_id,
        )

        self.session.add(shopping_session)
        await self.session.flush()

        return shopping_session

    async def update_status(
        self,
        shopping_session: ShoppingSession,
        status: str,
    ) -> ShoppingSession:
        shopping_session.status = status

        await self.session.flush()
        return shopping_session

    async def delete(
        self,
        shopping_session: ShoppingSession,
    ) -> None:
        await self.session.delete(shopping_session)
        await self.session.flush()
