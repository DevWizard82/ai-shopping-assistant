from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models import ProductListing
from app.repositories import ListingRepository, ProductRepository, RetailerRepository
from app.schemas.listing import ListingCreate, ListingUpdate


class ListingService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = ListingRepository(session)
        self.products = ProductRepository(session)
        self.retailers = RetailerRepository(session)

    async def get_listing(self, listing_id: UUID) -> ProductListing:
        listing = await self.repository.get_by_id(listing_id)
        if listing is None:
            raise NotFoundError("Product listing not found")
        return listing

    async def get_listings(
        self,
        skip: int = 0,
        limit: int = 20,
    ) -> dict:
        items = await self.repository.get_all(skip=skip, limit=limit)
        total = await self.repository.count()
        return {"items": items, "total": total, "skip": skip, "limit": limit}

    async def get_product_listings(self, product_id: UUID) -> list:
        if await self.products.get_by_id(product_id) is None:
            raise NotFoundError("Product not found")
        return await self.repository.get_by_product(product_id)

    async def search_listings(self, query: str, limit: int = 20) -> list:
        return await self.repository.search(query, limit=limit)

    async def create_listing(self, data: ListingCreate) -> ProductListing:
        try:
            if await self.products.get_by_id(data.product_id) is None:
                raise NotFoundError("Product not found")
            if await self.retailers.get_by_id(data.retailer_id) is None:
                raise NotFoundError("Retailer not found")

            listing = await self.repository.create(data)
            await self.session.commit()
            await self.session.refresh(listing)
            return listing
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                "A listing with this external ID already exists for this retailer."
            ) from exc
        except Exception:
            await self.session.rollback()
            raise

    async def update_listing(
        self,
        listing_id: UUID,
        data: ListingUpdate,
    ) -> ProductListing:
        try:
            listing = await self.get_listing(listing_id)
            updated = await self.repository.update(listing, data)
            await self.session.commit()
            await self.session.refresh(updated)
            return updated
        except Exception:
            await self.session.rollback()
            raise

    async def delete_listing(self, listing_id: UUID) -> None:
        try:
            listing = await self.get_listing(listing_id)
            await self.repository.delete(listing)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
