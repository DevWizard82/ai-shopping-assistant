from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DealNotification, PriceHistory, ProductListing
from app.repositories import DealNotificationRepository


class DealNotificationService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = DealNotificationRepository(session)

    async def record_price_drop(
        self,
        listing: ProductListing,
        price_history: PriceHistory,
        *,
        previous_price: Decimal,
        previous_currency: str,
    ) -> int:
        if listing.product_id is None:
            return 0
        if (
            listing.currency.upper() != previous_currency.upper()
            or listing.price >= previous_price
        ):
            return 0

        user_ids = await self.repository.get_active_user_ids()
        for user_id in user_ids:
            await self.repository.create(
                DealNotification(
                    user_id=user_id,
                    product_id=listing.product_id,
                    listing_id=listing.id,
                    price_history_id=price_history.id,
                    product_name=price_history.product_name or listing.title,
                    listing_title=price_history.listing_title or listing.title,
                    retailer_name=price_history.retailer_name,
                    listing_url=price_history.listing_url or listing.url,
                    previous_price=previous_price,
                    current_price=listing.price,
                    currency=listing.currency.upper(),
                )
            )
        if user_ids:
            await self.session.flush()
        return len(user_ids)

    async def get_for_user(
        self,
        user_id: UUID,
        *,
        skip: int = 0,
        limit: int = 100,
    ) -> dict:
        items = await self.repository.get_by_user(
            user_id, skip=skip, limit=limit
        )
        return {
            "items": items,
            "total": await self.repository.count_by_user(user_id),
            "unread_count": await self.repository.count_unread_by_user(user_id),
            "skip": skip,
            "limit": limit,
        }

    async def get_unread_count(self, user_id: UUID) -> int:
        return await self.repository.count_unread_by_user(user_id)

    async def mark_all_read(self, user_id: UUID) -> int:
        try:
            updated_count = await self.repository.mark_all_read(
                user_id, datetime.now(UTC)
            )
            await self.session.commit()
            return updated_count
        except Exception:
            await self.session.rollback()
            raise

    async def mark_one_read(self, notification_id: UUID, user_id: UUID) -> int:
        try:
            updated_count = await self.repository.mark_one_read(
                notification_id, user_id, datetime.now(UTC)
            )
            await self.session.commit()
            return updated_count
        except Exception:
            await self.session.rollback()
            raise
