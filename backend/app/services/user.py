from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models import User
from app.repositories import UserRepository
from app.schemas.user import UserCreate, UserUpdate


class UserService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = UserRepository(session)

    async def get_user(self, user_id: UUID) -> User:
        user = await self.repository.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found")
        return user

    async def get_users(self, skip: int = 0, limit: int = 20) -> dict:
        users = await self.repository.get_all(skip=skip, limit=limit)
        total = await self.repository.count()
        return {"items": users, "total": total, "skip": skip, "limit": limit}

    async def get_user_by_email(self, email: str) -> User:
        user = await self.repository.get_by_email(email)
        if user is None:
            raise NotFoundError("User not found")
        return user

    async def create_user(
        self,
        user_data: UserCreate,
        hashed_password: str,
    ) -> User:
        try:
            existing_user = await self.repository.get_by_email(user_data.email)
            if existing_user is not None:
                raise ConflictError("A user with this email already exists.")

            user = await self.repository.create(user_data, hashed_password)
            await self.session.commit()
            await self.session.refresh(user)
            return user
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("A user with this email already exists.") from exc
        except Exception:
            await self.session.rollback()
            raise

    async def update_user(
        self,
        user_id: UUID,
        user_data: UserUpdate,
    ) -> User:
        try:
            user = await self.get_user(user_id)

            if user_data.email and user_data.email != user.email:
                existing = await self.repository.get_by_email(user_data.email)
                if existing is not None:
                    raise ConflictError("A user with this email already exists.")

            updated = await self.repository.update(user, user_data)
            await self.session.commit()
            await self.session.refresh(updated)
            return updated
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("A user with this email already exists.") from exc
        except Exception:
            await self.session.rollback()
            raise

    async def delete_user(self, user_id: UUID) -> None:
        try:
            user = await self.get_user(user_id)
            await self.repository.delete(user)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                "Cannot delete this user because related records still exist."
            ) from exc
        except Exception:
            await self.session.rollback()
            raise
