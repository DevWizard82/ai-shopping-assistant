"""Repository for normalized product metadata.

This stage deliberately does not implement generation CAS activation; callers
pass explicit values and the method updates them directly.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Product

__all__ = ["ProductNormalizationRepository"]


class ProductNormalizationRepository:
    """Reads products and updates their derived normalization metadata."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, product_id: UUID) -> Product | None:
        return await self.session.get(Product, product_id)

    async def get_many(self, product_ids) -> tuple[Product, ...]:
        """Load a bounded collection of products in one query."""
        try:
            ids = tuple(dict.fromkeys(product_ids))
        except TypeError as exc:
            raise TypeError("product_ids must be iterable") from exc
        for product_id in ids:
            if not isinstance(product_id, UUID):
                raise TypeError("product_ids must contain UUID values")
        if not ids:
            return ()

        rows = (
            await self.session.execute(
                select(Product).where(Product.id.in_(ids)).order_by(Product.id)
            )
        ).scalars()
        return tuple(rows.all())

    async def get_generation(self, product_id: UUID) -> int | None:
        return await self.session.scalar(
            select(Product.normalization_generation).where(Product.id == product_id)
        )

    async def update_metadata(
        self,
        product_id: UUID,
        *,
        normalization_version: str,
        rules_rank: int,
        normalized_name: str | None = None,
        normalized_brand: str | None = None,
        manufacturer: str | None = None,
        normalized_at: datetime | None = None,
    ) -> Product:
        """Update derived metadata explicitly. Does not bump the generation."""
        if isinstance(rules_rank, bool) or not isinstance(rules_rank, int):
            raise TypeError("rules_rank must be an int")
        if rules_rank < 0:
            raise ValueError("rules_rank must be non-negative")

        product = await self.get(product_id)
        if product is None:
            raise LookupError(f"product not found: {product_id}")

        product.normalization_version = normalization_version
        product.normalization_rules_rank = rules_rank
        product.normalized_name = normalized_name
        product.normalized_brand = normalized_brand
        product.manufacturer = manufacturer
        product.normalized_at = normalized_at

        await self.session.flush()
        return product
