import asyncio
import json
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.context import AgentContext
from app.agents.executor import (
    AgentExecutionFailedError,
    AgentExecutionService,
    AgentExecutionTimeoutError,
)
from app.agents.graph import GraphLimits, build_agent_graph
from app.agents.llm import (
    AgentConfigurationError,
    AgentDisabledError,
    LlmProviderError,
    LlmResponse,
    LlmToolCall,
    OpenAILlmClient,
    build_llm_client,
)
from app.agents.policies import ToolPolicy
from app.agents.tools.catalogue import build_catalogue_registry
from app.agents.tools.registry import (
    ToolErrorCode,
    ToolInput,
    ToolRegistry,
    ToolSpec,
)
from app.api.dependencies import get_session_factory
from app.api.routes.agent import get_agent_llm_client, get_agent_settings
from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError
from app.core.roles import UserRole
from app.main import app
from app.models import (
    AgentRun,
    AgentRunStep,
    Product,
    ProductListing,
    Retailer,
    ShoppingSession,
    User,
)
from app.repositories import AgentRunStepRepository
from app.schemas.agent_execution import AgentExecutionRead
from app.schemas.listing import ListingRead
from app.schemas.product import ProductRead
from app.services.listing import ListingService
from app.services.matching import MatchingService
from app.services.normalized_product import NormalizedProductService
from app.services.product import ProductService
from app.services.registries import UnsupportedCategoryError
from tests.helpers import create_product

ALL_TOOLS = {
    "search_catalogue",
    "get_product",
    "search_listings",
    "get_product_offers",
    "get_normalized_product",
    "match_products",
}


# --- Helpers -----------------------------------------------------------------


def _settings(**overrides) -> Settings:
    values = {
        "database_url": "sqlite+aiosqlite:///:memory:",
        "jwt_secret_key": "test-secret-key-that-is-at-least-32-chars",
        "agent_enabled": True,
        "openai_api_key": "test-key",
        "openai_model": "configured-model",
        "agent_max_steps": 6,
        "agent_total_timeout_seconds": 5.0,
    }
    values.update(overrides)
    return Settings(**values)


def _context(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    role: UserRole = UserRole.USER,
) -> AgentContext:
    return AgentContext(
        user_id=uuid4(),
        role=role,
        session_id=uuid4(),
        run_id=uuid4(),
        request_id="req-exec",
        session_factory=session_factory,
    )


class ScriptedLlm:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []
        self.model = "fake-model"

    async def complete(self, messages, tools):
        self.calls.append(
            {
                "messages": [dict(message) for message in messages],
                "tools": [dict(tool) for tool in tools],
            }
        )
        item = self.responses.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


class SlowLlm:
    def __init__(self, delay: float = 1.0):
        self.delay = delay
        self.model = "slow-model"

    async def complete(self, messages, tools):
        await asyncio.sleep(self.delay)
        return LlmResponse(content="too late", model_name=self.model)


class EchoInput(ToolInput):
    query: str = Field(min_length=1, max_length=100)


def _tool_registry(*, timeout: float = 1.0, max_calls: int = 10) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(
        ToolSpec(
            name="echo",
            description="Echo a query.",
            input_model=EchoInput,
            policy=ToolPolicy(timeout_seconds=timeout, max_calls_per_run=max_calls),
            handler=lambda args, ctx: asyncio.sleep(0, result={"echo": args.query}),
        )
    )
    return registry


def _graph_runner(
    llm,
    registry,
    context,
    *,
    max_steps: int = 6,
    total_timeout: float = 5.0,
):
    steps: list[dict] = []

    async def record_step(**fields):
        steps.append(fields)

    run_graph = build_agent_graph(
        llm=llm,
        registry=registry,
        context=context,
        record_step=record_step,
        limits=GraphLimits(
            max_steps=max_steps,
            total_timeout_seconds=total_timeout,
        ),
    )
    return run_graph, steps


def _tool_call(name: str, arguments: dict | None, *, call_id="call-1", raw=None):
    return LlmToolCall(
        id=call_id,
        name=name,
        arguments=arguments,
        raw_arguments=raw
        if raw is not None
        else json.dumps(arguments) if arguments is not None else "",
    )


async def _create_run(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    status: str = "pending",
    query: str = "find a phone",
) -> tuple[User, AgentRun]:
    async with session_factory() as session:
        user = User(
            email=f"exec-{uuid4()}@example.com",
            role="user",
            is_active=True,
        )
        session.add(user)
        await session.flush()
        shopping_session = ShoppingSession(user_id=user.id, query=query)
        session.add(shopping_session)
        await session.flush()
        run = AgentRun(
            session_id=shopping_session.id,
            agent_name="catalogue-agent",
            status=status,
            input_data={},
        )
        session.add(run)
        await session.commit()
        return user, run


async def _create_catalogue_product(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    name: str = "Atlas Phone X",
) -> UUID:
    async with session_factory() as session:
        product = Product(
            name=name,
            brand="Atlas",
            category="electronics.smartphone",
            description="A phone.",
            attributes={},
            status="active",
        )
        session.add(product)
        await session.flush()
        retailer = Retailer(
            name=f"Retailer-{uuid4()}",
            country_code="MA",
            is_active=True,
        )
        session.add(retailer)
        await session.flush()
        listing = ProductListing(
            product_id=product.id,
            retailer_id=retailer.id,
            title=name,
            url=f"https://example.com/{uuid4()}",
            price=Decimal("1999.00"),
            currency="MAD",
            external_id=f"SKU-{uuid4()}",
        )
        session.add(listing)
        await session.commit()
        return product.id


