"""Factory for the complete read-only consumer agent tool set."""

from app.agents.tools.catalogue import build_catalogue_registry
from app.agents.tools.owner_scoped import register_owner_scoped_tools
from app.agents.tools.pricing import register_pricing_tools
from app.agents.tools.registry import ToolRegistry
from app.agents.tools.ultrapc import register_ultrapc_tools


def build_agent_registry() -> ToolRegistry:
    registry: ToolRegistry = build_catalogue_registry()
    register_pricing_tools(registry)
    register_owner_scoped_tools(registry)
    register_ultrapc_tools(registry)
    return registry
