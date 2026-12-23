"""Application-level orchestration for retailer search and ingestion.

Thin layer: it resolves a retailer's persisted adapter, calls the adapter
protocol, and hands each extraction to ``IngestionService``. It never persists
observations or duplicates ingestion responsibilities.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cache.service import CacheService
from app.domain.ingestion.extraction import RetailerExtraction
from app.domain.ingestion.search import (
    SearchCriteria,
    SearchHit,
    validate_search_limit,
)
from app.domain.ingestion.urls import canonicalize_url
from app.integrations.retailer import AdapterRegistry, RetailerAdapter
from app.repositories import RetailerRepository
from app.services.ingestion import IngestionResult, IngestionService
from app.services.registries import resolve_attribute_registry

__all__ = [
    "INGESTION_PROCESSOR_VERSION",
    "MAX_INGESTION_BATCH",
    "RetailerAdapterNotConfiguredError",
    "RetailerIngestionBatchResult",
    "RetailerIngestionItem",
    "RetailerIntegrationService",
    "RetailerNotFoundError",
    "RetailerSearchError",
]

logger = logging.getLogger(__name__)

INGESTION_PROCESSOR_VERSION = "1"
MAX_INGESTION_BATCH = 10


class RetailerNotFoundError(LookupError):
    """Raised when the retailer id does not exist."""


class RetailerAdapterNotConfiguredError(LookupError):
    """Raised when a retailer has no persisted adapter slug."""


class RetailerSearchError(RuntimeError):
    """Raised when the adapter search fails."""


@dataclass(frozen=True, slots=True)
class RetailerIngestionItem:
    url: str
    status: str  # succeeded | in_progress | failed
    result: IngestionResult | None
    error: str | None


@dataclass(frozen=True, slots=True)
class RetailerIngestionBatchResult:
    retailer_id: UUID
    adapter_slug: str
    items: tuple[RetailerIngestionItem, ...]

    @property
    def succeeded(self) -> int:
        return sum(1 for item in self.items if item.status == "succeeded")

    @property
    def failed(self) -> int:
        return sum(1 for item in self.items if item.status == "failed")


def _dedupe_hits(hits: tuple[SearchHit, ...]) -> tuple[SearchHit, ...]:
    """Canonical-URL deduplication preserving the first occurrence."""
    seen: set[str] = set()
    unique: list[SearchHit] = []
    for hit in hits:
        key = canonicalize_url(hit.url)
        if key in seen:
            continue
        seen.add(key)
        unique.append(hit)
    return tuple(unique)


class RetailerIntegrationService:
    """Resolves a retailer adapter and orchestrates search/ingestion."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        registry: AdapterRegistry,
        cache: CacheService | None = None,
        *,
        processor_version: str = INGESTION_PROCESSOR_VERSION,
    ):
        if not isinstance(registry, AdapterRegistry):
            raise TypeError("registry must be an AdapterRegistry")
        if not isinstance(processor_version, str) or not processor_version.strip():
            raise ValueError("processor_version must be non-empty")

        self.session_factory = session_factory
        self.registry = registry
        self.ingestion = IngestionService(session_factory, cache)
        self.processor_version = processor_version.strip()

    async def _resolve_adapter(
        self,
        retailer_id: UUID,
    ) -> tuple[UUID, str, RetailerAdapter]:
        if not isinstance(retailer_id, UUID):
            raise TypeError("retailer_id must be a UUID")

        async with self.session_factory() as session:
            retailer = await RetailerRepository(session).get_by_id(retailer_id)

        if retailer is None:
            raise RetailerNotFoundError(f"retailer not found: {retailer_id}")
        if retailer.adapter_slug is None:
            raise RetailerAdapterNotConfiguredError(
                f"retailer has no adapter configured: {retailer_id}"
            )

        adapter = self.registry.resolve(retailer.adapter_slug)
        return retailer.id, retailer.adapter_slug, adapter

    async def search(
        self,
        retailer_id: UUID,
        criteria: SearchCriteria,
        *,
        limit: int = 20,
    ) -> tuple[SearchHit, ...]:
        """Search a retailer. Read-only: no observations or attempts."""
        if not isinstance(criteria, SearchCriteria):
            raise TypeError("criteria must be SearchCriteria")
        validate_search_limit(limit)
        _, _, adapter = await self._resolve_adapter(retailer_id)

        try:
            hits = await adapter.search(criteria, limit=limit)
        except Exception as exc:
            logger.warning(
                "retailer search failed (%s)", type(exc).__name__, exc_info=True
            )
            raise RetailerSearchError("retailer search failed") from exc

        frozen = tuple(hits)
        for hit in frozen:
            if not isinstance(hit, SearchHit):
                raise TypeError("adapter search must return SearchHit values")

        return _dedupe_hits(frozen)

    async def ingest_hits(
        self,
        retailer_id: UUID,
        hits: tuple[SearchHit, ...],
        *,
        category: str,
    ) -> RetailerIngestionBatchResult:
        """Fetch and ingest selected hits independently (max 10 unique URLs)."""
        retailer, slug, adapter = await self._resolve_adapter(retailer_id)
        resolve_attribute_registry(category)

        try:
            selected = _dedupe_hits(tuple(hits))
        except TypeError as exc:
            raise TypeError("hits must be an iterable of SearchHit") from exc
        for hit in selected:
            if not isinstance(hit, SearchHit):
                raise TypeError("hits must contain SearchHit values")

        if len(selected) > MAX_INGESTION_BATCH:
            raise ValueError(
                f"at most {MAX_INGESTION_BATCH} unique hits may be ingested per batch"
            )

        items: list[RetailerIngestionItem] = []
        for hit in selected:
            try:
                extraction = await adapter.fetch(hit)
            except Exception as exc:
                logger.warning(
                    "retailer fetch failed (%s)",
                    type(exc).__name__,
                    exc_info=True,
                )
                items.append(
                    RetailerIngestionItem(
                        hit.url, "failed", None, "adapter_fetch_failed"
                    )
                )
                continue

            if not isinstance(extraction, RetailerExtraction):
                raise TypeError("adapter fetch must return RetailerExtraction")

            try:
                result = await self.ingestion.ingest(
                    retailer,
                    extraction,
                    adapter_slug=slug,
                    processor_version=self.processor_version,
                    category=category,
                )
            except Exception as exc:
                logger.warning(
                    "ingestion failed (%s)",
                    type(exc).__name__,
                    exc_info=True,
                )
                items.append(
                    RetailerIngestionItem(hit.url, "failed", None, "ingestion_failed")
                )
                continue

            if result.status == "succeeded":
                status = "succeeded"
            elif result.status == "in_progress":
                status = "in_progress"
            else:
                status = "failed"

            items.append(
                RetailerIngestionItem(
                    hit.url,
                    status,
                    result,
                    None if status == "succeeded" else result.status,
                )
            )

        return RetailerIngestionBatchResult(
            retailer_id=retailer,
            adapter_slug=slug,
            items=tuple(items),
        )