async def _create_api_run(client, headers, *, query="find a phone") -> tuple[str, str]:
    session_response = await client.post(
        "/api/v1/shopping-sessions/",
        json={"query": query},
        headers=headers,
    )
    assert session_response.status_code == 201, session_response.text
    session_id = session_response.json()["id"]
    run_response = await client.post(
        "/api/v1/agent-runs/",
        json={"session_id": session_id, "agent_name": "catalogue-agent"},
        headers=headers,
    )
    assert run_response.status_code == 201, run_response.text
    return session_id, run_response.json()["id"]


def _enable_agent_dependencies(session_factory, llm, **settings_overrides) -> None:
    config = _settings(**settings_overrides)
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_agent_settings] = lambda: config
    app.dependency_overrides[get_agent_llm_client] = lambda: llm


async def _load_steps(session_factory, run_id: UUID) -> list[AgentRunStep]:
    async with session_factory() as session:
        return await AgentRunStepRepository(session).get_by_run(run_id)


async def _load_run(session_factory, run_id: UUID) -> AgentRun:
    async with session_factory() as session:
        return (
            await session.execute(select(AgentRun).where(AgentRun.id == run_id))
        ).scalar_one()


# --- Provider configuration --------------------------------------------------


def test_provider_requires_agent_enabled_and_credentials():
    with pytest.raises(AgentDisabledError):
        build_llm_client(_settings(agent_enabled=False))

    with pytest.raises(AgentConfigurationError):
        build_llm_client(_settings(openai_api_key=None))

    with pytest.raises(AgentConfigurationError):
        build_llm_client(_settings(openai_model=None))

    with pytest.raises(AgentConfigurationError):
        build_llm_client(_settings(openai_model="   "))


def test_provider_uses_configured_model_without_network():
    client = build_llm_client(_settings(openai_model="my-configured-model"))

    assert isinstance(client, OpenAILlmClient)
    assert client.model == "my-configured-model"


async def test_provider_error_is_sanitized():
    client = build_llm_client(_settings())

    class FailingCompletions:
        async def create(self, **kwargs):
            raise RuntimeError("secret sk-live-key leaked")

    client._client = SimpleNamespace(
        chat=SimpleNamespace(completions=FailingCompletions())
    )

    with pytest.raises(LlmProviderError) as raised:
        await client.complete([{"role": "user", "content": "hi"}], [])

    assert str(raised.value) == "LLM provider request failed"
    assert "secret" not in str(raised.value)


async def test_provider_parses_tool_calls_and_usage():
    client = build_llm_client(_settings())
    good_call = SimpleNamespace(
        id="call-1",
        function=SimpleNamespace(
            name="get_product",
            arguments='{"product_id":"abc"}',
        ),
    )
    bad_call = SimpleNamespace(
        id="call-2",
        function=SimpleNamespace(name="search_catalogue", arguments="{bad json"),
    )
    response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=None,
                    tool_calls=[good_call, bad_call],
                )
            )
        ],
        usage=SimpleNamespace(prompt_tokens=11, completion_tokens=7),
        model="resolved-model",
    )

    class Completions:
        async def create(self, **kwargs):
            assert kwargs["model"] == "configured-model"
            assert kwargs["tools"] == [{"type": "function"}]
            return response

    client._client = SimpleNamespace(
        chat=SimpleNamespace(completions=Completions())
    )

    result = await client.complete(
        [{"role": "user", "content": "hi"}],
        [{"type": "function"}],
    )

    assert result.content is None
    assert result.input_tokens == 11
    assert result.output_tokens == 7
    assert result.model_name == "resolved-model"
    assert result.tool_calls[0].arguments == {"product_id": "abc"}
    assert result.tool_calls[1].arguments is None
    assert result.tool_calls[1].raw_arguments == "{bad json"


# --- Catalogue tools ---------------------------------------------------------


def test_registry_exposes_only_read_only_catalogue_tools():
    registry = build_catalogue_registry()
    specs = registry.tools_for(UserRole.USER)

    assert {spec.name for spec in specs} == ALL_TOOLS
    assert all(not spec.policy.mutating for spec in specs)
    assert all(not spec.policy.requires_confirmation for spec in specs)
    assert all(spec.policy.minimum_role is UserRole.USER for spec in specs)
    contracts = registry.contracts_for(UserRole.USER)
    assert all("handler" not in contract for contract in contracts)
    assert all(
        contract["input_schema"]["additionalProperties"] is False
        for contract in contracts
    )


@pytest.mark.parametrize(
    ("tool_name", "arguments"),
    [
        ("search_catalogue", {"q": "x", "user_id": str(uuid4())}),
        ("search_catalogue", {"limit": 500}),
        ("search_catalogue", {"q": ""}),
        ("get_product", {"product_id": "not-a-uuid"}),
        ("get_product", {"product_id": str(uuid4()), "role": "admin"}),
        ("search_listings", {"query": ""}),
        ("get_product_offers", {"product_id": str(uuid4()), "limit": 0}),
        ("get_normalized_product", {"product_id": str(uuid4()), "owner": "x"}),
        ("match_products", {"left_product_id": str(uuid4())}),
    ],
)
async def test_catalogue_tool_argument_validation(
    session_factory, tool_name, arguments
):
    registry = build_catalogue_registry()

    result = await registry.execute(tool_name, arguments, _context(session_factory))

    assert result.ok is False
    assert result.error is not None
    assert result.error.code is ToolErrorCode.INVALID_ARGUMENTS


