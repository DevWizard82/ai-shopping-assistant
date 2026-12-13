from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PriceHistory


class PriceHistoryRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(
        self,
        history_id: UUID,
    ) -> PriceHistory | None:
        result = await self.session.execute(
            select(PriceHistory).where(PriceHistory.id == history_id)
        )
        return result.scalar_one_or_none()

    async def get_by_listing(
        self,
        listing_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[PriceHistory]:
        result = await self.session.execute(
            select(PriceHistory)
            .where(PriceHistory.listing_id == listing_id)
            .order_by(PriceHistory.recorded_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def create(
        self,
        listing_id: UUID,
        price: Decimal,
        currency: str,
    ) -> PriceHistory:
        history = PriceHistory(
            listing_id=listing_id,
            price=price,
            currency=currency,
        )

        self.session.add(history)
        await self.session.flush()

        return history

    async def delete(self, history: PriceHistory) -> None:
        await self.session.delete(history)
        await self.session.flush()
