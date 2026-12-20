from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.keys import (
    PRODUCT_ITEM_TTL_SECONDS,
    PRODUCT_LIST_PREFIX,
    PRODUCT_LIST_TTL_SECONDS,
    product_item,
    product_list,
)
from app.cache.service import CacheService, NullCache
from app.core.exceptions import NotFoundError
from app.models import Product
from app.repositories import ProductRepository
from app.schemas.product import ProductCreate, ProductRead, ProductUpdate


class ProductService:
    def __init__(self, session: AsyncSession, cache: CacheService | None = None):
        self.session = session
        self.repository = ProductRepository(session)
        self.cache = cache or NullCache()

    async def _get_product_model(self, product_id: UUID) -> Product:
        product = await self.repository.get_by_id(product_id)

        if product is None:
            raise NotFoundError("Product not found")

        return product

    async def get_product(self, product_id: UUID) -> ProductRead:
        key = product_item(product_id)
        cached = await self.cache.get(key)

        if cached is not None:
            return ProductRead.model_validate(cached)

        product = await self._get_product_model(product_id)
        read = ProductRead.model_validate(product)
        await self.cache.set(
            key,
            read.model_dump(mode="json"),
            ttl=PRODUCT_ITEM_TTL_SECONDS,
        )
        return read

    async def get_products(
        self,
        skip: int = 0,
        limit: int = 20,
        *,
        category: str | None = None,
        brand: str | None = None,
        status: str | None = None,
        retailer_id: UUID | None = None,
        q: str | None = None,
    ) -> dict[str, Any]:
        filters = {
            "category": category,
            "brand": brand,
            "status": status,
            "retailer_id": retailer_id,
            "q": q,
        }

        # Filtered pages are not cached: the existing list cache keys only
        # include paging, so caching them would mix result sets.
        if any(value is not None for value in filters.values()):
            products = await self.repository.get_filtered(
                skip=skip, limit=limit, **filters
            )
            total = await self.repository.count_filtered(**filters)
            return {
                "items": [ProductRead.model_validate(product) for product in products],
                "total": total,
                "skip": skip,
                "limit": limit,
            }

        key = product_list(skip=skip, limit=limit)
        cached = await self.cache.get(key)

        if cached is not None:
            return {
                "items": [ProductRead.model_validate(item) for item in cached["items"]],
                "total": cached["total"],
                "skip": cached["skip"],
                "limit": cached["limit"],
            }

        products = await self.repository.get_all(skip=skip, limit=limit)
        total = await self.repository.count()
        items = [ProductRead.model_validate(product) for product in products]

        await self.cache.set(
            key,
            {
                "items": [item.model_dump(mode="json") for item in items],
                "total": total,
                "skip": skip,
                "limit": limit,
            },
            ttl=PRODUCT_LIST_TTL_SECONDS,
        )

        return {
            "items": items,
            "total": total,
            "skip": skip,
            "limit": limit,
        }

    async def create_product(self, product_data: ProductCreate) -> Product:
        try:
            product = await self.repository.create(product_data)
            await self.session.commit()

        except Exception:
            await self.session.rollback()
            raise

        await self.cache.delete_prefix(PRODUCT_LIST_PREFIX)
        await self.session.refresh(product)

        return product

    async def update_product(
        self,
        product_id: UUID,
        product_data: ProductUpdate,
    ) -> Product:
        product = await self._get_product_model(product_id)

        try:
            updated_product = await self.repository.update(
                product,
                product_data,
            )
            await self.session.commit()

        except Exception:
            await self.session.rollback()
            raise

        await self.cache.delete(product_item(product_id))
        await self.cache.delete_prefix(PRODUCT_LIST_PREFIX)
        await self.session.refresh(updated_product)

        return updated_product

    async def delete_product(self, product_id: UUID) -> None:
        product = await self._get_product_model(product_id)

        try:
            await self.repository.delete(product)
            await self.session.commit()

        except Exception:
            await self.session.rollback()
            raise

        await self.cache.delete(product_item(product_id))
        await self.cache.delete_prefix(PRODUCT_LIST_PREFIX)
