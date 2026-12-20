"""Read-only projection of persisted normalized product data."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.identifiers import VariantIdentifiers
from app.models import Product, ProductListing, Retailer
from app.repositories import (
    AttributeEvidenceRepository,
    ListingRepository,
    ProductIdentifierRepository,
    ProductRepository,
)
from app.services.registries import resolve_attribute_registry

__all__ = ["NormalizedProductService"]


class NormalizedProductService:
    """Reads the authoritative normalized state without writing anything."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.products = ProductRepository(session)
        self.listings = ListingRepository(session)
        self.attributes = AttributeEvidenceRepository(session)
        self.identifiers = ProductIdentifierRepository(session)

    async def get_normalized(
        self,
        product_id: UUID,
    ) -> tuple[Product, AttributeSet, VariantIdentifiers] | None:
        product = await self.products.get_by_id(product_id)
        if product is None:
            return None

        registry = resolve_attribute_registry(product.category)
        attributes = await self.attributes.load_active(product_id, registry)
        if attributes is None:
            return None

        claims = (await self.identifiers.load_active_many((product_id,))).get(
            product_id, VariantIdentifiers()
        )

        return product, attributes, claims

    async def get_offers(
        self,
        product_id: UUID,
        *,
        skip: int = 0,
        limit: int = 20,
    ) -> tuple[list[tuple[ProductListing, Retailer]], int] | None:
        product = await self.products.get_by_id(product_id)
        if product is None:
            return None

        rows = await self.listings.get_offers_by_product(
            product_id, skip=skip, limit=limit
        )
        total = await self.listings.count(product_id)
        return rows, total
