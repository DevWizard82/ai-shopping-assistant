from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LandedCostEstimate


class LandedCostEstimateRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, estimate_id: UUID) -> LandedCostEstimate | None:
        result = await self.session.execute(
            select(LandedCostEstimate).where(LandedCostEstimate.id == estimate_id)
        )
        return result.scalar_one_or_none()

    async def get_by_user(
        self,
        user_id: UUID,
        skip: int = 0,
        limit: int = 20,
    ) -> list[LandedCostEstimate]:
        result = await self.session.execute(
            select(LandedCostEstimate)
            .where(LandedCostEstimate.user_id == user_id)
            .order_by(
                LandedCostEstimate.created_at.desc(),
                LandedCostEstimate.id.desc(),
            )
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def create(
        self, estimate: LandedCostEstimate
    ) -> LandedCostEstimate:
        if not isinstance(estimate, LandedCostEstimate):
            raise TypeError("estimate must be a LandedCostEstimate")
        self.session.add(estimate)
        await self.session.flush()
        return estimate