async def test_search_catalogue_delegates_to_product_service(
    session_factory, monkeypatch
):
    product_id = uuid4()
    calls = []

    async def fake_get_products(self, **kwargs):
        calls.append(kwargs)
        product = ProductRead(
            id=product_id,
            name="Phone",
            brand="Atlas",
            attributes={},
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
            updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
        return {"items": [product], "total": 1, "skip": 0, "limit": 5}

    monkeypatch.setattr(ProductService, "get_products", fake_get_products)
    result = await build_catalogue_registry().execute(
        "search_catalogue",
        {"q": "phone", "brand": "Atlas", "limit": 5},
        _context(session_factory),
    )

    assert result.ok is True
    assert result.data["total"] == 1
    assert result.data["items"][0]["id"] == str(product_id)
    assert calls == [
        {
            "skip": 0,
            "limit": 5,
            "q": "phone",
            "category": None,
            "brand": "Atlas",
            "status": None,
            "retailer_id": None,
        }
    ]


async def test_get_product_delegates_and_maps_not_found(
    session_factory, monkeypatch
):
    product_id = uuid4()
    calls = []

    async def fake_get_product(self, requested_id):
        calls.append(requested_id)
        return ProductRead(
            id=product_id,
            name="Phone",
            attributes={},
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
            updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        )

    monkeypatch.setattr(ProductService, "get_product", fake_get_product)
    registry = build_catalogue_registry()
    context = _context(session_factory)
    result = await registry.execute(
        "get_product", {"product_id": str(product_id)}, context
    )
    assert result.ok is True
    assert result.data["name"] == "Phone"
    assert calls == [product_id]

    async def missing(self, requested_id):
        raise NotFoundError("Product not found")

    monkeypatch.setattr(ProductService, "get_product", missing)
    failed = await registry.execute(
        "get_product", {"product_id": str(uuid4())}, context
    )
    assert failed.ok is False
    assert failed.error.code is ToolErrorCode.NOT_FOUND


async def test_search_listings_delegates_to_listing_service(
    session_factory, monkeypatch
):
    calls = []

    async def fake_search(self, query, limit=20):
        calls.append((query, limit))
        return [
            ListingRead(
                id=uuid4(),
                product_id=uuid4(),
                retailer_id=uuid4(),
                title="Phone offer",
                url="https://example.com/offer",
                price=Decimal("99.00"),
                currency="MAD",
                created_at=datetime(2026, 1, 1, tzinfo=UTC),
                updated_at=datetime(2026, 1, 1, tzinfo=UTC),
                last_checked_at=None,
            )
        ]

    monkeypatch.setattr(ListingService, "search_listings", fake_search)
    result = await build_catalogue_registry().execute(
        "search_listings",
        {"query": "phone", "limit": 3},
        _context(session_factory),
    )

    assert result.ok is True
    assert calls == [("phone", 3)]
    assert result.data[0]["title"] == "Phone offer"


async def test_get_product_offers_delegates_to_normalized_service(
    session_factory, monkeypatch
):
    product_id = uuid4()
    calls = []

    async def fake_get_offers(self, requested_id, *, skip=0, limit=20):
        calls.append((requested_id, skip, limit))
        listing = SimpleNamespace(
            id=uuid4(),
            title="Offer",
            url="https://example.com/offer",
            price=Decimal("50.00"),
            currency="MAD",
            availability="in_stock",
            condition="new",
            last_checked_at=None,
        )
        retailer = SimpleNamespace(id=uuid4(), name="Shop", country_code="MA")
        return [(listing, retailer)], 1

    monkeypatch.setattr(
        NormalizedProductService, "get_offers", fake_get_offers
    )
    registry = build_catalogue_registry()
    context = _context(session_factory)
    result = await registry.execute(
        "get_product_offers",
        {"product_id": str(product_id), "skip": 1, "limit": 2},
        context,
    )

    assert result.ok is True
    assert calls == [(product_id, 1, 2)]
    assert result.data["total"] == 1
    assert result.data["items"][0]["price"] == "50.00"

    async def no_product(self, requested_id, *, skip=0, limit=20):
        return None

    monkeypatch.setattr(NormalizedProductService, "get_offers", no_product)
    missing = await registry.execute(
        "get_product_offers", {"product_id": str(uuid4())}, context
    )
    assert missing.error.code is ToolErrorCode.NOT_FOUND


async def test_get_normalized_product_delegates_and_maps(
    session_factory, monkeypatch
):
    product_id = uuid4()
    calls = []

    async def fake_get_normalized(self, requested_id):
        calls.append(requested_id)
        return object(), object(), object()

    def fake_mapper(product, attributes, identifiers):
        return SimpleNamespace(
            model_dump=lambda mode="json": {"id": str(product_id), "name": "Phone"}
        )

    monkeypatch.setattr(
        NormalizedProductService, "get_normalized", fake_get_normalized
    )
    monkeypatch.setattr(
        "app.agents.tools.catalogue.normalized_product_to_read", fake_mapper
    )
    registry = build_catalogue_registry()
    context = _context(session_factory)
    result = await registry.execute(
        "get_normalized_product", {"product_id": str(product_id)}, context
    )

    assert result.ok is True
    assert calls == [product_id]
    assert result.data["id"] == str(product_id)

    async def none(self, requested_id):
        return None

    monkeypatch.setattr(NormalizedProductService, "get_normalized", none)
    missing = await registry.execute(
        "get_normalized_product", {"product_id": str(uuid4())}, context
    )
    assert missing.error.code is ToolErrorCode.NOT_FOUND


async def test_match_products_delegates_and_maps_errors(
    session_factory, monkeypatch
):
    left_id, right_id = uuid4(), uuid4()
    calls = []

    async def fake_match(self, left, right):
        calls.append((left, right))
        return object()

    monkeypatch.setattr(MatchingService, "match_products", fake_match)
    monkeypatch.setattr(
        "app.agents.tools.catalogue.product_match_to_read",
        lambda result: SimpleNamespace(
            model_dump=lambda mode="json": {"relation": "same_product"}
        ),
    )
    registry = build_catalogue_registry()
    context = _context(session_factory)
    result = await registry.execute(
        "match_products",
        {"left_product_id": str(left_id), "right_product_id": str(right_id)},
        context,
    )

    assert result.ok is True
    assert calls == [(left_id, right_id)]
    assert result.data == {"relation": "same_product"}

    async def unsupported(self, left, right):
        raise UnsupportedCategoryError()

    monkeypatch.setattr(MatchingService, "match_products", unsupported)
    bad_category = await registry.execute(
        "match_products",
        {"left_product_id": str(left_id), "right_product_id": str(right_id)},
        context,
    )
    assert bad_category.error.code is ToolErrorCode.INVALID_ARGUMENTS

    async def missing(self, left, right):
        raise LookupError("missing")

    monkeypatch.setattr(MatchingService, "match_products", missing)
    not_found = await registry.execute(
        "match_products",
        {"left_product_id": str(left_id), "right_product_id": str(right_id)},
        context,
    )
    assert not_found.error.code is ToolErrorCode.NOT_FOUND


# --- Graph behavior ----------------------------------------------------------


async def test_graph_direct_answer_records_llm_step(session_factory):
    llm = ScriptedLlm(
        [LlmResponse(content="Direct answer", input_tokens=5, output_tokens=3, model_name="m")]
    )
    run_graph, steps = _graph_runner(
        llm, _tool_registry(), _context(session_factory)
    )

    outcome = await run_graph("hello")

    assert outcome.answer == "Direct answer"
    assert outcome.evidence == []
    assert outcome.input_tokens == 5
    assert outcome.output_tokens == 3
    assert [step["kind"] for step in steps] == ["llm"]
    assert steps[0]["status"] == "completed"
    assert steps[0]["input_tokens"] == 5


async def test_graph_tool_call_loop_and_step_order(session_factory):
    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(_tool_call("echo", {"query": "phone"}),),
                input_tokens=4,
                output_tokens=2,
                model_name="m",
            ),
            LlmResponse(
                content="Echoed phone",
                input_tokens=6,
                output_tokens=3,
                model_name="m",
            ),
        ]
    )
    run_graph, steps = _graph_runner(
        llm, _tool_registry(), _context(session_factory)
    )

    outcome = await run_graph("find phone")

    assert outcome.answer == "Echoed phone"
    assert outcome.evidence == [
        {
            "tool_name": "echo",
            "tool_call_id": "call-1",
            "ok": True,
            "arguments": {"query": "phone"},
            "result": {"echo": "phone"},
            "error_code": None,
        }
    ]
    assert [step["kind"] for step in steps] == ["llm", "tool", "llm"]
    assert steps[1]["tool_name"] == "echo"
    assert steps[1]["tool_call_id"] == "call-1"
    assert steps[1]["status"] == "completed"
    assert steps[1]["latency_ms"] >= 0
    assert len(llm.calls) == 2
    assert llm.calls[1]["messages"][-1]["role"] == "tool"
    assert llm.calls[1]["messages"][-1]["tool_call_id"] == "call-1"


