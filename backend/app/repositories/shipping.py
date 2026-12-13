from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ShippingProfile
from app.schemas.shipping import (
    ShippingProfileCreate,
    ShippingProfileUpdate,
)


class ShippingProfileRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(
        self,
        profile_id: UUID,
        user_id: UUID,
    ) -> ShippingProfile | None:
        result = await self.session.execute(
            select(ShippingProfile).where(
                ShippingProfile.id == profile_id,
                ShippingProfile.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_user(
        self,
        user_id: UUID,
    ) -> list[ShippingProfile]:
        result = await self.session.execute(
            select(ShippingProfile)
            .where(ShippingProfile.user_id == user_id)
            .order_by(ShippingProfile.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_default(
        self,
        user_id: UUID,
    ) -> ShippingProfile | None:
        result = await self.session.execute(
            select(ShippingProfile).where(
                ShippingProfile.user_id == user_id,
                ShippingProfile.is_default.is_(True),
            )
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        user_id: UUID,
        profile_data: ShippingProfileCreate,
    ) -> ShippingProfile:
        profile = ShippingProfile(
            user_id=user_id,
            **profile_data.model_dump(),
        )

        self.session.add(profile)
        await self.session.flush()

        return profile

    async def update(
        self,
        profile: ShippingProfile,
        profile_data: ShippingProfileUpdate,
    ) -> ShippingProfile:
        for field, value in profile_data.model_dump(exclude_unset=True).items():
            setattr(profile, field, value)

        await self.session.flush()
        return profile

    async def set_default(
        self,
        profile: ShippingProfile,
        user_id: UUID,
    ) -> ShippingProfile:
        profiles = await self.get_by_user(user_id)

        for existing_profile in profiles:
            existing_profile.is_default = existing_profile.id == profile.id

        await self.session.flush()
        return profile

    async def delete(self, profile: ShippingProfile) -> None:
        await self.session.delete(profile)
        await self.session.flush()
