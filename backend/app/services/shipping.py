from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models import ShippingProfile
from app.repositories import ShippingProfileRepository, UserRepository
from app.schemas.shipping import ShippingProfileCreate, ShippingProfileUpdate


class ShippingProfileService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = ShippingProfileRepository(session)
        self.users = UserRepository(session)

    async def get_profile(
        self,
        profile_id: UUID,
        user_id: UUID,
    ) -> ShippingProfile:
        profile = await self.repository.get_by_id(profile_id, user_id)

        if profile is None:
            raise NotFoundError("Shipping profile not found")

        return profile

    async def get_user_profiles(self, user_id: UUID) -> list:
        if await self.users.get_by_id(user_id) is None:
            raise NotFoundError("User not found")

        return await self.repository.get_by_user(user_id)

    async def get_default_profile(self, user_id: UUID) -> ShippingProfile:
        profile = await self.repository.get_default(user_id)

        if profile is None:
            raise NotFoundError("Default shipping profile not found")

        return profile

    async def create_profile(
        self,
        user_id: UUID,
        profile_data: ShippingProfileCreate,
    ) -> ShippingProfile:
        try:
            if await self.users.get_by_id(user_id) is None:
                raise NotFoundError("User not found")

            profile = await self.repository.create(user_id, profile_data)

            if profile.is_default:
                await self.repository.set_default(profile, user_id)

            await self.session.commit()
            await self.session.refresh(profile)
            return profile
        except Exception:
            await self.session.rollback()
            raise

    async def update_profile(
        self,
        profile_id: UUID,
        user_id: UUID,
        profile_data: ShippingProfileUpdate,
    ) -> ShippingProfile:
        try:
            profile = await self.get_profile(profile_id, user_id)
            updated = await self.repository.update(profile, profile_data)

            if updated.is_default:
                await self.repository.set_default(updated, user_id)

            await self.session.commit()
            await self.session.refresh(updated)
            return updated
        except Exception:
            await self.session.rollback()
            raise

    async def set_default_profile(
        self,
        profile_id: UUID,
        user_id: UUID,
    ) -> ShippingProfile:
        try:
            profile = await self.get_profile(profile_id, user_id)
            await self.repository.set_default(profile, user_id)
            await self.session.commit()
            await self.session.refresh(profile)
            return profile
        except Exception:
            await self.session.rollback()
            raise

    async def delete_profile(
        self,
        profile_id: UUID,
        user_id: UUID,
    ) -> None:
        try:
            profile = await self.get_profile(profile_id, user_id)
            await self.repository.delete(profile)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
