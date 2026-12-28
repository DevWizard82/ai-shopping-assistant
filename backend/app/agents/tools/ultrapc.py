"""UltraPC retailer search tool.

Provides a LangGraph agent tool for searching UltraPC (ultrapc.ma) product
catalogue.  Wraps the existing ``UltraPCAdapter`` through
``RetailerIntegrationService``.

Permission to automate collection remains UNCONFIRMED.  This tool is an
experimental, low-volume integration.  See the tool description for the
disclaimer.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from app.agents.tools.registry import (
    ToolInput,
    ToolResult,
    ToolSpec,
    ToolErrorCode,
)
from app.agents.context import AgentContext
from app.agents.policies import ToolPolicy
from app.services.retailer_integration import (
    RetailerIntegrationService,
    RetailerNotFoundError,
    RetailerAdapterNotConfiguredError,
)
from app.integrations.retailer.registry import DEFAULT_ADAPTER_REGISTRY
from app.domain.ingestion.search import SearchCriteria
from app.domain.normalization.text import NormalizedText
from datetime import datetime, timezone


# ---------------------------------------------------------------------------
# Tool input model
# ---------------------------------------------------------------------------

class UltraPCSearchInput(ToolInput):
    """Input for searching UltraPC via the agent."""

    retailer_slug: str = Field(
        description="Retailer slug to search. Must be 'ultrapc'.",
    )
    query: str = Field(
        description="Search query text (e.g. 'cooler master', 'ssd 1tb').",
        min_length=1,
        max_length=200,
    )
    category: str | None = Field(
        default=None,
        description="Optional product category filter.",
    )
    limit: int = Field(
        default=20,
        description="Maximum number of results to return (1-50).",
        ge=1,
        le=50,
    )


# ---------------------------------------------------------------------------
# Tool handler
# ---------------------------------------------------------------------------

async def _run_ultrapc_search(
    arguments: UltraPCSearchInput,
    context: AgentContext,
) -> ToolResult:
    """Execute the UltraPC search tool.

    Resolves the UltraPC adapter through the existing
    ``DEFAULT_ADAPTER_REGISTRY`` and returns structured search results.
    """
    slug = arguments.retailer_slug.strip().lower()
    query = arguments.query.strip()
    category = arguments.category
    limit = min(arguments.limit, 50)

    # --- Retailer eligibility ---
    if slug not in DEFAULT_ADAPTER_REGISTRY.adapters:
        return ToolResult.failure(
            "ultrapc_search",
            ToolErrorCode.INVALID_ARGUMENTS,
            f"Retailer slug '{slug}' is not registered or available.",
        )

    # --- Category eligibility for UltraPC ---
    if slug == "ultrapc" and category:
        cat_lower = category.lower()
        eligible_keywords = {
            "computer", "laptop", "pc", "gpu", "cpu", "ram",
            "storage", "monitor", "peripheral", "accessory",
            "cooler", "case", "motherboard", "intel", "amd",
        }
        is_eligible = any(kw in cat_lower for kw in eligible_keywords)
        if not is_eligible:
            return ToolResult.failure(
                "ultrapc_search",
                ToolErrorCode.INVALID_ARGUMENTS,
                message=(
                    f"UltraPC is not eligible for category '{category}'. "
                    "UltraPC is a computer hardware retailer and is only eligible "
                    "for computer, laptop, and peripheral searches."
                ),
            )

    # --- Execute search via UltraPCAdapter directly ---
    # Resolve the adapter from the registry (no database retailer lookup needed)
    try:
        adapter = DEFAULT_ADAPTER_REGISTRY.resolve('ultrapc')
    except Exception as exc:  # pragma: no cover - defensive
        import logging
        logging.getLogger(__name__).warning(
            "ultrapc_search AdapterResolveError: %s %s", exc, __import__('traceback').format_exc()
        )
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
    except Exception as exc:  # pragma: no cover - defensive
        import logging
        import traceback as _tb
        logging.getLogger(__name__).warning(
            "ultrapc_search AdapterSearchError: %s\n%s", exc, _tb.format_exc()
        )
        return ToolResult.failure(
            "ultrapc_search",
            ToolErrorCode.EXECUTION_FAILED,
            message=f"UltraPC search failed: {type(exc).__name__}",
        )

    # --- Format results for frontend ---
    results = []
    for hit in hits:
        try:
            extraction = await adapter.fetch(hit)
            images = extraction.images
            image_url = None
            if images.status.name == "present" and images.value:
                for url in images.value:
                    if isinstance(url, str) and (url.startswith("http://") or url.startswith("https://")):
                        image_url = url
                        break

            result = {
                "title": extraction.title.value if extraction.title.status.name == "present" else None,
                "price": (
                    float(extraction.price.value.amount)
                    if extraction.price.status.name == "present" and extraction.price.value.amount is not None
                    else None
                ),
                "currency": (
                    extraction.price.value.currency
                    if extraction.price.status.name == "present" else None
                ),
                "image_url": image_url,
                "retailer_slug": slug,
                "retailer_identifier": extraction.retailer_sku or hit.retailer_sku or "",
                "source_url": extraction.source_url,
                "retrieval_timestamp": (
                    extraction.observed_at.isoformat() if extraction.observed_at else datetime.now(timezone.utc).isoformat()
                ),
                "availability": (
                    extraction.availability.value
                    if extraction.availability.status.name == "present" else None
                ),
                "condition": None,
                "field_completeness": {
                    "title": extraction.title.status.name,
                    "price": extraction.price.status.name,
                    "currency": extraction.currency.status.name,
                    "availability": extraction.availability.status.name,
                    "image": images.status.name,
                },
            }
            results.append(result)
        except Exception:
            results.append({
                "title": hit.retailer_sku or query[:50],
                "price": None,
                "currency": None,
                "image_url": None,
                "retailer_slug": slug,
                "retailer_identifier": hit.retailer_sku or "",
                "source_url": hit.url,
                "retrieval_timestamp": datetime.now(timezone.utc).isoformat(),
                "availability": None,
                "condition": None,
                "field_completeness": {
                    "title": "missing",
                    "price": "missing",
                    "currency": "missing",
                    "availability": "missing",
                    "image": "missing",
                },
            })

    output = {
        "retailer_slug": slug,
        "query": query,
        "category": category,
        "result_count": len(results),
        "results": results,
        "execution_timestamp": datetime.now(timezone.utc).isoformat(),
    }

    return ToolResult.success(
        "ultrapc_search",
        output,
    )


# ---------------------------------------------------------------------------
# Tool specification
# ---------------------------------------------------------------------------

_SUFFIX = " — experimental integration. Permission to automate collection is unconfirmed."

_tool_spec = ToolSpec(
    name="ultrapc_search",
    description=(
        "Search the UltraPC (ultrapc.ma) retailer for product listings. "
        "UltraPC is a Moroccan tech/PCC hardware retailer.  The search "
        "is bounded to 5 pages of 32 results each, using AJAX headers to "
        "receive JSON.  Prices are in Moroccan Dirham (MAD).  Results are "
        "sorted cheapest-first.\n"
        f"{_SUFFIX}"
    ),
    input_model=UltraPCSearchInput,
    handler=_run_ultrapc_search,
    policy=ToolPolicy(
        minimum_role="user",
        owner_scoped=False,
        mutating=False,
        requires_confirmation=False,
        timeout_seconds=20.0,
        max_calls_per_run=3,
    ),
)


# ---------------------------------------------------------------------------
# Registry build hook
# ---------------------------------------------------------------------------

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