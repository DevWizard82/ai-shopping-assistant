"""Direct test of UltraPC agent tool."""
import sys
sys.path.insert(0, '/home/anasb/Projects/ai-shopping-assistant/backend')

from app.agents.tools.ultrapc import _run_ultrapc_search, UltraPCSearchInput, _tool_spec
from app.agents.tools.registry import ToolRegistry
from app.agents.tools.ultrapc import register_ultrapc_tools
from app.agents.context import AgentContext
from uuid import UUID

# Test 1: Tool spec structure
print("=" * 60)
print("TEST 1: Tool Spec Structure")
print("=" * 60)
print(f"Tool name: {_tool_spec.name}")
print(f"Input model: {_tool_spec.input_model.__name__}")
print(f"Handler (_handler): {_tool_spec._handler}")
print(f"Policy min role: {_tool_spec.policy.minimum_role}")
print(f"Timeout: {_tool_spec.policy.timeout_seconds}s")
print(f"Max calls: {_tool_spec.policy.max_calls_per_run}")
assert _tool_spec._handler == _run_ultrapc_search, "Handler mismatch!"
print("✓ Tool spec structure correct\n")

# Test 2: Input model validation
print("=" * 60)
print("TEST 2: Input Model Validation")
print("=" * 60)
try:
    args = UltraPCSearchInput(query="1TB NVMe SSD", retailer_slug="ultrapc")
    print(f"✓ Valid input: query='{args.query}', slug='{args.retailer_slug}'")
except Exception as e:
    print(f"✗ Input error: {type(e).__name__}: {e}")

# Test 3: Registry registration
print("=" * 60)
print("TEST 3: Registry Registration")
print("=" * 60)
registry = ToolRegistry()
register_ultrapc_tools(registry)
tool_names = list(registry._tools.keys())
print(f"Registered tools: {tool_names}")
assert "ultrapc_search" in tool_names, "ultrapc_search not registered!"
print("✓ ultrapc_search registered in registry\n")

# Test 4: Context setup
print("=" * 60)
print("TEST 4: Agent Context")
print("=" * 60)
context = AgentContext(
    user_id=UUID("00000000-0000-0000-0000-000000000001"),
    role="user",
    session_id=UUID("00000000-0000-0000-0000-000000000002"),
    run_id=UUID("00000000-0000-0000-0000-000000000003"),
    request_id="test-001",
    session_factory=None,
)
print(f"✓ AgentContext created: user_id={context.user_id}, role={context.role}")
print(f"  session_factory: {context.session_factory}")

print("\n" + "=" * 60)
print("ALL STRUCTURAL TESTS PASSED")
print("=" * 60)
