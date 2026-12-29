"""Category-aware orchestration for bounded external retailer discovery."""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.intent import ShoppingIntent, ShoppingRequest
from app.cache.service import CacheService
from app.domain.ingestion.extraction import FieldStatus, RetailerExtraction
from app.domain.ingestion.fields import FieldExtraction
from app.domain.ingestion.search import SearchCriteria, SearchHit
from app.domain.ingestion.urls import canonicalize_url
from app.domain.normalization.text import NormalizedText
from app.integrations.retailer import AdapterRegistry, RetailerAdapter
from app.models import Retailer
from app.repositories import RetailerRepository
from app.services.retailer_integration import RetailerIntegrationService

logger = logging.getLogger(__name__)

MAX_DISCOVERY_RESULTS = 8
_CONSTRAINTS: tuple[tuple[str, re.Pattern[str], tuple[str, ...]], ...] = (
    ("bluetooth", re.compile(r"\bbluetooth\b", re.IGNORECASE), ("bluetooth",)),
    ("ergonomic", re.compile(r"\bergonomic\b", re.IGNORECASE), ("ergonomic",)),
    (
        "quiet_clicks",
        re.compile(r"\b(?:quiet|silent)\b", re.IGNORECASE),
        ("quiet", "silent", "low noise", "silent click"),
    ),
)
def _present_fields(
    fields: Mapping[str, FieldExtraction[str]],
) -> dict[str, str]:
    """Keep only values explicitly extracted from retailer content."""
    return {
        key: str(field.value)
        for key, field in fields.items()
        if field.status is FieldStatus.PRESENT and isinstance(field.value, str)
    }


def _image_url(extraction: RetailerExtraction) -> str | None:
    if extraction.images.status is not FieldStatus.PRESENT:
        return None
    return next(
        (
            url
            for url in extraction.images.value
            if isinstance(url, str) and url.startswith(("https://", "http://"))
        ),
        None,
    )


def _constraint_evidence(
    request: ShoppingRequest,
    title: str | None,
    specifications: Mapping[str, str],
    price: Decimal | None,
    currency: str | None,
) -> tuple[dict[str, str], bool | None]:
    """Compare explicit user constraints with source-backed product fields."""
    evidence_text = " ".join(
        [title or "", *specifications.keys(), *specifications.values()]
    ).casefold()
    constraints: dict[str, str] = {}
    for name, requested_pattern, evidence_terms in _CONSTRAINTS:
        if not requested_pattern.search(request.source_query):
            continue
        constraints[name] = (
            "verified"
            if any(term in evidence_text for term in evidence_terms)
            else "unverified"
        )

    budget_match: bool | None = None
    if request.maximum_price is not None:
        if (
            price is not None
            and currency is not None
            and request.currency is not None
            and currency.upper() == request.currency.upper()
        ):
            budget_match = price <= request.maximum_price
            constraints["maximum_price"] = (
                "within_budget" if budget_match else "over_budget"
            )
        else:
            constraints["maximum_price"] = "unverified"
    return constraints, budget_match


def _match_type(
    constraints: Mapping[str, str],
    budget_match: bool | None,
) -> str:
    if budget_match is False:
        return "alternative"
    if constraints and all(
        value in {"verified", "within_budget"} for value in constraints.values()
    ) and ("maximum_price" not in constraints or budget_match is True):
        return "exact"
    return "partial"


