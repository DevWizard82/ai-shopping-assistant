"""Application service that reconstructs candidates and runs product matching.

Read-only: it never commits, rolls back, normalizes products, persists match
results or invalidates caches.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.matching.policy import MatchPolicy
from app.domain.matching.product import match_product
from app.domain.matching.results import ProductMatchResult
from app.domain.matching.signals import MatchCandidate
from app.repositories.attribute_evidence import AttributeEvidenceRepository
from app.repositories.product_identifier import ProductIdentifierRepository
from app.repositories.product_normalization import ProductNormalizationRepository
from app.services.registries import (
    resolve_attribute_registry,
    resolve_match_policy,
)

__all__ = ["MatchingService"]


class MatchingService:
    """Loads two persisted candidates and delegates to the frozen matcher."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.products = ProductNormalizationRepository(session)
        self.attributes = AttributeEvidenceRepository(session)
        self.identifiers = ProductIdentifierRepository(session)

    async def match_products(
        self,
        left_product_id: UUID,
        right_product_id: UUID,
        *,
        policy: MatchPolicy | None = None,
    ) -> ProductMatchResult:
        for product_id in (left_product_id, right_product_id):
            if not isinstance(product_id, UUID):
                raise TypeError("product ids must be UUID values")
        if policy is not None and not isinstance(policy, MatchPolicy):
            raise TypeError("policy must be a MatchPolicy or None")

        left_product = await self.products.get(left_product_id)
        right_product = await self.products.get(right_product_id)
        if left_product is None or right_product is None:
            raise LookupError("product not found")

        left_registry = resolve_attribute_registry(left_product.category)
        right_registry = resolve_attribute_registry(right_product.category)
        resolved_policy = (
            policy
            if policy is not None
            else resolve_match_policy(left_product.category)
        )

        identifier_map = await self.identifiers.load_active_many(
            (left_product_id, right_product_id)
        )
        left_attributes = await self.attributes.load_active(
            left_product_id, left_registry
        )
        right_attributes = await self.attributes.load_active(
            right_product_id, right_registry
        )
        if left_attributes is None or right_attributes is None:
            raise LookupError("product not found")

        left = MatchCandidate(
            attributes=left_attributes,
            identifiers=identifier_map[left_product_id],
        )
        right = MatchCandidate(
            attributes=right_attributes,
            identifiers=identifier_map[right_product_id],
        )

        return match_product(left, right, policy=resolved_policy)