async def test_graph_handles_multiple_tool_calls(session_factory):
    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(
                    _tool_call("echo", {"query": "one"}, call_id="c1"),
                    _tool_call("echo", {"query": "two"}, call_id="c2"),
                ),
            ),
            LlmResponse(content="Both done"),
        ]
    )
    run_graph, steps = _graph_runner(
        llm, _tool_registry(), _context(session_factory)
    )

    outcome = await run_graph("two things")

    assert outcome.answer == "Both done"
    assert [item["tool_call_id"] for item in outcome.evidence] == ["c1", "c2"]
    assert [step["tool_call_id"] for step in steps if step["kind"] == "tool"] == [
        "c1",
        "c2",
    ]
    tool_messages = [
        message
        for message in llm.calls[1]["messages"]
        if message["role"] == "tool"
    ]
    assert [message["tool_call_id"] for message in tool_messages] == ["c1", "c2"]


async def test_graph_handles_unknown_and_malformed_tool_calls(session_factory):
    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(
                    _tool_call("unknown_tool", {"x": 1}, call_id="c1"),
                    _tool_call(
                        "echo",
                        None,
                        call_id="c2",
                        raw="{not-json",
                    ),
                ),
            ),
            LlmResponse(content="Recovered"),
        ]
    )
    run_graph, steps = _graph_runner(
        llm, _tool_registry(), _context(session_factory)
    )

    outcome = await run_graph("bad calls")

    assert outcome.answer == "Recovered"
    assert [item["error_code"] for item in outcome.evidence] == [
        "unknown_tool",
        "invalid_arguments",
    ]
    assert [step["status"] for step in steps if step["kind"] == "tool"] == [
        "failed",
        "failed",
    ]
    assert steps[1]["arguments"] == {"x": 1}
    assert steps[2]["arguments"] == {"raw_arguments": "{not-json"}


async def test_graph_stops_at_max_steps(session_factory):
    repeated = [
        LlmResponse(
            content=None,
            tool_calls=(_tool_call("echo", {"query": "again"}),),
        )
        for _ in range(5)
    ]
    llm = ScriptedLlm(repeated)
    run_graph, steps = _graph_runner(
        llm,
        _tool_registry(max_calls=10),
        _context(session_factory),
        max_steps=2,
    )

    outcome = await run_graph("loop")

    assert len(llm.calls) == 2
    assert [step["kind"] for step in steps].count("tool") == 1
    assert outcome.limitations == ["step_limit_reached"]
    assert outcome.answer
    assert sum(1 for step in steps if step["kind"] == "llm") == 2


async def test_graph_enforces_per_tool_call_budget(session_factory):
    repeated = [
        LlmResponse(
            content=None,
            tool_calls=(_tool_call("echo", {"query": "again"}),),
        )
        for _ in range(4)
    ] + [LlmResponse(content="done")]
    llm = ScriptedLlm(repeated)
    run_graph, steps = _graph_runner(
        llm,
        _tool_registry(max_calls=2),
        _context(session_factory),
        max_steps=6,
    )

    outcome = await run_graph("budget")

    assert [item["ok"] for item in outcome.evidence] == [
        True,
        True,
        False,
        False,
    ]
    assert [item["error_code"] for item in outcome.evidence][2:] == [
        "call_budget_exceeded",
        "call_budget_exceeded",
    ]
    assert outcome.answer == "done"
    assert sum(1 for step in steps if step["kind"] == "tool") == 4


