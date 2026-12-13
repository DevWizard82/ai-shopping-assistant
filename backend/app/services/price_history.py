from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models import PriceHistory
from app.repositories import ListingRepository, PriceHistoryRepository


class PriceHistoryService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = PriceHistoryRepository(session)
        self.listings = ListingRepository(session)

    async def get_history(self, history_id: UUID) -> PriceHistory:
        history = await self.repository.get_by_id(history_id)

        if history is None:
            raise NotFoundError("Price history record not found")

        return history

    async def get_listing_history(self, listing_id: UUID) -> list:
        if await self.listings.get_by_id(listing_id) is None:
            raise NotFoundError("Product listing not found")

        return await self.repository.get_by_listing(listing_id)

    async def record_price(
        self,
        listing_id: UUID,
        price: Decimal,
        currency: str,
    ) -> PriceHistory:
        try:
            if await self.listings.get_by_id(listing_id) is None:
                raise NotFoundError("Product listing not found")

            if price < 0:
                raise ValueError("Price cannot be negative")

            history = await self.repository.create(
                listing_id,
                price,
                currency,
            )
            await self.session.commit()
            await self.session.refresh(history)
            return history
        except Exception:
            await self.session.rollback()
            raise

    async def delete_history(self, history_id: UUID) -> None:
        try:
            history = await self.get_history(history_id)
            await self.repository.delete(history)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
