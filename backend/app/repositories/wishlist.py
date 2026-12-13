from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import WishlistItem
from app.schemas.wishlist import WishlistItemCreate


class WishlistRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(
        self,
        item_id: UUID,
    ) -> WishlistItem | None:
        result = await self.session.execute(
            select(WishlistItem).where(WishlistItem.id == item_id)
        )
        return result.scalar_one_or_none()

    async def get_by_user(
        self,
        user_id: UUID,
        skip: int = 0,
        limit: int = 20,
    ) -> list[WishlistItem]:
        result = await self.session.execute(
            select(WishlistItem)
            .where(WishlistItem.user_id == user_id)
            .order_by(WishlistItem.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_by_user_and_product(
        self,
        user_id: UUID,
        product_id: UUID,
    ) -> WishlistItem | None:
        result = await self.session.execute(
            select(WishlistItem).where(
                WishlistItem.user_id == user_id,
                WishlistItem.product_id == product_id,
            )
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        user_id: UUID,
        item_data: WishlistItemCreate,
    ) -> WishlistItem:
        item = WishlistItem(
            user_id=user_id,
            product_id=item_data.product_id,
        )

        self.session.add(item)
        await self.session.flush()

        return item

    async def delete(self, item: WishlistItem) -> None:
        await self.session.delete(item)
        await self.session.flush()