async def test_graph_filters_tools_by_server_role(session_factory):
    class CuratorInput(ToolInput):
        note: str

    registry = _tool_registry()
    registry.register(
        ToolSpec(
            name="curate",
            description="Curator only.",
            input_model=CuratorInput,
            policy=ToolPolicy(minimum_role=UserRole.CURATOR),
            handler=lambda args, ctx: asyncio.sleep(0, result={"ok": True}),
        )
    )
    user_llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(_tool_call("curate", {"note": "x"}),),
            ),
            LlmResponse(content="Not allowed"),
        ]
    )
    user_graph, user_steps = _graph_runner(
        user_llm, registry, _context(session_factory, role=UserRole.USER)
    )

    outcome = await user_graph("curate")

    tool_names = [tool["function"]["name"] for tool in user_llm.calls[0]["tools"]]
    assert tool_names == ["echo"]
    assert outcome.evidence[0]["error_code"] == "forbidden"
    assert user_steps[1]["status"] == "failed"

    curator_llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(_tool_call("curate", {"note": "x"}),),
            ),
            LlmResponse(content="Allowed"),
        ]
    )
    curator_graph, _ = _graph_runner(
        curator_llm,
        registry,
        _context(session_factory, role=UserRole.CURATOR),
    )
    curator_outcome = await curator_graph("curate")
    assert {
        tool["function"]["name"] for tool in curator_llm.calls[0]["tools"]
    } == {"echo", "curate"}
    assert curator_outcome.evidence[0]["ok"] is True


async def test_graph_records_provider_failure_without_leaking_details(
    session_factory,
):
    llm = ScriptedLlm([RuntimeError("secret provider failure")])
    run_graph, steps = _graph_runner(
        llm, _tool_registry(), _context(session_factory)
    )

    with pytest.raises(LlmProviderError):
        await run_graph("fail")

    assert steps[0]["kind"] == "llm"
    assert steps[0]["status"] == "failed"
    assert steps[0]["error"] == {
        "code": "provider_error",
        "message": "LLM request failed.",
    }
    assert "secret" not in json.dumps(steps, default=str)


async def test_graph_enforces_total_timeout(session_factory):
    run_graph, _ = _graph_runner(
        SlowLlm(delay=1.0),
        _tool_registry(),
        _context(session_factory),
        total_timeout=0.02,
    )

    with pytest.raises(TimeoutError):
        await run_graph("slow")


async def test_graph_handles_tool_timeout(session_factory):
    async def slow(args, ctx):
        await asyncio.sleep(0.2)
        return {"late": True}

    registry = ToolRegistry()
    registry.register(
        ToolSpec(
            name="slow_tool",
            description="Slow tool.",
            input_model=EchoInput,
            policy=ToolPolicy(timeout_seconds=0.01, max_calls_per_run=2),
            handler=slow,
        )
    )
    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(_tool_call("slow_tool", {"query": "x"}),),
            ),
            LlmResponse(content="Tool unavailable"),
        ]
    )
    run_graph, steps = _graph_runner(
        llm, registry, _context(session_factory)
    )

    outcome = await run_graph("slow tool")

    assert outcome.answer == "Tool unavailable"
    assert outcome.evidence[0]["error_code"] == "timeout"
    assert steps[1]["status"] == "failed"
    assert steps[1]["error"]["code"] == "timeout"


# --- Execution persistence ---------------------------------------------------


async def test_execution_completes_run_and_persists_ordered_steps(
    session_factory,
):
    user, run = await _create_run(session_factory)
    product_id = await _create_catalogue_product(session_factory)
    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(
                    _tool_call(
                        "get_product",
                        {"product_id": str(product_id)},
                        call_id="call-product",
                    ),
                ),
                input_tokens=10,
                output_tokens=4,
                model_name="fake-model",
            ),
            LlmResponse(
                content="The Atlas Phone X is available.",
                input_tokens=12,
                output_tokens=6,
                model_name="fake-model",
            ),
        ]
    )
    service = AgentExecutionService(
        session_factory=session_factory,
        llm=llm,
        registry=build_catalogue_registry(),
    )

    result = await service.execute(
        run.id,
        user.id,
        UserRole.USER,
        "req-success",
    )

    assert result.run_id == run.id
    assert result.status == "completed"
    assert result.answer == "The Atlas Phone X is available."
    assert result.product_ids == [product_id]
    assert result.evidence[0].tool_name == "get_product"
    assert result.evidence[0].result["name"] == "Atlas Phone X"

    stored = await _load_run(session_factory, run.id)
    assert stored.status == "completed"
    assert stored.started_at is not None
    assert stored.finished_at is not None
    assert stored.model_name == "fake-model"
    assert stored.prompt_tokens == 22
    assert stored.completion_tokens == 10
    assert stored.error_message is None
    assert stored.output_data["answer"] == result.answer
    assert stored.output_data["product_ids"] == [str(product_id)]

    steps = await _load_steps(session_factory, run.id)
    assert [step.step_index for step in steps] == [0, 1, 2]
    assert [step.kind for step in steps] == ["llm", "tool", "llm"]
    assert [step.status for step in steps] == ["completed"] * 3
    assert steps[0].input_tokens == 10
    assert steps[0].output_tokens == 4
    assert steps[1].tool_name == "get_product"
    assert steps[1].tool_call_id == "call-product"
    assert steps[1].arguments == {"product_id": str(product_id)}
    assert steps[1].result_summary["ok"] is True
    assert all(step.latency_ms is not None and step.latency_ms >= 0 for step in steps)


