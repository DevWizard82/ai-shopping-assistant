from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models import WishlistItem
from app.repositories import ProductRepository, UserRepository, WishlistRepository
from app.schemas.wishlist import WishlistItemCreate


class WishlistService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = WishlistRepository(session)
        self.products = ProductRepository(session)
        self.users = UserRepository(session)

    async def get_wishlist_item(
        self,
        item_id: UUID,
        user_id: UUID,
    ) -> WishlistItem:
        item = await self.repository.get_by_id(item_id)

        if item is None or item.user_id != user_id:
            raise NotFoundError("Wishlist item not found")

        return item

    async def get_wishlist(self, user_id: UUID) -> list:
        if await self.users.get_by_id(user_id) is None:
            raise NotFoundError("User not found")

        return await self.repository.get_by_user(user_id)

    async def add_to_wishlist(
        self,
        user_id: UUID,
        item_data: WishlistItemCreate,
    ) -> WishlistItem:
        try:
            if await self.users.get_by_id(user_id) is None:
                raise NotFoundError("User not found")

            if await self.products.get_by_id(item_data.product_id) is None:
                raise NotFoundError("Product not found")

            existing = await self.repository.get_by_user_and_product(
                user_id,
                item_data.product_id,
            )
            if existing is not None:
                raise ConflictError("This product is already in your wishlist.")

            item = await self.repository.create(user_id, item_data)
            await self.session.commit()
            await self.session.refresh(item)
            return item
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("This product is already in your wishlist.") from exc
        except Exception:
            await self.session.rollback()
            raise

    async def remove_from_wishlist(
        self,
        item_id: UUID,
        user_id: UUID,
    ) -> None:
        try:
            item = await self.get_wishlist_item(item_id, user_id)
            await self.repository.delete(item)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
