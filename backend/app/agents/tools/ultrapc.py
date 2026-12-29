"""UltraPC retailer search tool.

Provides a LangGraph agent tool for searching UltraPC (ultrapc.ma) product
catalogue. Wraps the existing ``UltraPCAdapter`` and persists eligible
discoveries through ``RetailerIntegrationService`` when a database session
factory is available.

Permission to automate collection remains UNCONFIRMED. This tool is an
experimental, low-volume integration.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from uuid import UUID

from pydantic import Field

from app.agents.context import AgentContext
from app.agents.policies import ToolPolicy
from app.agents.tools.registry import (
    ToolErrorCode,
    ToolInput,
    ToolResult,
    ToolSpec,
)
from app.domain.ingestion.fields import FieldStatus
from app.domain.ingestion.search import SearchCriteria, SearchHit
from app.domain.normalization.text import NormalizedText
from app.integrations.retailer.registry import DEFAULT_ADAPTER_REGISTRY
from app.repositories import RetailerRepository
from app.services.retailer_integration import (
    MAX_INGESTION_BATCH,
    RetailerIntegrationService,
)

logger = logging.getLogger(__name__)


class UltraPCSearchInput(ToolInput):
    """Input for searching UltraPC via the agent."""

    retailer_slug: str = Field(
        default="ultrapc",
        description="Retailer slug to search. Must be 'ultrapc'.",
    )
    query: str = Field(
        description="Search query text (e.g. '1tb nvme ssd', 'cooler master').",
        min_length=1,
        max_length=200,
    )
    category: str | None = Field(
        default=None,
        description="Optional product category filter.",
    )
    limit: int = Field(
        default=8,
        description="Maximum number of results to return (1-20).",
        ge=1,
        le=20,
    )


def _map_hardware_category(category: str | None) -> str:
    if not category:
        return "electronics.hardware"
    low = category.strip().lower()
    for token, mapped in (
        ("ssd", "electronics.ssd"),
        ("nvme", "electronics.ssd"),
        ("hdd", "electronics.hdd"),
        ("storage", "electronics.storage"),
        ("ram", "electronics.ram"),
        ("memory", "electronics.ram"),
        ("cpu", "electronics.cpu"),
        ("processor", "electronics.cpu"),
        ("gpu", "electronics.gpu"),
        ("graphics", "electronics.gpu"),
        ("motherboard", "electronics.motherboard"),
        ("laptop", "electronics.laptop"),
        ("desktop", "electronics.desktop"),
        ("monitor", "electronics.monitor"),
        ("mouse", "electronics.peripherals"),
        ("mice", "electronics.peripherals"),
        ("keyboard", "electronics.peripherals"),
        ("headset", "electronics.peripherals"),
        ("headphone", "electronics.peripherals"),
        ("webcam", "electronics.peripherals"),
        ("speaker", "electronics.peripherals"),
        ("network", "electronics.networking"),
        ("peripheral", "electronics.peripherals"),
    ):
        if token in low:
            return mapped
    return "electronics.hardware"


async def _run_ultrapc_search(
    arguments: UltraPCSearchInput,
    context: AgentContext,
) -> ToolResult:
    """Execute the UltraPC search tool and persist eligible discoveries."""
    slug = arguments.retailer_slug.strip().lower()
    query = arguments.query.strip()
    category = arguments.category
    limit = min(arguments.limit, 20)

    if slug not in DEFAULT_ADAPTER_REGISTRY.adapters:
        return ToolResult.failure(
            "ultrapc_search",
            ToolErrorCode.INVALID_ARGUMENTS,
            f"Retailer slug '{slug}' is not registered or available.",
        )

    if slug == "ultrapc" and category:
        cat_lower = category.lower()
        eligible_keywords = {
            "computer",
            "laptop",
            "desktop",
            "pc",
            "gpu",
            "cpu",
            "ram",
            "storage",
            "ssd",
            "nvme",
            "hdd",
            "monitor",
            "mouse",
            "mice",
            "keyboard",
            "headset",
            "headphone",
            "webcam",
            "speaker",
            "peripheral",
            "accessory",
            "cooler",
            "case",
            "motherboard",
            "network",
            "intel",
            "amd",
            "hardware",
            "electronics",
        }
        if not any(kw in cat_lower for kw in eligible_keywords):
            return ToolResult.failure(
                "ultrapc_search",
                ToolErrorCode.INVALID_ARGUMENTS,
                message=(
                    f"UltraPC is not eligible for category '{category}'. "
                    "UltraPC is a computer hardware retailer."
                ),
            )

    try:
        adapter = DEFAULT_ADAPTER_REGISTRY.resolve("ultrapc")
    except Exception as exc:
        logger.warning("ultrapc_search AdapterResolveError: %s", exc)
        return ToolResult.failure(
            "ultrapc_search",
            ToolErrorCode.INVALID_ARGUMENTS,
            message="UltraPC adapter not available.",
        )

    try:
        hits = await adapter.search(
            SearchCriteria(
                query=NormalizedText(query),
                category=category,
                brand=None,
            ),
            limit=limit,
        )
    except Exception as exc:
        logger.warning("ultrapc_search AdapterSearchError: %s", exc)
        return ToolResult.failure(
            "ultrapc_search",
            ToolErrorCode.EXECUTION_FAILED,
            message=f"UltraPC search failed: {type(exc).__name__}",
        )

    # Fetch detail pages concurrently (bounded) so the tool stays within timeout.
    sem = asyncio.Semaphore(4)

    async def _fetch_one(hit: SearchHit) -> dict[str, object]:
        async with sem:
            try:
                extraction = await adapter.fetch(hit)
                image_url = None
                if (
                    extraction.images.status is FieldStatus.PRESENT
                    and extraction.images.value
                ):
                    for url in extraction.images.value:
                        if isinstance(url, str) and url.startswith(("http://", "https://")):
                            image_url = url
                            break

                price_amount = (
                    float(extraction.price.value.amount)
                    if extraction.price.status is FieldStatus.PRESENT
                    and extraction.price.value is not None
                    else None
                )
                currency = (
                    extraction.price.value.currency
                    if extraction.price.status is FieldStatus.PRESENT
                    and extraction.price.value is not None
                    else (
                        extraction.currency.value
                        if extraction.currency.status is FieldStatus.PRESENT
                        else None
                    )
                )

                return {
                    "title": (
                        extraction.title.value
                        if extraction.title.status is FieldStatus.PRESENT
                        else None
                    ),
                    "brand": (
                        extraction.brand.value
                        if extraction.brand.status is FieldStatus.PRESENT
                        else None
                    ),
                    "price": price_amount,
                    "currency": currency,
                    "image_url": image_url,
                    "retailer_slug": slug,
                    "retailer_identifier": extraction.retailer_sku or hit.retailer_sku or "",
                    "source_url": extraction.source_url,
                    "retrieval_timestamp": (
                        extraction.observed_at.isoformat()
                        if extraction.observed_at
                        else datetime.now(timezone.utc).isoformat()
                    ),
                    "availability": (
                        extraction.availability.value
                        if extraction.availability.status is FieldStatus.PRESENT
                        else None
                    ),
                    "condition": None,
                    "specifications": dict(extraction.model_attributes or {}),
                    "field_completeness": {
                        "title": extraction.title.status.value,
                        "price": extraction.price.status.value,
                        "currency": extraction.currency.status.value,
                        "availability": extraction.availability.status.value,
                        "image": extraction.images.status.value,
                    },
                }
            except Exception as exc:
                logger.warning("ultrapc_search fetch failed for %s: %s", hit.url, exc)
                return {
                    "title": hit.retailer_sku or query[:50],
                    "brand": None,
                    "price": None,
                    "currency": None,
                    "image_url": None,
                    "retailer_slug": slug,
                    "retailer_identifier": hit.retailer_sku or "",
                    "source_url": hit.url,
                    "retrieval_timestamp": datetime.now(timezone.utc).isoformat(),
                    "availability": None,
                    "condition": None,
                    "specifications": {},
                    "field_completeness": {
                        "title": "missing",
                        "price": "missing",
                        "currency": "missing",
                        "availability": "missing",
                        "image": "missing",
                    },
                }

    results = list(await asyncio.gather(*[_fetch_one(hit) for hit in hits]))

    # Persist eligible discoveries via RetailerIntegrationService when DB is available.
    persisted_by_url: dict[str, dict[str, str | None]] = {}
    if (
        hits
        and context.explicit_retailer_discovery
        and getattr(context, "session_factory", None) is not None
    ):
        try:
            async with context.session_factory() as db_session:
                retailers = await RetailerRepository(db_session).get_all(
                    skip=0, limit=50, active_only=True
                )
                retailer = next(
                    (r for r in retailers if r.adapter_slug == slug),
                    None,
                )
                retailer_id: UUID | None = retailer.id if retailer else None

            if retailer_id is not None:
                integration = RetailerIntegrationService(
                    session_factory=context.session_factory,
                    registry=DEFAULT_ADAPTER_REGISTRY,
                    cache=context.cache,
                )
                batch = await integration.ingest_hits(
                    retailer_id,
                    tuple(hits[:MAX_INGESTION_BATCH]),
                    category=_map_hardware_category(category),
                )
                for item in batch.items:
                    if item.result is not None:
                        persisted_by_url[item.url] = {
                            "product_id": (
                                str(item.result.product_id)
                                if item.result.product_id
                                else None
                            ),
                            "listing_id": (
                                str(item.result.listing_id)
                                if item.result.listing_id
                                else None
                            ),
                        }
        except Exception as exc:
            logger.warning(
                "ultrapc_search ingestion skipped (%s: %s)",
                type(exc).__name__,
                exc,
            )

    for item in results:
        ids = persisted_by_url.get(str(item.get("source_url", "")))
        if ids:
            item["product_id"] = ids["product_id"]
            item["listing_id"] = ids["listing_id"]

    output = {
        "retailer_slug": slug,
        "query": query,
        "category": category,
        "result_count": len(results),
        "persisted_count": len(persisted_by_url),
        "results": results,
        "execution_timestamp": datetime.now(timezone.utc).isoformat(),
    }

    return ToolResult.success("ultrapc_search", output)


_SUFFIX = " — experimental integration. Permission to automate collection is unconfirmed."

_tool_spec = ToolSpec(
    name="ultrapc_search",
    description=(
        "Search the UltraPC (ultrapc.ma) retailer for live product listings. "
        "UltraPC is a Moroccan computer hardware retailer (SSDs, RAM, CPUs, GPUs, "
        "laptops, desktops, monitors, peripherals). Prices are in MAD. "
        "Only results from an explicit retailer-discovery request are persisted; "
        "ordinary catalogue searches do not trigger ingestion.\n"
        f"{_SUFFIX}"
    ),
    input_model=UltraPCSearchInput,
    handler=_run_ultrapc_search,
    policy=ToolPolicy(
        minimum_role="user",
        owner_scoped=False,
        mutating=True,
        requires_confirmation=True,
        timeout_seconds=25.0,
        max_calls_per_run=3,
    ),
)


def register_ultrapc_tools(registry) -> None:
    """Register the ``ultrapc_search`` tool on the given ``ToolRegistry``."""
    if not hasattr(registry, "_tools"):
        raise TypeError("Expected a ToolRegistry subclass")
    registry._tools[_tool_spec.name] = _tool_spec


__all__ = [
    "UltraPCSearchInput",
    "_run_ultrapc_search",
    "_tool_spec",
    "register_ultrapc_tools",
]
