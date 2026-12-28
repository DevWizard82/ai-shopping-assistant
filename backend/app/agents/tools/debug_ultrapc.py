"""Debug module for UltraPC tool diagnostics."""

import logging
from uuid import UUID

from app.agents.tools.registry import ToolRegistry, ToolResult, ToolErrorCode
from app.agents.context import AgentContext
from app.services.retailer_integration import (
    RetailerIntegrationService,
    RetailerNotFoundError,
    RetailerAdapterNotConfiguredError,
)
from app.integrations.retailer.registry import DEFAULT_ADAPTER_REGISTRY
from app.domain.ingestion.search import SearchCriteria
from app.domain.normalization.text import NormalizedText

logger = logging.getLogger(__name__)

def debug_ultrapc_search(query: str, category: str | None = None, limit: int = 20):
    """Debug version of UltraPC search that logs extensively."""
    print(f"=== DEBUG: ultrapc_search called ===")
    print(f"Query: {query}")
    print(f"Category: {category}")
    print(f"Limit: {limit}")
    
    # Create mock context
    context = AgentContext(
        user_id=UUID('00000000-0000-0000-0000-000000000001'),
        role='user',
        session_id=UUID('00000000-0000-0000-0000-000000000002'),
        run_id=UUID('00000000-0000-0000-0000-000000000003'),
        request_id='debug-001',
        session_factory=None,
    )
    
    print(f"Context created: session_factory={context.session_factory}")
    
    # Try to resolve adapter directly
    try:
        adapter = DEFAULT_ADAPTER_REGISTRY.resolve('ultrapc')
        print(f"Adapter resolved: {adapter}")
    except Exception as e:
        print(f"Adapter resolve failed: {e}")
    
    # Try service.search with debug
    try:
        service = RetailerIntegrationService(
            session_factory=context.session_factory,
            registry=DEFAULT_ADAPTER_REGISTRY,
        )
        print("Service created")
        
        # This will fail because session_factory is None
        try:
            hits = await service.search(
                retailer_id=UUID('00000000-0000-0000-0000-000000000001'),
                criteria=SearchCriteria(
                    query=NormalizedText(query),
                    category=category,
                    brand=None,
                ),
                limit=limit,
            )
            print(f"Search succeeded, got {len(hits)} hits")
        except Exception as e:
            print(f"Search failed (expected): {type(e).__name__}: {e}")
    except Exception as e:
        print(f"Service creation failed: {e}")
    
    return "debug complete"