class RetailerDiscoveryService:
    """Search eligible active retailers and independently ingest their results."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        registry: AdapterRegistry,
        cache: CacheService,
    ) -> None:
        if not isinstance(registry, AdapterRegistry):
            raise TypeError("registry must be an AdapterRegistry")
        self.session_factory = session_factory
        self.registry = registry
        self.cache = cache

    async def _active_retailers(self) -> list[Retailer]:
        async with self.session_factory() as session:
            return await RetailerRepository(session).get_all(
                skip=0,
                limit=100,
                active_only=True,
            )

    async def _fetch_result(
        self,
        adapter: RetailerAdapter,
        retailer_name: str,
        hit: SearchHit,
        request: ShoppingRequest,
    ) -> dict[str, Any]:
        try:
            extraction = await adapter.fetch(hit)
            if not isinstance(extraction, RetailerExtraction):
                raise TypeError("adapter fetch must return RetailerExtraction")
        except Exception as exc:  # noqa: BLE001 - isolate one retailer product
            logger.warning(
                "retailer detail fetch failed for %s (%s)",
                hit.url,
                type(exc).__name__,
            )
            return {
                "title": None,
                "brand": None,
                "price": None,
                "currency": None,
                "image_url": None,
                "retailer": retailer_name,
                "retailer_slug": adapter.slug,
                "retailer_identifier": hit.retailer_sku,
                "source_url": hit.url,
                "availability": None,
                "condition": None,
                "specifications": {},
                "detail_status": "unavailable",
                "ingestion_status": "not_attempted",
                "product_id": None,
                "listing_id": None,
                "constraints": {},
                "budget_match": None,
                "match_type": "partial",
            }

        title = (
            extraction.title.value
            if extraction.title.status is FieldStatus.PRESENT
            else None
        )
        brand = (
            extraction.brand.value
            if extraction.brand.status is FieldStatus.PRESENT
            else None
        )
        price = (
            extraction.price.value.amount
            if extraction.price.status is FieldStatus.PRESENT
            else None
        )
        currency = (
            extraction.price.value.currency
            if extraction.price.status is FieldStatus.PRESENT
            else (
                extraction.currency.value
                if extraction.currency.status is FieldStatus.PRESENT
                else None
            )
        )
        availability = (
            extraction.availability.value
            if extraction.availability.status is FieldStatus.PRESENT
            else None
        )
        specifications = _present_fields(extraction.model_attributes)
        constraints, budget_match = _constraint_evidence(
            request,
            title,
            specifications,
            price,
            currency,
        )

        return {
            "title": title,
            "brand": brand,
            "price": str(price) if price is not None else None,
            "currency": currency,
            "image_url": _image_url(extraction),
            "retailer": retailer_name,
            "retailer_slug": adapter.slug,
            "retailer_identifier": extraction.retailer_sku or hit.retailer_sku,
            "source_url": extraction.source_url,
            "availability": availability,
            "condition": None,
            "specifications": specifications,
            "detail_status": "available",
            "ingestion_status": "pending",
            "product_id": None,
            "listing_id": None,
            "constraints": constraints,
            "budget_match": budget_match,
            "match_type": _match_type(constraints, budget_match),
        }

    async def _search_retailer(
        self,
        retailer: Retailer,
        adapter: RetailerAdapter,
        request: ShoppingRequest,
        *,
        limit: int,
    ) -> dict[str, Any]:
        integration = RetailerIntegrationService(
            session_factory=self.session_factory,
            registry=self.registry,
            cache=self.cache,
        )
        try:
            hits = await integration.search(
                retailer.id,
                SearchCriteria(
                    query=NormalizedText(request.query),
                    category=request.category,
                ),
                limit=limit,
            )
        except Exception as exc:  # noqa: BLE001 - isolate one retailer search
            logger.warning(
                "retailer discovery failed for %s (%s)",
                retailer.adapter_slug,
                type(exc).__name__,
            )
            return {
                "retailer": retailer.name,
                "retailer_slug": retailer.adapter_slug,
                "status": "failed",
                "error": f"Search failed ({type(exc).__name__}).",
                "results": [],
                "ingestion_status": "not_attempted",
            }

        semaphore = asyncio.Semaphore(4)

        async def fetch_one(hit: SearchHit) -> dict[str, Any]:
            async with semaphore:
                return await self._fetch_result(
                    adapter,
                    retailer.name,
                    hit,
                    request,
                )

        results = list(await asyncio.gather(*(fetch_one(hit) for hit in hits)))
        if not hits:
            return {
                "retailer": retailer.name,
                "retailer_slug": retailer.adapter_slug,
                "status": "completed",
                "error": None,
                "results": results,
                "ingestion_status": "not_applicable",
            }

        try:
            batch = await integration.ingest_hits(
                retailer.id,
                tuple(hits[:10]),
                category=request.category,
            )
        except Exception as exc:  # noqa: BLE001 - preserve search results on ingestion failure
            logger.warning(
                "retailer ingestion failed for %s (%s)",
                retailer.adapter_slug,
                type(exc).__name__,
            )
            for result in results:
                result["ingestion_status"] = "failed"
            return {
                "retailer": retailer.name,
                "retailer_slug": retailer.adapter_slug,
                "status": "completed",
                "error": None,
                "results": results,
                "ingestion_status": "failed",
                "ingestion_error": f"Ingestion failed ({type(exc).__name__}).",
            }

        outcomes = {
            canonicalize_url(item.url): item
            for item in batch.items
        }
        succeeded = 0
        for result in results:
            item = outcomes.get(canonicalize_url(result["source_url"]))
            if item is None:
                result["ingestion_status"] = "not_attempted"
                continue
            listing_id = (
                item.result.listing_id
                if item.status == "succeeded" and item.result is not None
                else None
            )
            result["ingestion_status"] = (
                "succeeded" if listing_id is not None else "failed"
            )
            if listing_id is not None and item.result is not None:
                succeeded += 1
                result["product_id"] = (
                    str(item.result.product_id)
                    if item.result.product_id is not None
                    else None
                )
                result["listing_id"] = str(listing_id)

        if succeeded == len(hits):
            ingestion_status = "succeeded"
        elif succeeded:
            ingestion_status = "partial"
        else:
            ingestion_status = "failed"

        return {
            "retailer": retailer.name,
            "retailer_slug": retailer.adapter_slug,
            "status": "completed",
            "error": None,
            "results": results,
            "ingestion_status": ingestion_status,
        }

    async def discover(
        self,
        request: ShoppingRequest,
        *,
        limit: int = MAX_DISCOVERY_RESULTS,
    ) -> dict[str, Any]:
        """Search only registered retailers that support the requested category."""
        if request.intent is not ShoppingIntent.DISCOVERY:
            raise PermissionError("external retailer discovery is not authorized")
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 20:
            raise ValueError("limit must be between 1 and 20")

        category_adapters = {
            slug: adapter
            for slug, adapter in self.registry.adapters.items()
            if request.category
            in getattr(adapter, "supported_categories", frozenset())
        }
        registered_adapters = sorted(self.registry.adapters)
        unsupported_retailers = [
            slug
            for slug in request.requested_retailers
            if slug not in category_adapters
        ]
        adapters = (
            {
                slug: category_adapters[slug]
                for slug in request.requested_retailers
                if slug in category_adapters
            }
            if request.requested_retailers
            else category_adapters
        )
        if not request.category or not adapters:
            return {
                "status": "unsupported",
                "query": request.query,
                "category": request.category,
                "message": (
                    f"No verified retailer adapter supports category "
                    f"{request.category or 'unknown'}."
                ),
                "registered_adapters": registered_adapters,
                "unsupported_retailers": unsupported_retailers,
                "selected_retailers": [],
                "retailers": [],
                "results": [],
                "result_count": 0,
                "ingestion_status": "not_attempted",
                "budget": self._budget_payload(request),
            }

        active = await self._active_retailers()
        by_slug = {
            retailer.adapter_slug: retailer
            for retailer in active
            if retailer.adapter_slug in adapters
        }
        selected = [
            (by_slug[slug], adapters[slug])
            for slug in sorted(adapters)
            if slug in by_slug
        ]
        if not selected:
            return {
                "status": "unavailable",
                "query": request.query,
                "category": request.category,
                "message": (
                    "Matching retailer adapters exist, but no matching active "
                    "retailer is configured in the database."
                ),
                "registered_adapters": registered_adapters,
                "unsupported_retailers": [
                    *unsupported_retailers,
                    *(slug for slug, _ in selected if slug not in by_slug),
                ],
                "selected_retailers": [],
                "retailers": [],
                "results": [],
                "result_count": 0,
                "ingestion_status": "not_attempted",
                "budget": self._budget_payload(request),
            }

        async def search_one(
            retailer: Retailer,
            adapter: RetailerAdapter,
        ) -> dict[str, Any]:
            try:
                return await self._search_retailer(
                    retailer,
                    adapter,
                    request,
                    limit=min(limit, MAX_DISCOVERY_RESULTS),
                )
            except Exception as exc:  # noqa: BLE001 - isolate other retailer searches
                logger.warning(
                    "retailer discovery failed for %s (%s)",
                    retailer.adapter_slug,
                    type(exc).__name__,
                )
                return {
                    "retailer": retailer.name,
                    "retailer_slug": retailer.adapter_slug,
                    "status": "failed",
                    "error": f"Discovery failed ({type(exc).__name__}).",
                    "results": [],
                    "ingestion_status": "not_attempted",
                }

        retailer_results = await asyncio.gather(
            *(search_one(retailer, adapter) for retailer, adapter in selected)
        )

        results: list[dict[str, Any]] = []
        seen_urls: set[str] = set()
        for retailer_result in retailer_results:
            for result in retailer_result["results"]:
                key = canonicalize_url(result["source_url"])
                if key not in seen_urls:
                    seen_urls.add(key)
                    results.append(result)

        search_successes = sum(
            retailer["status"] == "completed" for retailer in retailer_results
        )
        search_status = (
            "completed"
            if search_successes == len(retailer_results)
            else "partial"
            if search_successes
            else "failed"
        )
        ingestion_states = {
            retailer["ingestion_status"] for retailer in retailer_results
        }
        if ingestion_states <= {"succeeded", "not_applicable"} and results:
            ingestion_status = "succeeded"
        elif "succeeded" in ingestion_states or "partial" in ingestion_states:
            ingestion_status = "partial"
        elif results:
            ingestion_status = "failed"
        else:
            ingestion_status = "not_applicable"

        return {
            "status": search_status,
            "query": request.query,
            "category": request.category,
            "message": None,
            "registered_adapters": registered_adapters,
            "unsupported_retailers": unsupported_retailers,
            "selected_retailers": [
                retailer.adapter_slug for retailer, _ in selected
            ],
            "retailers": retailer_results,
            "results": results,
            "result_count": len(results),
            "persisted_count": sum(
                result["listing_id"] is not None for result in results
            ),
            "ingestion_status": ingestion_status,
            "budget": self._budget_payload(request),
        }

    @staticmethod
    def _budget_payload(request: ShoppingRequest) -> dict[str, str] | None:
        if request.maximum_price is None:
            return None
        return {
            "maximum_price": str(request.maximum_price),
            "currency": request.currency or "unspecified",
        }