async def test_execution_rejects_duplicate_and_foreign_claims(session_factory):
    user, run = await _create_run(session_factory)
    other, _ = await _create_run(session_factory)
    llm = ScriptedLlm([LlmResponse(content="Done", model_name="fake-model")])
    service = AgentExecutionService(
        session_factory=session_factory,
        llm=llm,
        registry=build_catalogue_registry(),
    )

    with pytest.raises(NotFoundError):
        await service.execute(run.id, other.id, UserRole.USER, "req-foreign")
    pending = await _load_run(session_factory, run.id)
    assert pending.status == "pending"

    await service.execute(run.id, user.id, UserRole.USER, "req-first")
    with pytest.raises(ConflictError):
        await service.execute(run.id, user.id, UserRole.USER, "req-second")

    stored = await _load_run(session_factory, run.id)
    assert stored.status == "completed"
    assert len(await _load_steps(session_factory, run.id)) == 1
    assert len(llm.calls) == 1


async def test_execution_marks_run_failed_on_provider_error(session_factory):
    user, run = await _create_run(session_factory)
    llm = ScriptedLlm([RuntimeError("secret provider detail")])
    service = AgentExecutionService(
        session_factory=session_factory,
        llm=llm,
        registry=build_catalogue_registry(),
    )

    with pytest.raises(AgentExecutionFailedError) as raised:
        await service.execute(run.id, user.id, UserRole.USER, "req-fail")

    assert "secret" not in str(raised.value)
    stored = await _load_run(session_factory, run.id)
    assert stored.status == "failed"
    assert stored.finished_at is not None
    assert stored.error_message == "LLM provider request failed."
    steps = await _load_steps(session_factory, run.id)
    assert len(steps) == 1
    assert steps[0].kind == "llm"
    assert steps[0].status == "failed"
    assert steps[0].error == {
        "code": "provider_error",
        "message": "LLM request failed.",
    }


async def test_execution_marks_run_failed_on_total_timeout(session_factory):
    user, run = await _create_run(session_factory)
    service = AgentExecutionService(
        session_factory=session_factory,
        llm=SlowLlm(delay=1.0),
        registry=build_catalogue_registry(),
        total_timeout_seconds=0.02,
    )

    with pytest.raises(AgentExecutionTimeoutError):
        await service.execute(run.id, user.id, UserRole.USER, "req-timeout")

    stored = await _load_run(session_factory, run.id)
    assert stored.status == "failed"
    assert stored.finished_at is not None
    assert stored.error_message == "Agent execution timed out."


async def test_execution_records_tool_failure_and_completes(session_factory):
    user, run = await _create_run(session_factory)
    missing_id = uuid4()
    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(
                    _tool_call(
                        "get_product",
                        {"product_id": str(missing_id)},
                        call_id="call-missing",
                    ),
                ),
            ),
            LlmResponse(content="I could not find that product."),
        ]
    )
    service = AgentExecutionService(
        session_factory=session_factory,
        llm=llm,
        registry=build_catalogue_registry(),
    )

    result = await service.execute(
        run.id, user.id, UserRole.USER, "req-tool-failure"
    )

    assert result.status == "completed"
    assert result.answer == "I could not find that product."
    assert result.evidence[0].ok is False
    assert result.evidence[0].error_code == "not_found"
    steps = await _load_steps(session_factory, run.id)
    assert steps[1].kind == "tool"
    assert steps[1].status == "failed"
    assert steps[1].error["code"] == "not_found"


async def test_execution_handles_tool_timeout_and_completes(session_factory):
    user, run = await _create_run(session_factory)
    registry = ToolRegistry()

    async def slow(args, ctx):
        await asyncio.sleep(0.2)
        return {"late": True}

    registry.register(
        ToolSpec(
            name="slow_tool",
            description="Slow tool.",
            input_model=EchoInput,
            policy=ToolPolicy(timeout_seconds=0.01, max_calls_per_run=2),
            handler=slow,
        )
    )
    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(_tool_call("slow_tool", {"query": "x"}),),
            ),
            LlmResponse(content="The tool timed out, so I cannot confirm."),
        ]
    )
    service = AgentExecutionService(
        session_factory=session_factory,
        llm=llm,
        registry=registry,
    )

    result = await service.execute(
        run.id, user.id, UserRole.USER, "req-tool-timeout"
    )

    assert result.status == "completed"
    assert result.evidence[0].error_code == "timeout"
    steps = await _load_steps(session_factory, run.id)
    assert steps[1].status == "failed"
    assert steps[1].error["code"] == "timeout"


async def test_execution_persists_redacted_arguments(session_factory):
    user, run = await _create_run(session_factory)
    product_id = await _create_catalogue_product(session_factory)
    secret = "sk-super-secret-value"
    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(
                    _tool_call(
                        "get_product",
                        {
                            "product_id": str(product_id),
                            "api_key": secret,
                            "password": "hunter2",
                        },
                    ),
                ),
            ),
            LlmResponse(content="I could not use those arguments."),
        ]
    )
    service = AgentExecutionService(
        session_factory=session_factory,
        llm=llm,
        registry=build_catalogue_registry(),
    )

    result = await service.execute(run.id, user.id, UserRole.USER, "req-redact")

    steps = await _load_steps(session_factory, run.id)
    assert steps[1].arguments == {
        "product_id": str(product_id),
        "api_key": "[REDACTED]",
        "password": "[REDACTED]",
    }
    assert result.evidence[0].arguments == {
        "product_id": str(product_id),
        "api_key": "[REDACTED]",
        "password": "[REDACTED]",
    }
    stored = await _load_run(session_factory, run.id)
    serialized = json.dumps(
        {
            "output": stored.output_data,
            "result": result.model_dump(mode="json"),
            "arguments": steps[1].arguments,
        },
        default=str,
    )
    assert secret not in serialized
    assert "hunter2" not in serialized


# --- API endpoint ------------------------------------------------------------


