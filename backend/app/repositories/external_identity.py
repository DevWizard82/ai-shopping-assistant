from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ExternalIdentity


class ExternalIdentityRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_provider_subject(
        self,
        provider: str,
        subject: str,
    ) -> ExternalIdentity | None:
        result = await self.session.execute(
            select(ExternalIdentity).where(
                ExternalIdentity.provider == provider,
                ExternalIdentity.subject == subject,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_user_and_provider(
        self,
        user_id: UUID,
        provider: str,
    ) -> ExternalIdentity | None:
        result = await self.session.execute(
            select(ExternalIdentity)
            .where(
                ExternalIdentity.user_id == user_id,
                ExternalIdentity.provider == provider,
            )
            .order_by(ExternalIdentity.created_at)
        )
        return result.scalars().first()

    async def create(
        self,
        *,
        user_id: UUID,
        provider: str,
        subject: str,
        email: str | None,
        email_verified: bool,
    ) -> ExternalIdentity:
        identity = ExternalIdentity(
            user_id=user_id,
            provider=provider,
            subject=subject,
            email=email,
            email_verified=email_verified,
        )
        self.session.add(identity)
        await self.session.flush()
        return identity
