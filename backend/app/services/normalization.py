"""Normalization orchestration and atomic generation activation.

The service composes existing domain functions and A2.6.3 repositories. It owns
the transaction (including the generation compare-and-swap) and invalidates
caches only after a successful commit. Callers must not invoke it inside a
larger unit of work: the commit covers the whole supplied session transaction.

Retailer-text extraction is deliberately out of scope: v1 reads explicit
product fields and an explicit ``attributes`` convention. Listings are loaded
for provenance completeness but their free text is not parsed yet.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Protocol
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.keys import PRODUCT_LIST_PREFIX, product_item
from app.cache.service import CacheService, NullCache
from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeObservation,
)
from app.domain.normalization.attributes import (
    AttributeRegistry,
)
from app.domain.normalization.identifiers import (
    Gtin,
    GtinClaim,
    GtinRole,
    IdentifierScheme,
    InvalidIdentifier,
    Mpn,
    MpnClaim,
)
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.values import (
    Evidence,
    SourceKind,
    SourceRef,
    ValueState,
)
from app.models import Product, ProductListing
from app.repositories.attribute_evidence import AttributeEvidenceRepository
from app.repositories.product_identifier import ProductIdentifierRepository
from app.repositories.product_normalization import ProductNormalizationRepository
from app.services.extraction_candidate import interpret_attribute
from app.services.registries import (
    CATEGORY_REGISTRIES,
    UnsupportedCategoryError,
    resolve_attribute_registry,
)

__all__ = [
    "CATEGORY_REGISTRIES",
    "NORMALIZATION_RULES_RANKS",
    "NORMALIZATION_VERSION",
    "ConcurrentNormalizationError",
    "NormalizationResult",
    "NormalizationService",
    "RankDowngradeAuthorizer",
    "RankDowngradeDenied",
    "UnsupportedCategoryError",
    "resolve_attribute_registry",
    "rules_rank_for",
]

NORMALIZATION_VERSION = "1"

# Explicit rank registry: never derived from version string ordering.
NORMALIZATION_RULES_RANKS = MappingProxyType({"1": 1})


def rules_rank_for(version: str) -> int:
    """Return the explicit rules rank for a normalization version."""
    try:
        return NORMALIZATION_RULES_RANKS[version]
    except KeyError as exc:
        raise ValueError(
            f"no rules rank configured for normalization version: {version!r}"
        ) from exc


class ConcurrentNormalizationError(RuntimeError):
    """Raised when the generation compare-and-swap loses.

    Carries safe context so a caller can decide whether to retry.
    """

    def __init__(
        self,
        product_id: UUID,
        observed_generation: int,
        current_generation: int | None,
    ):
        self.product_id = product_id
        self.observed_generation = observed_generation
        self.current_generation = current_generation
        super().__init__(
            "normalization generation changed for "
            f"{product_id}: observed {observed_generation}, "
            f"current {current_generation}"
        )


class RankDowngradeDenied(PermissionError):
    """Raised when a lower rules rank is attempted without authorization."""

    def __init__(self, product_id: UUID, current_rank: int, requested_rank: int):
        self.product_id = product_id
        self.current_rank = current_rank
        self.requested_rank = requested_rank
        super().__init__(
            f"rules rank downgrade denied for {product_id}: "
            f"{current_rank} -> {requested_rank}"
        )


class RankDowngradeAuthorizer(Protocol):
    """Trusted capability consulted only for an explicit rank downgrade."""

    def authorize(
        self,
        *,
        product_id: UUID,
        current_rank: int,
        requested_rank: int,
    ) -> bool: ...


@dataclass(frozen=True, slots=True)
class NormalizationResult:
    product_id: UUID
    generation: int
    rules_rank: int
    normalization_version: str
    attribute_keys: tuple[AttributeKey, ...]
    gtin_claim_count: int
    mpn_claim_count: int
    rejected_identifier_count: int
    listing_ids: tuple[UUID, ...]


def _attribute_observations(
    product: Product,
    listings: tuple[ProductListing, ...],
    registry: AttributeRegistry,
) -> tuple[Evidence[AttributeObservation], ...]:
    observations: list[Evidence[AttributeObservation]] = []

    def add(key_text: str, raw: object, field: str) -> None:
        try:
            key = AttributeKey(key_text)
        except (TypeError, ValueError):
            return
        definition = registry.get(key)
        if definition is None:
            return
        value = interpret_attribute(definition, raw)
        if value is None:
            return
        observations.append(
            Evidence(
                value=value,
                state=ValueState.EXPLICIT,
                source=SourceRef(SourceKind.PRODUCT_FIELD, field),
            )
        )

    add("brand", product.brand, "brand")
    add("model_number", product.model_number, "model_number")

    raw_attributes = product.attributes or {}
    for key_text, raw in raw_attributes.items():
        if key_text == "identifiers":
            continue
        add(key_text, raw, f"attributes.{key_text}")

    # Listings are part of the loaded source bundle; their free text is not
    # parsed in v1 (retailer extraction is a later stage).
    _ = listings

    return tuple(observations)


def _identifier_claims(
    product: Product,
) -> tuple[
    tuple[GtinClaim, ...],
    tuple[MpnClaim, ...],
    tuple[Evidence[InvalidIdentifier], ...],
]:
    raw = (product.attributes or {}).get("identifiers")
    if not isinstance(raw, list):
        return (), (), ()

    source = SourceRef(SourceKind.PRODUCT_FIELD, "attributes.identifiers")
    gtin_claims: list[GtinClaim] = []
    mpn_claims: list[MpnClaim] = []
    rejected: list[Evidence[InvalidIdentifier]] = []

    for item in raw:
        if not isinstance(item, dict):
            continue
        scheme = item.get("scheme")
        value = item.get("value")

        if scheme == "gtin":
            if not isinstance(value, str):
                continue
            try:
                gtin = Gtin.parse(value)
                role = GtinRole(item.get("role", "unit"))
            except ValueError as exc:
                rejected.append(
                    Evidence(
                        value=InvalidIdentifier(IdentifierScheme.GTIN, value, str(exc)),
                        state=ValueState.UNKNOWN,
                        source=source,
                    )
                )
                continue
            gtin_claims.append(
                GtinClaim(
                    gtin,
                    role,
                    (Evidence(value=gtin, state=ValueState.EXPLICIT, source=source),),
                )
            )

        elif scheme == "mpn":
            if not isinstance(value, str) or not value.strip():
                continue
            manufacturer = item.get("manufacturer")
            if manufacturer is not None and not isinstance(manufacturer, str):
                continue
            mpn = Mpn(value, manufacturer)
            mpn_claims.append(
                MpnClaim(
                    mpn,
                    (Evidence(value=mpn, state=ValueState.EXPLICIT, source=source),),
                )
            )

    return tuple(gtin_claims), tuple(mpn_claims), tuple(rejected)


class NormalizationService:
    """Orchestrates normalization for one product in one transaction."""

    def __init__(
        self,
        session: AsyncSession,
        cache: CacheService | None = None,
    ):
        self.session = session
        self.cache = cache or NullCache()

    async def _activate(
        self,
        product_id: UUID,
        observed_generation: int,
        rules_rank: int,
        normalization_version: str,
    ) -> int:
        """Compare-and-swap the product generation. Returns the new value."""
        result = await self.session.execute(
            update(Product)
            .where(
                Product.id == product_id,
                Product.normalization_generation == observed_generation,
            )
            .values(
                normalization_generation=observed_generation + 1,
                normalization_rules_rank=rules_rank,
                normalization_version=normalization_version,
                normalized_at=datetime.now(UTC),
            )
            .returning(Product.normalization_generation)
        )
        new_generation = result.scalar_one_or_none()
        if new_generation is None:
            current = await self.session.scalar(
                select(Product.normalization_generation).where(Product.id == product_id)
            )
            raise ConcurrentNormalizationError(product_id, observed_generation, current)
        return new_generation

    async def normalize_product(
        self,
        product_id: UUID,
        *,
        normalization_version: str = NORMALIZATION_VERSION,
        downgrade_authorizer: RankDowngradeAuthorizer | None = None,
    ) -> NormalizationResult:
        if not isinstance(product_id, UUID):
            raise TypeError("product_id must be a UUID")

        rules_rank = rules_rank_for(normalization_version)

        product_repository = ProductNormalizationRepository(self.session)
        product = await product_repository.get(product_id)
        if product is None:
            raise LookupError(f"product not found: {product_id}")

        registry = resolve_attribute_registry(product.category)

        listings = tuple(
            (
                await self.session.execute(
                    select(ProductListing).where(
                        ProductListing.product_id == product_id
                    )
                )
            )
            .scalars()
            .all()
        )

        observations = _attribute_observations(product, listings, registry)
        gtin_claims, mpn_claims, rejected = _identifier_claims(product)

        observed_generation = product.normalization_generation
        current_rank = product.normalization_rules_rank

        if rules_rank < current_rank:
            authorized = downgrade_authorizer is not None and (
                downgrade_authorizer.authorize(
                    product_id=product_id,
                    current_rank=current_rank,
                    requested_rank=rules_rank,
                )
            )
            if not authorized:
                raise RankDowngradeDenied(product_id, current_rank, rules_rank)

        normalized_name = NormalizedText(product.name).match_key
        normalized_brand = (
            NormalizedText(product.brand).match_key if product.brand else None
        )
        manufacturer = (
            product.attributes.get("manufacturer")
            if isinstance(product.attributes, dict)
            else None
        )
        if not isinstance(manufacturer, str):
            manufacturer = None

        try:
            generation = await self._activate(
                product_id,
                observed_generation,
                rules_rank,
                normalization_version,
            )

            await product_repository.update_metadata(
                product_id,
                normalization_version=normalization_version,
                rules_rank=rules_rank,
                normalized_name=normalized_name,
                normalized_brand=normalized_brand,
                manufacturer=manufacturer,
                normalized_at=datetime.now(UTC),
            )

            attribute_repository = AttributeEvidenceRepository(self.session)
            for observation in observations:
                await attribute_repository.record(
                    product_id,
                    observation,
                    generation=generation,
                    normalization_version=normalization_version,
                )

            identifier_repository = ProductIdentifierRepository(self.session)
            for claim in gtin_claims:
                claim_id = await identifier_repository.upsert_gtin_claim(
                    product_id,
                    claim.gtin,
                    claim.role,
                    is_valid=True,
                    normalization_version=normalization_version,
                    generation=generation,
                )
                for claim_evidence in claim.evidence:
                    await identifier_repository.record_evidence(
                        claim_id,
                        state=claim_evidence.state,
                        source=claim_evidence.source,
                        generation=generation,
                    )

            for claim in mpn_claims:
                claim_id = await identifier_repository.upsert_mpn_claim(
                    product_id,
                    claim.mpn,
                    is_valid=True,
                    normalization_version=normalization_version,
                    generation=generation,
                )
                for claim_evidence in claim.evidence:
                    await identifier_repository.record_evidence(
                        claim_id,
                        state=claim_evidence.state,
                        source=claim_evidence.source,
                        generation=generation,
                    )

            for rejected_evidence in rejected:
                await identifier_repository.record_observation(
                    product_id,
                    rejected_evidence.value,
                    source=rejected_evidence.source,
                    generation=generation,
                    normalization_version=normalization_version,
                )

            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        await self.cache.delete(product_item(product_id))
        await self.cache.delete_prefix(PRODUCT_LIST_PREFIX)

        return NormalizationResult(
            product_id=product_id,
            generation=generation,
            rules_rank=rules_rank,
            normalization_version=normalization_version,
            attribute_keys=tuple(
                sorted(
                    {item.value.key for item in observations}, key=lambda key: key.value
                )
            ),
            gtin_claim_count=len(gtin_claims),
            mpn_claim_count=len(mpn_claims),
            rejected_identifier_count=len(rejected),
            listing_ids=tuple(listing.id for listing in listings),
        )
