from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models import ShoppingSession
from app.repositories import ShoppingSessionRepository, UserRepository
from app.schemas.shopping import ShoppingSessionCreate


class ShoppingSessionService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = ShoppingSessionRepository(session)
        self.users = UserRepository(session)

    async def get_session(
        self,
        session_id: UUID,
        user_id: UUID,
    ) -> ShoppingSession:
        shopping_session = await self.repository.get_by_id(session_id)

        if shopping_session is None or shopping_session.user_id != user_id:
            raise NotFoundError("Shopping session not found")

        return shopping_session

    async def get_user_sessions(
        self,
        user_id: UUID,
        skip: int = 0,
        limit: int = 20,
    ) -> dict:
        sessions = await self.repository.get_by_user(
            user_id,
            skip=skip,
            limit=limit,
        )
        total = await self.repository.count_by_user(user_id)

        return {
            "items": sessions,
            "total": total,
            "skip": skip,
            "limit": limit,
        }

    async def create_session(
        self,
        user_id: UUID,
        session_data: ShoppingSessionCreate,
    ) -> ShoppingSession:
        try:
            if await self.users.get_by_id(user_id) is None:
                raise NotFoundError("User not found")

            shopping_session = await self.repository.create(
                session_data,
                user_id,
            )
            await self.session.commit()
            await self.session.refresh(shopping_session)
            return shopping_session
        except Exception:
            await self.session.rollback()
            raise

    async def update_session_status(
        self,
        session_id: UUID,
        user_id: UUID,
        status: str,
    ) -> ShoppingSession:
        try:
            shopping_session = await self.get_session(session_id, user_id)
            updated = await self.repository.update_status(
                shopping_session,
                status,
            )
            await self.session.commit()
            await self.session.refresh(updated)
            return updated
        except Exception:
            await self.session.rollback()
            raise

    async def delete_session(
        self,
        session_id: UUID,
        user_id: UUID,
    ) -> None:
        try:
            shopping_session = await self.get_session(session_id, user_id)
            await self.repository.delete(shopping_session)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