async def test_execute_requires_authentication(client):
    response = await client.post(f"/api/v1/agent-runs/{uuid4()}/execute")

    assert response.status_code == 401


async def test_execute_returns_503_when_disabled_and_does_not_claim(
    client, session_factory, user_a, db_session
):
    _, headers = user_a
    _, run_id = await _create_api_run(client, headers)
    config = _settings(agent_enabled=False)
    app.dependency_overrides[get_agent_settings] = lambda: config
    app.dependency_overrides[get_session_factory] = lambda: session_factory

    response = await client.post(
        f"/api/v1/agent-runs/{run_id}/execute", headers=headers
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Agent execution is disabled"
    run = await _load_run(session_factory, UUID(run_id))
    assert run.status == "pending"
    assert await _load_steps(session_factory, UUID(run_id)) == []


async def test_execute_returns_503_when_provider_key_missing(
    client, session_factory, user_a
):
    _, headers = user_a
    _, run_id = await _create_api_run(client, headers)
    config = _settings(openai_api_key=None)
    app.dependency_overrides[get_agent_settings] = lambda: config
    app.dependency_overrides[get_session_factory] = lambda: session_factory

    response = await client.post(
        f"/api/v1/agent-runs/{run_id}/execute", headers=headers
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Agent provider is not configured"
    run = await _load_run(session_factory, UUID(run_id))
    assert run.status == "pending"


async def test_execute_foreign_run_is_not_found(
    client, session_factory, user_a, user_b
):
    _, headers_a = user_a
    _, headers_b = user_b
    _, run_id = await _create_api_run(client, headers_a)
    llm = ScriptedLlm([LlmResponse(content="Should not run")])
    _enable_agent_dependencies(session_factory, llm)

    response = await client.post(
        f"/api/v1/agent-runs/{run_id}/execute", headers=headers_b
    )

    assert response.status_code == 404
    assert (await _load_run(session_factory, UUID(run_id))).status == "pending"
    assert llm.calls == []


async def test_execute_rejects_non_pending_run(
    client, session_factory, user_a, db_session
):
    _, headers = user_a
    _, run_id = await _create_api_run(client, headers)
    run = await _load_run(session_factory, UUID(run_id))
    run.status = "completed"
    db_session.add(run)
    await db_session.commit()
    llm = ScriptedLlm([LlmResponse(content="Should not run")])
    _enable_agent_dependencies(session_factory, llm)

    response = await client.post(
        f"/api/v1/agent-runs/{run_id}/execute", headers=headers
    )

    assert response.status_code == 409
    assert llm.calls == []


async def test_execute_endpoint_success_response_schema_and_forged_fields_ignored(
    client,
    session_factory,
    user_a,
    curator_headers,
):
    _, headers = user_a
    product = await create_product(
        client, name="Atlas Phone X", headers=curator_headers
    )
    _, run_id = await _create_api_run(
        client, headers, query="Search my saved catalogue for Atlas Phone X"
    )
    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(
                    _tool_call(
                        "get_product",
                        {"product_id": product["id"]},
                        call_id="call-1",
                    ),
                ),
                input_tokens=10,
                output_tokens=3,
                model_name="fake-model",
            ),
            LlmResponse(
                content="Atlas Phone X is in the catalogue.",
                input_tokens=8,
                output_tokens=5,
                model_name="fake-model",
            ),
        ]
    )
    _enable_agent_dependencies(session_factory, llm)

    response = await client.post(
        f"/api/v1/agent-runs/{run_id}/execute",
        headers=headers,
        json={
            "status": "completed",
            "prompt_tokens": 999,
            "completion_tokens": 999,
            "model_name": "forged",
        },
    )

    assert response.status_code == 200, response.text
    body = AgentExecutionRead.model_validate(response.json())
    assert set(response.json()) == {
        "run_id",
        "status",
        "answer",
        "evidence",
        "product_ids",
        "limitations",
    }
    assert body.run_id == UUID(run_id)
    assert body.status == "completed"
    assert body.answer == "Atlas Phone X is in the catalogue."
    assert body.product_ids == [UUID(product["id"])]
    assert body.evidence[0].tool_name == "get_product"
    assert body.evidence[0].result["name"] == "Atlas Phone X"

    stored = await _load_run(session_factory, UUID(run_id))
    assert stored.status == "completed"
    assert stored.model_name == "fake-model"
    assert stored.prompt_tokens == 18
    assert stored.completion_tokens == 8


async def test_execute_endpoint_duplicate_returns_conflict(
    client, session_factory, user_a
):
    _, headers = user_a
    _, run_id = await _create_api_run(client, headers, query="hello")
    llm = ScriptedLlm([LlmResponse(content="First answer", model_name="fake-model")])
    _enable_agent_dependencies(session_factory, llm)

    first = await client.post(
        f"/api/v1/agent-runs/{run_id}/execute", headers=headers
    )
    second = await client.post(
        f"/api/v1/agent-runs/{run_id}/execute", headers=headers
    )

    assert first.status_code == 200
    assert second.status_code == 409
    assert (await _load_run(session_factory, UUID(run_id))).status == "completed"
    assert len(await _load_steps(session_factory, UUID(run_id))) == 1
    assert len(llm.calls) == 1


