from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.domain.pricing import PriceSource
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

    async def get_listing_history(
        self,
        listing_id: UUID,
        skip: int = 0,
        limit: int = 50,
        *,
        from_at: datetime | None = None,
        to_at: datetime | None = None,
    ) -> list:
        listing = await self.listings.get_by_id(listing_id)
        rows = await self.repository.get_by_listing(
            listing_id,
            skip=skip,
            limit=limit,
            from_at=from_at,
            to_at=to_at,
        )
        if listing is None and not rows:
            retained = await self.repository.get_by_listing(listing_id, limit=1)
            if not retained:
                raise NotFoundError("Product listing not found")
        return rows

    async def record_price(
        self,
        listing_id: UUID,
        price: Decimal,
        currency: str,
    ) -> PriceHistory:
        try:
            listing = await self.listings.get_by_id(listing_id)
            if listing is None:
                raise NotFoundError("Product listing not found")

            if price < 0:
                raise ValueError("Price cannot be negative")

            history = await self.repository.create_observation(
                listing,
                price=price,
                currency=currency,
                observed_at=datetime.now(UTC),
                source_kind=PriceSource.MANUAL,
                availability=listing.availability,
                condition=listing.condition,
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
