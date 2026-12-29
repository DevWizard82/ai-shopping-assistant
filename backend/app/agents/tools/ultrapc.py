"""Agent entry point for category-aware, source-backed product discovery."""

from __future__ import annotations

from pydantic import Field

from app.agents.context import AgentContext
from app.agents.intent import ShoppingIntent, classify_shopping_request
from app.agents.policies import ToolPolicy
from app.agents.tools.registry import (
    ToolErrorCode,
    ToolInput,
    ToolResult,
    ToolSpec,
)
from app.integrations.retailer.registry import DEFAULT_ADAPTER_REGISTRY
from app.services.retailer_discovery import (
    MAX_DISCOVERY_RESULTS,
    RetailerDiscoveryService,
)


class DiscoverProductsInput(ToolInput):
    """Bound the number of source-backed products returned to the agent."""

    limit: int = Field(default=MAX_DISCOVERY_RESULTS, ge=1, le=20)


async def _run_product_discovery(
    arguments: DiscoverProductsInput,
    context: AgentContext,
) -> ToolResult:
    """Run discovery only when the server classified this user turn as shopping."""
    if (
        not context.retailer_discovery_authorized
        or not context.user_query
    ):
        return ToolResult.failure(
            "discover_products",
            ToolErrorCode.FORBIDDEN,
            "This request does not authorize external product discovery.",
        )

    request = classify_shopping_request(
        context.user_query,
        default_currency=context.currency,
    )
    if request.intent is not ShoppingIntent.DISCOVERY:
        return ToolResult.failure(
            "discover_products",
            ToolErrorCode.FORBIDDEN,
            "This request does not authorize external product discovery.",
        )

    service = RetailerDiscoveryService(
        session_factory=context.session_factory,
        registry=DEFAULT_ADAPTER_REGISTRY,
        cache=context.cache,
    )
    result = await service.discover(request, limit=arguments.limit)
    return ToolResult.success("discover_products", result)


_tool_spec = ToolSpec(
    name="discover_products",
    description=(
        "Search only active retailers with registered adapters that support the "
        "category in the user's request. The server uses the user's original "
        "query and budget constraints; do not supply a replacement query. "
        "Results include retailer source URLs, extracted specifications, "
        "budget status, and a separate persistence status. Unsupported "
        "categories are reported without searching unrelated retailers."
    ),
    input_model=DiscoverProductsInput,
    handler=_run_product_discovery,
    policy=ToolPolicy(
        minimum_role="user",
        owner_scoped=False,
        mutating=True,
        requires_confirmation=True,
        timeout_seconds=30.0,
        max_calls_per_run=1,
    ),
)


def register_ultrapc_tools(registry) -> None:
    """Register the product-discovery tool backed by verified adapters."""
    if not hasattr(registry, "_tools"):
        raise TypeError("Expected a ToolRegistry subclass")
    registry.register(_tool_spec)


__all__ = [
    "DiscoverProductsInput",
    "_run_product_discovery",
    "_tool_spec",
    "register_ultrapc_tools",
]