async def test_execute_endpoint_provider_failure_returns_sanitized_502(
    client, session_factory, user_a
):
    _, headers = user_a
    _, run_id = await _create_api_run(client, headers)
    llm = ScriptedLlm([RuntimeError("secret internal provider detail")])
    _enable_agent_dependencies(session_factory, llm)

    response = await client.post(
        f"/api/v1/agent-runs/{run_id}/execute", headers=headers
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "Agent execution failed"
    assert "secret" not in response.text
    stored = await _load_run(session_factory, UUID(run_id))
    assert stored.status == "failed"
    assert stored.error_message == "LLM provider request failed."


async def test_execute_endpoint_timeout_returns_504_and_marks_failed(
    client, session_factory, user_a
):
    _, headers = user_a
    _, run_id = await _create_api_run(client, headers)
    _enable_agent_dependencies(
        session_factory,
        SlowLlm(delay=1.0),
        agent_total_timeout_seconds=0.02,
    )

    response = await client.post(
        f"/api/v1/agent-runs/{run_id}/execute", headers=headers
    )

    assert response.status_code == 504
    assert response.json()["detail"] == "Agent execution timed out"
    stored = await _load_run(session_factory, UUID(run_id))
    assert stored.status == "failed"
    assert stored.error_message == "Agent execution timed out."


async def test_execution_persists_cancelled_state_on_cancellation(
    session_factory, user_a
):
    user, _ = user_a
    user_id = UUID(user["id"])
    async with session_factory() as session:
        shopping_session = ShoppingSession(user_id=user_id, query="cancel test")
        session.add(shopping_session)
        await session.flush()
        run = AgentRun(
            session_id=shopping_session.id,
            agent_name="shopping-assistant",
            status="pending",
            input_data={"query": "cancel test"},
        )
        session.add(run)
        await session.commit()
        run_id = run.id

    entered = asyncio.Event()

    class _SlowCancelLlm:
        model = "fake-model"

        async def complete(self, messages, tools):
            entered.set()
            await asyncio.sleep(10)

    service = AgentExecutionService(
        session_factory=session_factory,
        llm=_SlowCancelLlm(),
        registry=build_catalogue_registry(),
    )

    task = asyncio.create_task(
        service.execute(run_id, user_id, UserRole.USER, "req-cancel")
    )
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    stored = await _load_run(session_factory, run_id)
    assert stored.status == "cancelled"
    assert stored.error_message == "Agent execution cancelled."
    assert stored.finished_at is not None


async def test_execution_cancellation_during_cleanup_does_not_mask_original(
    session_factory, user_a, monkeypatch
):
    user, _ = user_a
    user_id = UUID(user["id"])
    async with session_factory() as session:
        shopping_session = ShoppingSession(user_id=user_id, query="cancel cleanup test")
        session.add(shopping_session)
        await session.flush()
        run = AgentRun(
            session_id=shopping_session.id,
            agent_name="shopping-assistant",
            status="pending",
            input_data={"query": "cancel cleanup test"},
        )
        session.add(run)
        await session.commit()
        run_id = run.id

    entered = asyncio.Event()

    class _SlowCancelLlm:
        model = "fake-model"

        async def complete(self, messages, tools):
            entered.set()
            await asyncio.sleep(10)

    from app.services import AgentRunService

    async def _cancel_update(*args, **kwargs):
        raise asyncio.CancelledError()

    monkeypatch.setattr(AgentRunService, "update_execution", _cancel_update)

    service = AgentExecutionService(
        session_factory=session_factory,
        llm=_SlowCancelLlm(),
        registry=build_catalogue_registry(),
    )

    task = asyncio.create_task(
        service.execute(run_id, user_id, UserRole.USER, "req-cancel-2")
    )
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_get_run_steps_endpoint_enforces_ownership_and_order(
    client,
    session_factory,
    user_a,
    user_b,
):
    from app.repositories import AgentRunStepRepository

    _, owner_headers = user_a
    _, other_headers = user_b

    session_resp = await client.post(
        "/api/v1/shopping-sessions/",
        json={"query": "Find HP elitebook 1050 G1"},
        headers=owner_headers,
    )
    assert session_resp.status_code == 201
    session_id = session_resp.json()["id"]

    run_resp = await client.post(
        "/api/v1/agent-runs/",
        json={
            "session_id": session_id,
            "agent_name": "shopai_consumer_agent",
            "input_data": {"query": "Find HP elitebook 1050 G1"},
        },
        headers=owner_headers,
    )
    assert run_resp.status_code == 201
    run_id = run_resp.json()["id"]

    async with session_factory() as db:
        repo = AgentRunStepRepository(db)
        await repo.create(
            run_id=UUID(run_id),
            step_index=1,
            kind="tool",
            status="completed",
            tool_name="search_catalogue",
            tool_call_id="call-1",
            arguments={"q": "HP elitebook 1050 G1", "api_key": "sk-secret"},
            result_summary={"ok": True, "data": {"items": [], "total": 0}},
            latency_ms=9,
        )
        await repo.create(
            run_id=UUID(run_id),
            step_index=0,
            kind="llm",
            status="completed",
            arguments={"model": "gpt-4o-mini"},
            result_summary={"tool_calls": ["search_catalogue"], "has_content": False},
            latency_ms=250,
            input_tokens=40,
            output_tokens=12,
        )
        await db.commit()

    # Unauthenticated rejected
    anon = await client.get(f"/api/v1/agent-runs/{run_id}/steps")
    assert anon.status_code == 401

    # Foreign user gets 404 (ownership enforced)
    foreign = await client.get(
        f"/api/v1/agent-runs/{run_id}/steps",
        headers=other_headers,
    )
    assert foreign.status_code == 404

    # Missing run gets 404
    missing = await client.get(
        f"/api/v1/agent-runs/{uuid4()}/steps",
        headers=owner_headers,
    )
    assert missing.status_code == 404

    # Owner receives ordered, redacted steps
    owner = await client.get(
        f"/api/v1/agent-runs/{run_id}/steps",
        headers=owner_headers,
    )
    assert owner.status_code == 200
    payload = owner.json()
    assert [step["step_index"] for step in payload] == [0, 1]
    assert payload[0]["kind"] == "llm"
    assert payload[1]["tool_name"] == "search_catalogue"
    assert payload[1]["arguments"]["q"] == "HP elitebook 1050 G1"
    assert payload[1]["arguments"]["api_key"] == "[REDACTED]"
    assert "sk-secret" not in owner.text
