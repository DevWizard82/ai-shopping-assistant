from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.keys import (
    LISTING_ITEM_TTL_SECONDS,
    LISTING_LIST_PREFIX,
    LISTING_LIST_TTL_SECONDS,
    LISTING_PRODUCT_TTL_SECONDS,
    LISTING_SEARCH_PREFIX,
    LISTING_SEARCH_TTL_SECONDS,
    listing_item,
    listing_list,
    listing_product,
    listing_search,
)
from app.cache.service import CacheService, NullCache
from app.core.exceptions import ConflictError, NotFoundError
from app.domain.pricing import PriceSource
from app.models import ProductListing
from app.repositories import (
    ListingRepository,
    PriceHistoryRepository,
    ProductRepository,
    RetailerRepository,
)
from app.schemas.listing import ListingCreate, ListingRead, ListingUpdate
from app.services.deal_notification import DealNotificationService


class ListingService:
    def __init__(self, session: AsyncSession, cache: CacheService | None = None):
        self.session = session
        self.repository = ListingRepository(session)
        self.products = ProductRepository(session)
        self.retailers = RetailerRepository(session)
        self.price_history = PriceHistoryRepository(session)
        self.cache = cache or NullCache()

    async def _get_listing_model(self, listing_id: UUID) -> ProductListing:
        listing = await self.repository.get_by_id(listing_id)
        if listing is None:
            raise NotFoundError("Product listing not found")
        return listing

    async def get_listing(self, listing_id: UUID) -> ListingRead:
        key = listing_item(listing_id)
        cached = await self.cache.get(key)

        if cached is not None:
            return ListingRead.model_validate(cached)

        listing = await self._get_listing_model(listing_id)
        read = ListingRead.model_validate(listing)
        await self.cache.set(
            key,
            read.model_dump(mode="json"),
            ttl=LISTING_ITEM_TTL_SECONDS,
        )
        return read

    async def get_listings(
        self,
        skip: int = 0,
        limit: int = 20,
    ) -> dict[str, Any]:
        key = listing_list(skip=skip, limit=limit)
        cached = await self.cache.get(key)

        if cached is not None:
            return {
                "items": [ListingRead.model_validate(item) for item in cached["items"]],
                "total": cached["total"],
                "skip": cached["skip"],
                "limit": cached["limit"],
            }

        listings = await self.repository.get_all(skip=skip, limit=limit)
        total = await self.repository.count()
        items = [ListingRead.model_validate(listing) for listing in listings]

        await self.cache.set(
            key,
            {
                "items": [item.model_dump(mode="json") for item in items],
                "total": total,
                "skip": skip,
                "limit": limit,
            },
            ttl=LISTING_LIST_TTL_SECONDS,
        )

        return {
            "items": items,
            "total": total,
            "skip": skip,
            "limit": limit,
        }

    async def get_product_listings(self, product_id: UUID) -> list[ListingRead]:
        key = listing_product(product_id)
        cached = await self.cache.get(key)

        if cached is not None:
            return [ListingRead.model_validate(item) for item in cached]

        if await self.products.get_by_id(product_id) is None:
            raise NotFoundError("Product not found")

        listings = await self.repository.get_by_product(product_id)
        items = [ListingRead.model_validate(listing) for listing in listings]

        await self.cache.set(
            key,
            [item.model_dump(mode="json") for item in items],
            ttl=LISTING_PRODUCT_TTL_SECONDS,
        )
        return items

    async def search_listings(
        self,
        query: str,
        limit: int = 20,
    ) -> list[ListingRead]:
        key = listing_search(query, limit=limit)
        cached = await self.cache.get(key)

        if cached is not None:
            return [ListingRead.model_validate(item) for item in cached]

        listings = await self.repository.search(query, limit=limit)
        items = [ListingRead.model_validate(listing) for listing in listings]

        await self.cache.set(
            key,
            [item.model_dump(mode="json") for item in items],
            ttl=LISTING_SEARCH_TTL_SECONDS,
        )
        return items

    async def _invalidate_listing_caches(
        self,
        *,
        listing_id: UUID | None = None,
        product_ids: Iterable[UUID] = (),
    ) -> None:
        keys = [listing_item(listing_id)] if listing_id is not None else []
        keys.extend(
            listing_product(product_id) for product_id in dict.fromkeys(product_ids)
        )

        if keys:
            await self.cache.delete(*keys)
        await self.cache.delete_prefix(LISTING_LIST_PREFIX)
        await self.cache.delete_prefix(LISTING_SEARCH_PREFIX)

    async def create_listing(self, data: ListingCreate) -> ProductListing:
        try:
            if await self.products.get_by_id(data.product_id) is None:
                raise NotFoundError("Product not found")
            if await self.retailers.get_by_id(data.retailer_id) is None:
                raise NotFoundError("Retailer not found")

            listing = await self.repository.create(data)
            await self.session.commit()

        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                "A listing with this external ID already exists for this retailer."
            ) from exc
        except Exception:
            await self.session.rollback()
            raise

        await self._invalidate_listing_caches(product_ids=(data.product_id,))
        await self.session.refresh(listing)
        return listing

    async def update_listing(
        self,
        listing_id: UUID,
        data: ListingUpdate,
    ) -> ProductListing:
        listing = await self._get_listing_model(listing_id)
        previous_product_id = listing.product_id
        previous_price = listing.price
        previous_currency = listing.currency

        try:
            updated = await self.repository.update(listing, data)
            if (
                updated.price != previous_price
                or updated.currency != previous_currency
            ):
                price_history = await self.price_history.create_observation(
                    updated,
                    price=updated.price,
                    currency=updated.currency,
                    observed_at=datetime.now(UTC),
                    source_kind=PriceSource.LISTING_UPDATE,
                    availability=updated.availability,
                    condition=updated.condition,
                )
                await DealNotificationService(self.session).record_price_drop(
                    updated,
                    price_history,
                    previous_price=previous_price,
                    previous_currency=previous_currency,
                )
            await self.session.commit()

        except Exception:
            await self.session.rollback()
            raise

        await self._invalidate_listing_caches(
            listing_id=listing_id,
            product_ids=(previous_product_id, updated.product_id),
        )
        await self.session.refresh(updated)
        return updated

    async def delete_listing(self, listing_id: UUID) -> None:
        listing = await self._get_listing_model(listing_id)
        product_id = listing.product_id

        try:
            await self.repository.delete(listing)
            await self.session.commit()

        except Exception:
            await self.session.rollback()
            raise

        await self._invalidate_listing_caches(
            listing_id=listing_id,
            product_ids=(product_id,),
        )
