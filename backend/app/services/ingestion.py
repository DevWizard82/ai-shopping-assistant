"""Retailer ingestion orchestration as a resumable, multi-transaction saga.

Each stage opens its own session/transaction. ``NormalizationService`` keeps
ownership of its own transaction and cache invalidation. The saga is not
atomic; every stage is idempotent and retryable.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cache.keys import (
    LISTING_DISCOVERY_PREFIX,
    LISTING_LIST_PREFIX,
    LISTING_SEARCH_PREFIX,
    PRODUCT_LIST_PREFIX,
    listing_item,
    listing_product,
    product_item,
)
from app.cache.service import CacheService, NullCache
from app.domain.ingestion.extraction import RetailerExtraction
from app.domain.ingestion.fields import FieldStatus
from app.domain.ingestion.fingerprint import content_fingerprint
from app.domain.ingestion.urls import url_identity_key
from app.domain.normalization.identifiers import Gtin, Mpn
from app.domain.pricing import PriceSource
from app.models import (
    IngestionAttempt,
    PriceHistory,
    Product,
    ProductListing,
)
from app.repositories.ingestion_attempt import (
    FingerprintMismatchError,
    IngestionAttemptRepository,
)
from app.repositories.listing_ingestion_decision import (
    ListingIngestionDecisionRepository,
)
from app.repositories.price_history import PriceHistoryRepository
from app.repositories.product_candidate import ProductCandidateRepository
from app.repositories.retailer_observation import (
    PayloadTooLargeError,
    RetailerObservationRepository,
)
from app.services.candidate_matching import (
    CandidateDecision,
    CandidateMatchingService,
)
from app.services.deal_notification import DealNotificationService
from app.services.extraction_candidate import build_extraction_candidate
from app.services.normalization import (
    ConcurrentNormalizationError,
    NormalizationService,
    RankDowngradeDenied,
)
from app.services.registries import (
    UnsupportedCategoryError,
    resolve_attribute_registry,
    resolve_match_policy,
)

__all__ = ["DEFAULT_T3_LEASE_SECONDS", "IngestionResult", "IngestionService"]

DEFAULT_T3_LEASE_SECONDS = 900


@dataclass(frozen=True, slots=True)
class IngestionResult:
    observation_id: UUID | None
    attempt_id: UUID | None
    listing_id: UUID | None
    product_id: UUID | None
    decision: str
    normalized: bool
    matched: bool
    status: str


def _is_present(field) -> bool:
    return field.status is FieldStatus.PRESENT


def _extract_primary_image_url(extraction: RetailerExtraction) -> str | None:
    if not _is_present(extraction.images) or not extraction.images.value:
        return None
    for url in extraction.images.value:
        if isinstance(url, str) and url.startswith(("http://", "https://")):
            return url[:2048]
    return None


def _observation_status(extraction: RetailerExtraction) -> str:
    fields = (
        extraction.title,
        extraction.price,
        extraction.currency,
        extraction.availability,
    )
    if any(field.status is FieldStatus.FAILED for field in fields):
        return "partial"
    return "success"


class IngestionService:
    """Runs T1-T5 for one retailer extraction."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        cache: CacheService | None = None,
    ):
        self.session_factory = session_factory
        self.cache = cache or NullCache()

    async def ingest(
        self,
        retailer_id: UUID,
        extraction: RetailerExtraction,
        *,
        adapter_slug: str,
        processor_version: str,
        category: str,
        retry: bool = False,
    ) -> IngestionResult:
        if not isinstance(retailer_id, UUID):
            raise TypeError("retailer_id must be a UUID")
        if not isinstance(extraction, RetailerExtraction):
            raise TypeError("extraction must be a RetailerExtraction")
        if not isinstance(adapter_slug, str) or not adapter_slug.strip():
            raise ValueError("adapter_slug must be non-empty")
        if not isinstance(processor_version, str) or not processor_version.strip():
            raise ValueError("processor_version must be non-empty")
        if not isinstance(category, str) or not category.strip():
            raise ValueError("category must be non-empty")
        if not isinstance(retry, bool):
            raise TypeError("retry must be a bool")

        # Fail before writing if the category is unsupported.
        resolve_attribute_registry(category)

        (
            observation_id,
            attempt,
            fingerprint_mismatch,
        ) = await self._t1_observe_and_claim(
            retailer_id,
            extraction,
            adapter_slug=adapter_slug,
            processor_version=processor_version,
            retry=retry,
        )

        if fingerprint_mismatch:
            return IngestionResult(
                observation_id,
                None,
                None,
                None,
                "fingerprint_mismatch",
                False,
                False,
                "fingerprint_mismatch",
            )

        if attempt is None:
            return await self._current_outcome(observation_id)

        association = await self._t2_associate(
            attempt,
            retailer_id,
            extraction,
            category=category,
        )
        if association.status != "owned":
            return association

        if association.product_id is None or association.normalized:
            return await self._t5_finalize(attempt, success=True)

        normalized, error = await self._t3_normalize(attempt, association.product_id)
        if normalized:
            return await self._t5_finalize(attempt, success=True)
        if error is not None:
            return await self._t5_finalize(attempt, success=False, error=error)
        return await self._lost_lease(attempt)

    # --- T1 ---------------------------------------------------------------

    async def _t1_observe_and_claim(
        self,
        retailer_id: UUID,
        extraction: RetailerExtraction,
        *,
        adapter_slug: str,
        processor_version: str,
        retry: bool,
    ) -> tuple[UUID, IngestionAttempt | None, bool]:
        async with self.session_factory() as session:
            observations = RetailerObservationRepository(session)
            status = _observation_status(extraction)
            try:
                observation = await observations.record(
                    retailer_id,
                    source_kind=f"adapter:{adapter_slug}"[:30],
                    source_url=extraction.source_url,
                    observed_at=extraction.observed_at,
                    status=status,
                    raw_payload=extraction.raw_payload,
                    retailer_external_id=extraction.retailer_sku,
                )
            except PayloadTooLargeError as error:
                observation = await observations.record(
                    retailer_id,
                    source_kind=f"adapter:{adapter_slug}"[:30],
                    source_url=extraction.source_url,
                    observed_at=extraction.observed_at,
                    status="oversized",
                    raw_payload=None,
                    retailer_external_id=extraction.retailer_sku,
                    content_hash=error.content_hash,
                    payload_size_bytes=error.payload_size_bytes,
                )

            try:
                attempt = await IngestionAttemptRepository(session).claim(
                    observation.id,
                    processor_version,
                    retry=retry,
                    extraction_fingerprint=content_fingerprint(extraction),
                )
            except FingerprintMismatchError:
                await session.rollback()
                return observation.id, None, True
            await session.commit()
            return observation.id, attempt, False

    async def _current_outcome(self, observation_id: UUID) -> IngestionResult:
        async with self.session_factory() as session:
            attempt = await session.scalar(
                select(IngestionAttempt)
                .where(IngestionAttempt.observation_id == observation_id)
                .order_by(IngestionAttempt.created_at.desc())
                .limit(1)
            )
            if attempt is None:
                return IngestionResult(
                    observation_id,
                    None,
                    None,
                    None,
                    "in_progress",
                    False,
                    False,
                    "in_progress",
                )

            decision = await ListingIngestionDecisionRepository(session).get_by_attempt(
                attempt.id
            )
            if attempt.status == "succeeded" and decision is not None:
                return IngestionResult(
                    observation_id,
                    attempt.id,
                    decision.listing_id,
                    decision.product_id,
                    decision.outcome,
                    attempt.normalization_completed,
                    False,
                    "succeeded",
                )
            if attempt.status == "processing":
                return IngestionResult(
                    observation_id,
                    attempt.id,
                    decision.listing_id if decision else None,
                    decision.product_id if decision else None,
                    decision.outcome if decision else "in_progress",
                    False,
                    False,
                    "in_progress",
                )
            return IngestionResult(
                observation_id,
                attempt.id,
                decision.listing_id if decision else None,
                decision.product_id if decision else None,
                decision.outcome if decision else "failed",
                False,
                False,
                attempt.status,
            )

    # --- T2 ---------------------------------------------------------------

    async def _t2_associate(
        self,
        attempt: IngestionAttempt,
        retailer_id: UUID,
        extraction: RetailerExtraction,
        *,
        category: str,
    ) -> IngestionResult:
        async with self.session_factory() as session:
            attempts = IngestionAttemptRepository(session)
            locked = await attempts.lock_owned(
                attempt.id,
                worker_token=attempt.worker_token,
                claim_generation=attempt.claim_generation,
            )
            if locked is None:
                return self._lost_lease_result(attempt)

            decisions = ListingIngestionDecisionRepository(session)
            existing = await decisions.get_by_attempt(attempt.id)
            if existing is not None:
                if locked.stage == "association":
                    target = (
                        "finalization"
                        if existing.product_id is None
                        else "normalization"
                    )
                    await attempts.advance_stage(
                        attempt.id,
                        worker_token=attempt.worker_token,
                        claim_generation=attempt.claim_generation,
                        stage=target,
                    )
                if not await attempts.owns(
                    attempt.id,
                    worker_token=attempt.worker_token,
                    claim_generation=attempt.claim_generation,
                ):
                    await session.rollback()
                    return self._lost_lease_result(attempt)

                normalized = locked.normalization_completed
                result = IngestionResult(
                    attempt.observation_id,
                    attempt.id,
                    existing.listing_id,
                    existing.product_id,
                    existing.outcome,
                    normalized,
                    False,
                    "owned",
                )
                await session.commit()
                return result

            (
                listing,
                product,
                outcome,
                explanation,
                candidate_summary,
            ) = await self._resolve_listing(
                session,
                retailer_id,
                extraction,
                category=category,
                observation_id=attempt.observation_id,
            )

            if listing is not None:
                await self._apply_price(
                    session,
                    listing,
                    extraction,
                    attempt.observation_id,
                )

            listing_id = listing.id if listing is not None else None
            product_id = product.id if product is not None else None

            decision_signals: dict[str, object] = {"source_url": extraction.source_url}
            if candidate_summary is not None:
                decision_signals["candidate"] = candidate_summary

            await decisions.record(
                attempt.id,
                outcome=outcome,
                listing_id=listing_id,
                product_id=product_id,
                explanation=explanation,
                signals=decision_signals,
            )
            await attempts.advance_stage(
                attempt.id,
                worker_token=attempt.worker_token,
                claim_generation=attempt.claim_generation,
                stage=("finalization" if product_id is None else "normalization"),
            )

            if not await attempts.owns(
                attempt.id,
                worker_token=attempt.worker_token,
                claim_generation=attempt.claim_generation,
            ):
                await session.rollback()
                return self._lost_lease_result(attempt)

            await session.commit()

        await self._invalidate_listing_cache(listing_id, product_id)
        return IngestionResult(
            attempt.observation_id,
            attempt.id,
            listing_id,
            product_id,
            outcome,
            False,
            False,
            "owned",
        )

    async def _candidate_association(
        self,
        session: AsyncSession,
        extraction: RetailerExtraction,
        category: str,
    ) -> tuple[Product | None, dict]:
        """Run bounded candidate matching. Returns (product, summary)."""
        registry = resolve_attribute_registry(category)
        candidate = build_extraction_candidate(extraction, registry)

        gtins = []
        if _is_present(extraction.gtin):
            try:
                gtins.append(Gtin.parse(extraction.gtin.value))
            except ValueError:
                pass

        mpns = []
        if _is_present(extraction.mpn) and extraction.mpn.value.strip():
            manufacturer = (
                extraction.brand.value if _is_present(extraction.brand) else None
            )
            mpns.append(Mpn(extraction.mpn.value, manufacturer))

        discovery = await ProductCandidateRepository(session).discover(
            gtins=gtins, mpns=mpns
        )
        decision = await CandidateMatchingService(session).decide(
            candidate,
            discovery,
            policy=resolve_match_policy(category),
        )

        summary = {
            "candidate_decision": decision.decision.value,
            "matched_product_id": (
                str(decision.matched_product_id)
                if decision.matched_product_id is not None
                else None
            ),
            "overflowed": decision.overflowed,
            "evaluations": [
                {
                    "product_id": str(item.product_id),
                    "classification": item.classification.value,
                    "relation": item.relation.value,
                    "family_outcome": item.family_outcome.value,
                    "variant_outcome": (
                        item.variant_outcome.value
                        if item.variant_outcome is not None
                        else None
                    ),
                }
                for item in decision.evaluations
            ],
        }

        if decision.decision is not CandidateDecision.MATCHED:
            return None, summary

        product = await session.get(Product, decision.matched_product_id)
        if product is None or product.status != "active":
            summary["candidate_decision"] = CandidateDecision.NEEDS_REVIEW.value
            summary["matched_product_id"] = None
            summary["reason"] = "matched_product_unavailable"
            return None, summary

        return product, summary

    async def _create_listing(
        self,
        session: AsyncSession,
        retailer_id: UUID,
        product: Product,
        extraction: RetailerExtraction,
        sku: str | None,
        url_key: str,
        observation_id: UUID,
        category: str,
    ) -> ProductListing:
        price = extraction.price.value
        values = {
            "product_id": product.id,
            "retailer_id": retailer_id,
            "external_id": sku,
            "title": (
                extraction.title.value
                if _is_present(extraction.title)
                else "Unknown product"
            ),
            "brand": (
                extraction.brand.value if _is_present(extraction.brand) else None
            ),
            "category": category,
            "url": extraction.source_url,
            "url_key": url_key,
            "image_url": _extract_primary_image_url(extraction),
            "price": price.amount,
            "currency": price.currency,
            "availability": (
                extraction.availability.value
                if _is_present(extraction.availability)
                else "unknown"
            ),
            "last_checked_at": extraction.observed_at,
        }
        listing_id = await session.scalar(
            pg_insert(ProductListing)
            .values(**values)
            .on_conflict_do_nothing()
            .returning(ProductListing.id)
        )
        if listing_id is None:
            winner = await self._find_listing(session, retailer_id, sku, url_key)
            if winner is None:
                raise RuntimeError("listing identity race could not be resolved")
            return winner

        listing = await session.get(ProductListing, listing_id)
        await self._record_price_observation(
            session, listing, extraction, observation_id
        )
        return listing

    async def _find_listing(
        self,
        session: AsyncSession,
        retailer_id: UUID,
        sku: str | None,
        url_key: str,
    ) -> ProductListing | None:
        if sku is not None:
            found = await session.scalar(
                select(ProductListing)
                .where(
                    ProductListing.retailer_id == retailer_id,
                    ProductListing.external_id == sku,
                )
                .with_for_update()
            )
            if found is not None:
                return found
        return await session.scalar(
            select(ProductListing)
            .where(
                ProductListing.retailer_id == retailer_id,
                ProductListing.url_key == url_key,
            )
            .with_for_update()
        )

    async def _resolve_listing(
        self,
        session: AsyncSession,
        retailer_id: UUID,
        extraction: RetailerExtraction,
        *,
        category: str,
        observation_id: UUID,
    ) -> tuple[
        ProductListing | None,
        Product | None,
        str,
        str,
        dict | None,
    ]:
        sku = extraction.retailer_sku
        url_key = url_identity_key(extraction.source_url)

        listing = None
        if sku is not None:
            listing = await session.scalar(
                select(ProductListing)
                .where(
                    ProductListing.retailer_id == retailer_id,
                    ProductListing.external_id == sku,
                )
                .with_for_update()
            )

        url_listing = await session.scalar(
            select(ProductListing)
            .where(
                ProductListing.retailer_id == retailer_id,
                ProductListing.url_key == url_key,
            )
            .with_for_update()
        )

        if listing is not None:
            product = await session.get(Product, listing.product_id)
            if listing.product_id is not None and product is None:
                return listing, None, "needs_review", "listing product is missing", None
            if url_listing is not None and url_listing.id != listing.id:
                return (
                    listing,
                    product,
                    "needs_review",
                    "SKU and URL resolve to different listings",
                    None,
                )
            if listing.url_key != url_key or listing.url != extraction.source_url:
                listing.url = extraction.source_url
                listing.url_key = url_key
            self._update_listing_metadata(listing, extraction, category)
            return listing, product, "attached", "matched by retailer SKU", None

        if url_listing is not None:
            product = await session.get(Product, url_listing.product_id)
            if url_listing.product_id is not None and product is None:
                return (
                    url_listing,
                    None,
                    "needs_review",
                    "listing product is missing",
                    None,
                )

            if sku is not None:
                if (
                    url_listing.external_id is not None
                    and url_listing.external_id != sku
                ):
                    return (
                        url_listing,
                        product,
                        "needs_review",
                        "URL listing has a different SKU",
                        None,
                    )
                if url_listing.external_id is None:
                    try:
                        # A savepoint keeps the outer T2 transaction usable
                        # after a unique violation on the SKU assignment.
                        async with session.begin_nested():
                            updated = await session.execute(
                                update(ProductListing)
                                .where(
                                    ProductListing.id == url_listing.id,
                                    ProductListing.external_id.is_(None),
                                )
                                .values(external_id=sku)
                                .returning(ProductListing.id)
                            )
                            if updated.scalar_one_or_none() is None:
                                return (
                                    url_listing,
                                    product,
                                    "needs_review",
                                    "SKU was claimed concurrently",
                                    None,
                                )
                    except IntegrityError:
                        return (
                            url_listing,
                            product,
                            "needs_review",
                            "SKU belongs to another listing",
                            None,
                        )
                    await session.refresh(url_listing)
                    self._update_listing_metadata(url_listing, extraction, category)
            return url_listing, product, "attached", "matched by URL identity", None

        price_field = extraction.price
        if not _is_present(price_field):
            return None, None, "skipped", "no usable price for a new listing", None

        candidate_product, candidate_summary = await self._candidate_association(
            session, extraction, category
        )

        if candidate_product is not None:
            listing = await self._create_listing(
                session,
                retailer_id,
                candidate_product,
                extraction,
                sku,
                url_key,
                observation_id,
                category,
            )
            if listing.product_id != candidate_product.id:
                if listing.product_id is None:
                    candidate_summary["candidate_decision"] = (
                        CandidateDecision.NEEDS_REVIEW.value
                    )
                    candidate_summary["matched_product_id"] = None
                    candidate_summary["reason"] = "listing_identity_is_unassociated"
                    return (
                        listing,
                        None,
                        "needs_review",
                        "listing identity belongs to an unassociated retailer listing",
                        candidate_summary,
                    )
                owner = await session.get(Product, listing.product_id)
                if owner is None:
                    raise RuntimeError(
                        "listing identity resolved to an unresolvable product"
                    )
                candidate_summary["candidate_decision"] = (
                    CandidateDecision.NEEDS_REVIEW.value
                )
                candidate_summary["matched_product_id"] = None
                candidate_summary["reason"] = (
                    "listing_identity_resolved_to_other_product"
                )
                return (
                    listing,
                    owner,
                    "needs_review",
                    "listing identity resolved to another product",
                    candidate_summary,
                )
            return (
                listing,
                candidate_product,
                "attached",
                "candidate matching authorized association",
                candidate_summary,
            )

        outcome = "provisional"
        if (
            candidate_summary is not None
            and candidate_summary.get("candidate_decision") == "needs_review"
        ):
            outcome = "needs_review"

        values = {
            "product_id": None,
            "retailer_id": retailer_id,
            "external_id": sku,
            "title": (
                extraction.title.value
                if _is_present(extraction.title)
                else "Unknown product"
            ),
            "brand": (
                extraction.brand.value if _is_present(extraction.brand) else None
            ),
            "category": category,
            "url": extraction.source_url,
            "url_key": url_key,
            "image_url": _extract_primary_image_url(extraction),
            "price": price_field.value.amount,
            "currency": price_field.value.currency,
            "availability": (
                extraction.availability.value
                if _is_present(extraction.availability)
                else "unknown"
            ),
            "last_checked_at": extraction.observed_at,
        }
        listing_id = await session.scalar(
            pg_insert(ProductListing)
            .values(**values)
            .on_conflict_do_nothing()
            .returning(ProductListing.id)
        )
        if listing_id is None:
            winner = await self._find_listing(session, retailer_id, sku, url_key)
            if winner is None:
                raise RuntimeError("listing identity race could not be resolved")

            product = (
                await session.get(Product, winner.product_id)
                if winner.product_id is not None
                else None
            )
            return (
                winner,
                product,
                "attached",
                "listing created concurrently",
                candidate_summary,
            )

        listing = await session.get(ProductListing, listing_id)
        await self._record_price_observation(
            session, listing, extraction, observation_id
        )
        return (
            listing,
            None,
            outcome,
            "no existing product could be safely attached",
            candidate_summary,
        )

    @staticmethod
    def _update_listing_metadata(
        listing: ProductListing,
        extraction: RetailerExtraction,
        category: str,
    ) -> None:
        if _is_present(extraction.title):
            listing.title = extraction.title.value
        if _is_present(extraction.brand):
            listing.brand = extraction.brand.value
        listing.category = category

    def _product_attributes(self, extraction: RetailerExtraction) -> dict:
        attributes: dict[str, object] = {}
        for key, field in extraction.model_attributes.items():
            if _is_present(field):
                attributes[key] = field.value

        identifiers: list[dict[str, object]] = []
        if _is_present(extraction.gtin):
            identifiers.append({"scheme": "gtin", "value": extraction.gtin.value})
        if _is_present(extraction.mpn):
            identifiers.append(
                {
                    "scheme": "mpn",
                    "value": extraction.mpn.value,
                    "manufacturer": (
                        extraction.brand.value
                        if _is_present(extraction.brand)
                        else None
                    ),
                }
            )
        if identifiers:
            attributes["identifiers"] = identifiers
        return attributes

    async def _apply_price(
        self,
        session: AsyncSession,
        listing: ProductListing,
        extraction: RetailerExtraction,
        observation_id: UUID,
    ) -> None:
        if _is_present(extraction.availability):
            listing.availability = extraction.availability.value
        image_url = _extract_primary_image_url(extraction)
        if image_url is not None:
            listing.image_url = image_url
        listing.last_checked_at = extraction.observed_at

        price_field = extraction.price
        if not _is_present(price_field):
            return

        previous_price = listing.price
        previous_currency = listing.currency
        amount = price_field.value.amount
        currency = price_field.value.currency
        if listing.price == amount and listing.currency == currency:
            return

        listing.price = amount
        listing.currency = currency
        price_history = await self._record_price_observation(
            session, listing, extraction, observation_id
        )
        await DealNotificationService(session).record_price_drop(
            listing,
            price_history,
            previous_price=previous_price,
            previous_currency=previous_currency,
        )

    async def _record_price_observation(
        self,
        session: AsyncSession,
        listing: ProductListing,
        extraction: RetailerExtraction,
        observation_id: UUID,
    ) -> PriceHistory:
        availability = (
            extraction.availability.value
            if _is_present(extraction.availability)
            else listing.availability
        )
        return await PriceHistoryRepository(session).create_observation(
            listing,
            price=listing.price,
            currency=listing.currency,
            observed_at=extraction.observed_at,
            source_kind=PriceSource.RETAILER_INGESTION,
            source_reference=str(observation_id),
            retailer_observation_id=observation_id,
            availability=availability,
            condition=listing.condition,
        )

    async def _invalidate_listing_cache(
        self,
        listing_id: UUID | None,
        product_id: UUID | None,
    ) -> None:
        if listing_id is not None:
            await self.cache.delete(listing_item(listing_id))
            await self.cache.delete_prefix(LISTING_LIST_PREFIX)
            await self.cache.delete_prefix(LISTING_SEARCH_PREFIX)
            await self.cache.delete_prefix(LISTING_DISCOVERY_PREFIX)
            if product_id is not None:
                await self.cache.delete(listing_product(product_id))
        if product_id is not None:
            await self.cache.delete(product_item(product_id))
            await self.cache.delete_prefix(PRODUCT_LIST_PREFIX)

    # --- T3 ---------------------------------------------------------------

    async def _t3_normalize(
        self,
        attempt: IngestionAttempt,
        product_id: UUID | None,
    ) -> tuple[bool, str | None]:
        if product_id is None:
            return False, "no product was associated for normalization"

        async with self.session_factory() as session:
            renewed = await IngestionAttemptRepository(session).renew(
                attempt.id,
                worker_token=attempt.worker_token,
                claim_generation=attempt.claim_generation,
                lease_seconds=DEFAULT_T3_LEASE_SECONDS,
            )
            await session.commit()
        if renewed is None:
            return False, None

        try:
            async with self.session_factory() as session:
                await NormalizationService(session, self.cache).normalize_product(
                    product_id
                )
        except (
            UnsupportedCategoryError,
            RankDowngradeDenied,
            ConcurrentNormalizationError,
            LookupError,
            ValueError,
        ) as exc:
            return False, f"{type(exc).__name__}: {exc}"

        async with self.session_factory() as session:
            attempts = IngestionAttemptRepository(session)
            completed = await attempts.complete_normalization(
                attempt.id,
                worker_token=attempt.worker_token,
                claim_generation=attempt.claim_generation,
            )
            if completed is None:
                await session.rollback()
                return False, None
            await session.commit()
        return True, None

    # --- T5 ---------------------------------------------------------------

    async def _t5_finalize(
        self,
        attempt: IngestionAttempt,
        *,
        success: bool,
        error: str | None = None,
    ) -> IngestionResult:
        async with self.session_factory() as session:
            attempts = IngestionAttemptRepository(session)
            locked = await attempts.lock_owned(
                attempt.id,
                worker_token=attempt.worker_token,
                claim_generation=attempt.claim_generation,
            )
            if locked is None:
                return self._lost_lease_result(attempt)

            decisions = ListingIngestionDecisionRepository(session)
            decision = await decisions.get_by_attempt(attempt.id)

            decision_outcome = (
                decision.outcome
                if decision is not None
                else ("failed" if not success else "skipped")
            )
            listing_id = decision.listing_id if decision is not None else None
            product_id = decision.product_id if decision is not None else None
            normalization_completed = locked.normalization_completed

            finished = await attempts.finish(
                attempt.id,
                worker_token=attempt.worker_token,
                claim_generation=attempt.claim_generation,
                status="succeeded" if success else "failed",
                error=error,
            )
            await session.commit()

        if finished is None:
            return self._lost_lease_result(attempt)
        return IngestionResult(
            attempt.observation_id,
            attempt.id,
            listing_id,
            product_id,
            decision_outcome,
            normalization_completed,
            False,
            "succeeded" if success else "failed",
        )

    # --- Shared results ---------------------------------------------------

    def _lost_lease_result(self, attempt: IngestionAttempt) -> IngestionResult:
        return IngestionResult(
            attempt.observation_id,
            attempt.id,
            None,
            None,
            "in_progress",
            False,
            False,
            "in_progress",
        )

    async def _lost_lease(self, attempt: IngestionAttempt) -> IngestionResult:
        return self._lost_lease_result(attempt)
