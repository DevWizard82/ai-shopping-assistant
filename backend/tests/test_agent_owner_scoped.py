"""Deterministic tests for A5.5 owner-scoped agent read tools."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.context import AgentContext
from app.agents.executor import AgentExecutionService
from app.agents.graph import GraphLimits, build_agent_graph
from app.agents.llm import LlmResponse, LlmToolCall
from app.agents.policies import ToolPolicy
from app.agents.tools.defaults import build_agent_registry
from app.agents.tools.owner_scoped import build_owner_scoped_registry
from app.agents.tools.registry import ToolErrorCode
from app.core.exceptions import NotFoundError
from app.core.roles import UserRole
from app.customs import PRODUCTION_RULE_REGISTRY
from app.fx import ManualExchangeRateProvider
from app.models import (
    AgentRun,
    LandedCostEstimate,
    Product,
    ProductListing,
    Retailer,
    SearchResult,
    ShippingProfile,
    ShoppingSession,
    User,
)
from app.repositories import AgentRunStepRepository
from app.schemas.landed_cost import LandedCostEstimateCreate
from app.services.landed_cost import LandedCostService
from app.services.landed_cost_insight import LandedCostInsightService
from app.services.search_result import SearchResultService
from app.services.shipping import ShippingProfileService
from app.services.shopping import ShoppingSessionService

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)

OWNER_SCOPED_TOOLS = {
    "get_shopping_session",
    "get_session_results",
    "get_landed_cost_estimate",
    "get_landed_cost_insight",
    "get_shipping_profile",
}

CATALOGUE_TOOLS = {
    "search_catalogue",
    "get_product",
    "search_listings",
    "get_product_offers",
    "get_normalized_product",
    "match_products",
}

PRICING_TOOLS = {
    "get_price_statistics",
    "compare_product_offers",
    "evaluate_product_deal",
}

# --- Fixtures ----------------------------------------------------------------


async def _create_user(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    role: str = "user",
) -> UUID:
    async with session_factory() as session:
        user = User(
            email=f"owner-scoped-{uuid4()}@example.com",
            role=role,
            is_active=True,
        )
        session.add(user)
        await session.commit()
        return user.id


async def _create_shopping_session(
    session_factory: async_sessionmaker[AsyncSession],
    user_id: UUID,
    *,
    query: str = "best phone under budget",
) -> UUID:
    async with session_factory() as session:
        shopping_session = ShoppingSession(user_id=user_id, query=query)
        session.add(shopping_session)
        await session.commit()
        return shopping_session.id


async def _create_search_result(
    session_factory: async_sessionmaker[AsyncSession],
    session_id: UUID,
    *,
    rank: int,
    notes: str = "stored note",
) -> UUID:
    async with session_factory() as session:
        result = SearchResult(
            session_id=session_id,
            rank=rank,
            relevance_score=0.75,
            notes=notes,
            captured_price=Decimal("99.99"),
            captured_currency="MAD",
        )
        session.add(result)
        await session.commit()
        return result.id


async def _create_shipping_profile(
    session_factory: async_sessionmaker[AsyncSession],
    user_id: UUID,
    *,
    city: str = "Casablanca",
    is_default: bool = True,
) -> UUID:
    async with session_factory() as session:
        profile = ShippingProfile(
            user_id=user_id,
            country_code="MA",
            city=city,
            postal_code="20000",
            preferred_currency="MAD",
            is_default=is_default,
        )
        session.add(profile)
        await session.commit()
        return profile.id


async def _create_product(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    name: str = "Atlas Phone X",
) -> UUID:
    async with session_factory() as session:
        product = Product(
            name=name,
            brand="Atlas",
            category="electronics.smartphone",
            attributes={},
            status="active",
        )
        session.add(product)
        await session.commit()
        return product.id


async def _create_listing(
    session_factory: async_sessionmaker[AsyncSession],
    product_id: UUID,
    *,
    price: str = "500.00",
    currency: str = "MAD",
) -> dict:
    async with session_factory() as session:
        retailer = Retailer(
            name=f"OwnerScopedRetailer-{uuid4()}",
            country_code="FR",
            is_active=True,
        )
        session.add(retailer)
        await session.flush()
        listing = ProductListing(
            product_id=product_id,
            retailer_id=retailer.id,
            title="Owner-scoped offer",
            url=f"https://example.invalid/{uuid4()}",
            price=Decimal(price),
            currency=currency,
            availability="in_stock",
            condition="new",
            last_checked_at=NOW - timedelta(minutes=5),
            external_id=f"SKU-{uuid4()}",
        )
        session.add(listing)
        await session.commit()
        return {
            "id": listing.id,
            "product_id": product_id,
            "retailer_id": retailer.id,
            "title": listing.title,
            "url": listing.url,
            "price": price,
            "currency": currency,
        }


def _line(
    component: str,
    status: str,
    *,
    amount: dict | None = None,
    explanation: str = "fixture",
    provenance: str | None = None,
    rule: dict | None = None,
) -> dict:
    return {
        "component": component,
        "status": status,
        "amount": amount,
        "source_amount": None,
        "exchange_rate": None,
        "basis": None,
        "rate": None,
        "rule": rule,
        "explanation": explanation,
        "provenance": provenance,
    }


async def _persist_estimate(
    session_factory: async_sessionmaker[AsyncSession],
    user_id: UUID,
    listing: dict,
    *,
    status: str = "partial",
    exact: str = "1234.567890123456789",
    total: str = "1234.57",
    customs_status: str = "unsupported",
    customs_reasons: tuple[str, ...] = ("no rule exists for jurisdiction MA",),
    lines: list[dict] | None = None,
    missing: list[dict] | None = None,
    fx_errors: list[dict] | None = None,
    fx_snapshots: list[dict] | None = None,
    rule_references: list[dict] | None = None,
    created_at: datetime | None = None,
) -> UUID:
    created = created_at or NOW - timedelta(hours=1)
    fx_observed_at = NOW - timedelta(minutes=5)
    fx_captured_at = NOW - timedelta(minutes=10)
    if fx_snapshots is None:
        fx_snapshots = [
            {
                "base": "EUR",
                "quote": "MAD",
                "rate": "10.8500",
                "source": "test-fx",
                "observed_at": fx_observed_at.isoformat(),
                "captured_at": fx_captured_at.isoformat(),
                "provider_id": "test-provider",
                "metadata": {"pair": "EUR/MAD"},
            }
        ]
    if rule_references is None:
        rule_references = [
            {
                "rule_id": "test.rule",
                "version": "1",
                "component": "customs_duty",
                "source": "https://example.invalid/rule",
            }
        ]
    if lines is None:
        lines = [
            _line(
                "item_price",
                "known",
                amount={
                    "amount": listing["price"],
                    "currency": listing["currency"],
                },
                provenance="listing snapshot",
            ),
            _line("customs_duty", "unknown"),
        ]
    if missing is None:
        missing = []
    if fx_errors is None:
        fx_errors = []

    input_snapshot = {
        "listing_id": str(listing["id"]),
        "product_id": str(listing["product_id"]),
        "retailer_id": str(listing["retailer_id"]),
        "listing_title": listing["title"],
        "listing_url": listing["url"],
        "item_price": {
            "amount": listing["price"],
            "currency": listing["currency"],
        },
        "import_regime": "personal",
        "hs_code": "8517.13",
        "country_of_origin": "FR",
        "as_of": "2026-01-01",
        "logistics": [
            {
                "component": "international_shipping",
                "status": "known",
                "amount": {"amount": "50.00", "currency": "MAD"},
                "source": "fixture carrier",
                "quote_reference": "Q-1",
                "observed_at": (NOW - timedelta(minutes=5)).isoformat(),
                "shipment": {
                    "origin_country": "FR",
                    "destination_country": "MA",
                    "origin_postal_code": None,
                    "destination_postal_code": "20000",
                    "shipment_date": None,
                },
                "explanation": "fixture shipping",
            }
        ],
    }
    unavailable = status == "unavailable"
    calculation_snapshot = {
        "status": status,
        "is_complete": status == "complete",
        "display_currency": "MAD",
        "as_of": "2026-01-01",
        "item_price": {
            "amount": listing["price"],
            "currency": listing["currency"],
        },
        "known_subtotal": (
            None
            if unavailable
            else {"amount": exact, "currency": "MAD"}
        ),
        "estimated_subtotal": None,
        "exact_total": (
            None if unavailable else {"amount": exact, "currency": "MAD"}
        ),
        "total": (
            None if unavailable else {"amount": total, "currency": "MAD"}
        ),
        "calculator_version": "1",
        "rounding_scale": 2,
        "rounding_mode": "ROUND_HALF_UP",
        "lines": lines,
        "missing": missing,
        "fx_snapshots": fx_snapshots,
        "fx_errors": fx_errors,
        "rule_references": rule_references,
        "customs_resolution": {
            "status": customs_status,
            "reasons": list(customs_reasons),
        },
    }
    async with session_factory() as session:
        estimate = LandedCostEstimate(
            user_id=user_id,
            listing_id=listing["id"],
            status=status,
            display_currency="MAD",
            item_price_amount=Decimal(listing["price"]),
            item_price_currency=listing["currency"],
            known_subtotal_amount=(
                None if unavailable else Decimal(exact)
            ),
            estimated_subtotal_amount=None,
            exact_total_amount=(None if unavailable else Decimal(exact)),
            total_amount=(None if unavailable else Decimal(total)),
            calculator_version="1",
            rounding_scale=2,
            rounding_mode="ROUND_HALF_UP",
            input_snapshot=input_snapshot,
            calculation_snapshot=calculation_snapshot,
            created_at=created,
            updated_at=created,
        )
        session.add(estimate)
        await session.commit()
        return estimate.id


async def _create_estimate_with_service(
    session_factory: async_sessionmaker[AsyncSession],
    user_id: UUID,
    listing_id: UUID,
    *,
    provider: ManualExchangeRateProvider | None = None,
    shipping: dict | None = None,
    insurance: dict | None = None,
    domestic_delivery: dict | None = None,
) -> LandedCostEstimate:
    async with session_factory() as session:
        service = LandedCostService(
            session,
            provider or ManualExchangeRateProvider(),
            PRODUCTION_RULE_REGISTRY,
            fx_max_age=timedelta(hours=24),
            clock=lambda: NOW,
        )
        payload = {
            "listing_id": listing_id,
            "import_regime": "personal",
            "as_of": NOW.date(),
        }
        if shipping is not None:
            payload["shipping"] = shipping
        if insurance is not None:
            payload["insurance"] = insurance
        if domestic_delivery is not None:
            payload["domestic_delivery"] = domestic_delivery
        return await service.create_estimate(
            user_id,
            LandedCostEstimateCreate.model_validate(payload),
        )


def _context(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    user_id: UUID,
    session_id: UUID,
    role: UserRole = UserRole.USER,
    clock=NOW,
) -> AgentContext:
    return AgentContext(
        user_id=user_id,
        role=role,
        session_id=session_id,
        run_id=uuid4(),
        request_id="req-owner-scoped",
        session_factory=session_factory,
        clock=lambda: clock,
    )


async def _create_run(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    query: str = "compare my saved shopping session",
) -> tuple[User, ShoppingSession, AgentRun]:
    async with session_factory() as session:
        user = User(
            email=f"owner-run-{uuid4()}@example.com",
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
            status="pending",
            input_data={},
        )
        session.add(run)
        await session.commit()
        return user, shopping_session, run


class ScriptedLlm:
    model = "fake-model"

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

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


def _tool_call(name: str, arguments: dict, call_id: str = "call-1"):
    return LlmToolCall(
        id=call_id,
        name=name,
        arguments=arguments,
        raw_arguments=json.dumps(arguments),
    )


# --- Registry, schemas, role filtering -------------------------------------


def test_owner_scoped_registry_tools_are_read_only_bounded_and_strict():
    registry = build_owner_scoped_registry()
    specs = registry.tools_for(UserRole.USER)
    assert {spec.name for spec in specs} == OWNER_SCOPED_TOOLS
    for spec in specs:
        assert spec.policy.owner_scoped is True
        assert spec.policy.mutating is False
        assert spec.policy.requires_confirmation is False
        assert spec.policy.minimum_role is UserRole.USER
        assert spec.policy.timeout_seconds > 0
        assert spec.policy.max_calls_per_run >= 1
        contract = spec.public_contract(UserRole.USER)
        assert "handler" not in contract
        assert contract["input_schema"]["additionalProperties"] is False
        properties = contract["input_schema"].get("properties", {})
        assert not ({"user_id", "owner_id", "role"} & set(properties))


def test_combined_registry_preserves_all_tools_and_role_filtering():
    registry = build_agent_registry()
    expected = CATALOGUE_TOOLS | PRICING_TOOLS | OWNER_SCOPED_TOOLS | {"discover_products"}
    for role in (UserRole.USER, UserRole.CURATOR, UserRole.ADMIN):
        assert {spec.name for spec in registry.tools_for(role)} == expected
        contracts = registry.contracts_for(role)
        assert {contract["name"] for contract in contracts} == expected
        assert all("handler" not in contract for contract in contracts)
    assert registry.get("discover_products").policy.requires_confirmation
    assert all(
        not spec.policy.mutating
        for spec in registry.tools_for(UserRole.USER)
        if spec.name != "discover_products"
    )


@pytest.mark.parametrize(
    ("tool_name", "arguments"),
    [
        ("get_shopping_session", {"session_id": "not-a-uuid"}),
        ("get_shopping_session", {"user_id": str(uuid4())}),
        ("get_shopping_session", {"owner_id": str(uuid4())}),
        ("get_shopping_session", {"role": "admin"}),
        ("get_session_results", {"session_id": "not-a-uuid"}),
        ("get_session_results", {"user_id": str(uuid4())}),
        ("get_session_results", {"owner_id": str(uuid4())}),
        ("get_session_results", {"role": "admin"}),
        ("get_session_results", {"limit": 10}),
        ("get_landed_cost_estimate", {}),
        ("get_landed_cost_estimate", {"estimate_id": "not-a-uuid"}),
        (
            "get_landed_cost_estimate",
            {"estimate_id": str(uuid4()), "user_id": str(uuid4())},
        ),
        (
            "get_landed_cost_estimate",
            {"estimate_id": str(uuid4()), "owner_id": str(uuid4())},
        ),
        (
            "get_landed_cost_estimate",
            {"estimate_id": str(uuid4()), "role": "admin"},
        ),
        (
            "get_landed_cost_estimate",
            {"estimate_id": str(uuid4()), "total": "1.00"},
        ),
        (
            "get_landed_cost_insight",
            {"estimate_id": str(uuid4())},
        ),
        (
            "get_landed_cost_insight",
            {"estimate_id": "not-a-uuid", "target_listing_id": str(uuid4())},
        ),
        (
            "get_landed_cost_insight",
            {"estimate_id": str(uuid4()), "target_listing_id": "not-a-uuid"},
        ),
        (
            "get_landed_cost_insight",
            {
                "estimate_id": str(uuid4()),
                "target_listing_id": str(uuid4()),
                "user_id": str(uuid4()),
            },
        ),
        (
            "get_landed_cost_insight",
            {
                "estimate_id": str(uuid4()),
                "target_listing_id": str(uuid4()),
                "owner_id": str(uuid4()),
            },
        ),
        (
            "get_landed_cost_insight",
            {
                "estimate_id": str(uuid4()),
                "target_listing_id": str(uuid4()),
                "role": "admin",
            },
        ),
        (
            "get_landed_cost_insight",
            {
                "estimate_id": str(uuid4()),
                "target_listing_id": str(uuid4()),
                "final_cost": "1.00",
            },
        ),
        ("get_shipping_profile", {"profile_id": "not-a-uuid"}),
        ("get_shipping_profile", {"user_id": str(uuid4())}),
        ("get_shipping_profile", {"owner_id": str(uuid4())}),
        ("get_shipping_profile", {"role": "admin"}),
        ("get_shipping_profile", {"city": "Rabat"}),
    ],
)
async def test_owner_scoped_tools_reject_invalid_and_forbidden_arguments(
    session_factory, tool_name, arguments
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)
    result = await build_owner_scoped_registry().execute(
        tool_name,
        arguments,
        _context(
            session_factory,
            user_id=owner_id,
            session_id=session_id,
        ),
    )
    assert result.ok is False
    assert result.error is not None
    assert result.error.code == ToolErrorCode.INVALID_ARGUMENTS
    assert result.untrusted_content is True


# --- Shopping sessions and search results ---------------------------------


async def test_owner_reads_own_session_and_results_with_default_current_session(
    session_factory,
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(
        session_factory, owner_id, query="phone for travel"
    )
    await _create_search_result(session_factory, session_id, rank=2, notes="second")
    await _create_search_result(session_factory, session_id, rank=1, notes="first")
    context = _context(
        session_factory, user_id=owner_id, session_id=session_id
    )
    registry = build_owner_scoped_registry()

    explicit = await registry.execute(
        "get_shopping_session", {"session_id": str(session_id)}, context
    )
    assert explicit.ok is True
    assert explicit.data["id"] == str(session_id)
    assert explicit.data["query"] == "phone for travel"
    assert explicit.data["user_id"] == str(owner_id)

    current = await registry.execute("get_shopping_session", {}, context)
    assert current.ok is True
    assert current.data["id"] == str(session_id)

    results = await registry.execute(
        "get_session_results", {"session_id": str(session_id)}, context
    )
    assert results.ok is True
    assert results.data["session_id"] == str(session_id)
    assert results.data["count"] == 2
    assert [item["rank"] for item in results.data["items"]] == [1, 2]
    assert [item["notes"] for item in results.data["items"]] == ["first", "second"]
    assert results.data["items"][0]["captured_price"] == "99.99"

    current_results = await registry.execute("get_session_results", {}, context)
    assert current_results.ok is True
    assert current_results.data["count"] == 2


async def test_foreign_user_cannot_read_session_or_results(session_factory):
    owner_id = await _create_user(session_factory)
    foreign_id = await _create_user(session_factory)
    owner_session_id = await _create_shopping_session(
        session_factory, owner_id, query="private session"
    )
    await _create_search_result(session_factory, owner_session_id, rank=1)
    foreign_session_id = await _create_shopping_session(session_factory, foreign_id)
    context = _context(
        session_factory, user_id=foreign_id, session_id=foreign_session_id
    )
    registry = build_owner_scoped_registry()

    for tool_name in ("get_shopping_session", "get_session_results"):
        result = await registry.execute(
            tool_name, {"session_id": str(owner_session_id)}, context
        )
        assert result.ok is False
        assert result.error is not None
        assert result.error.code == ToolErrorCode.NOT_FOUND
        assert result.error.message == "Resource not found."
        assert result.data is None
        assert "private session" not in result.model_dump_json()

    foreign_results = await registry.execute("get_session_results", {}, context)
    assert foreign_results.ok is True
    assert foreign_results.data == {
        "session_id": str(foreign_session_id),
        "items": [],
        "count": 0,
    }


async def test_missing_session_and_results_return_safe_not_found(session_factory):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)
    context = _context(
        session_factory, user_id=owner_id, session_id=session_id
    )
    registry = build_owner_scoped_registry()

    for tool_name in ("get_shopping_session", "get_session_results"):
        missing = await registry.execute(
            tool_name, {"session_id": str(uuid4())}, context
        )
        assert missing.ok is False
        assert missing.error is not None
        assert missing.error.code == ToolErrorCode.NOT_FOUND
        assert missing.error.message == "Resource not found."


async def test_session_tools_delegate_to_services_with_context_identity(
    session_factory, monkeypatch
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)
    await _create_search_result(session_factory, session_id, rank=1)
    calls: list[tuple] = []
    original_get_session = ShoppingSessionService.get_session
    original_get_results = SearchResultService.get_session_results

    async def tracked_get_session(self, requested_session_id, user_id):
        calls.append(
            ("session", requested_session_id, user_id, self.session)
        )
        return await original_get_session(self, requested_session_id, user_id)

    async def tracked_get_results(self, requested_session_id, user_id):
        calls.append(
            ("results", requested_session_id, user_id, self.session)
        )
        return await original_get_results(
            self, requested_session_id, user_id
        )

    monkeypatch.setattr(ShoppingSessionService, "get_session", tracked_get_session)
    monkeypatch.setattr(
        SearchResultService, "get_session_results", tracked_get_results
    )
    context = _context(
        session_factory, user_id=owner_id, session_id=session_id
    )
    registry = build_owner_scoped_registry()

    assert (
        await registry.execute(
            "get_shopping_session", {"session_id": str(session_id)}, context
        )
    ).ok is True
    assert (
        await registry.execute(
            "get_session_results", {"session_id": str(session_id)}, context
        )
    ).ok is True
    assert [call[0] for call in calls] == ["session", "results"]
    assert all(call[1] == session_id for call in calls)
    assert all(call[2] == owner_id for call in calls)
    assert calls[0][3] is not calls[1][3]


# --- Shipping profiles -------------------------------------------------------


async def test_shipping_profile_ownership_and_default_profile(session_factory):
    owner_id = await _create_user(session_factory)
    foreign_id = await _create_user(session_factory)
    owner_session_id = await _create_shopping_session(session_factory, owner_id)
    foreign_session_id = await _create_shopping_session(session_factory, foreign_id)
    default_id = await _create_shipping_profile(
        session_factory, owner_id, city="Casablanca", is_default=True
    )
    other_id = await _create_shipping_profile(
        session_factory, owner_id, city="Rabat", is_default=False
    )
    registry = build_owner_scoped_registry()
    owner_context = _context(
        session_factory, user_id=owner_id, session_id=owner_session_id
    )
    foreign_context = _context(
        session_factory, user_id=foreign_id, session_id=foreign_session_id
    )

    default = await registry.execute(
        "get_shipping_profile", {}, owner_context
    )
    assert default.ok is True
    assert default.data["id"] == str(default_id)
    assert default.data["city"] == "Casablanca"
    assert default.data["is_default"] is True

    explicit = await registry.execute(
        "get_shipping_profile", {"profile_id": str(other_id)}, owner_context
    )
    assert explicit.ok is True
    assert explicit.data["id"] == str(other_id)
    assert explicit.data["city"] == "Rabat"

    for target in (default_id, other_id, uuid4()):
        foreign = await registry.execute(
            "get_shipping_profile",
            {"profile_id": str(target)},
            foreign_context,
        )
        assert foreign.ok is False
        assert foreign.error is not None
        assert foreign.error.code == ToolErrorCode.NOT_FOUND
        assert foreign.error.message == "Resource not found."
        assert "Casablanca" not in foreign.model_dump_json()
        assert "Rabat" not in foreign.model_dump_json()

    foreign_default = await registry.execute(
        "get_shipping_profile", {}, foreign_context
    )
    assert foreign_default.ok is False
    assert foreign_default.error.code == ToolErrorCode.NOT_FOUND


async def test_shipping_profile_tool_delegates_to_service(
    session_factory, monkeypatch
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)
    profile_id = await _create_shipping_profile(session_factory, owner_id)
    calls: list[tuple] = []
    original_get_profile = ShippingProfileService.get_profile
    original_get_default = ShippingProfileService.get_default_profile

    async def tracked_get_profile(self, requested_id, user_id):
        calls.append(("explicit", requested_id, user_id))
        return await original_get_profile(self, requested_id, user_id)

    async def tracked_get_default(self, user_id):
        calls.append(("default", None, user_id))
        return await original_get_default(self, user_id)

    monkeypatch.setattr(
        ShippingProfileService, "get_profile", tracked_get_profile
    )
    monkeypatch.setattr(
        ShippingProfileService, "get_default_profile", tracked_get_default
    )
    context = _context(
        session_factory, user_id=owner_id, session_id=session_id
    )
    registry = build_owner_scoped_registry()

    assert (
        await registry.execute(
            "get_shipping_profile", {"profile_id": str(profile_id)}, context
        )
    ).ok is True
    assert (
        await registry.execute("get_shipping_profile", {}, context)
    ).ok is True
    assert calls == [
        ("explicit", profile_id, owner_id),
        ("default", None, owner_id),
    ]


# --- Landed-cost estimates and insights ------------------------------------


async def test_owner_reads_estimate_preserving_all_statuses_and_provenance(
    session_factory,
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)
    product_id = await _create_product(session_factory)
    listing = await _create_listing(session_factory, product_id)
    lines = [
        _line(
            "item_price",
            "known",
            amount={"amount": "500.00", "currency": "MAD"},
            provenance="listing snapshot",
        ),
        _line(
            "international_shipping",
            "estimated",
            amount={"amount": "20.00", "currency": "MAD"},
            provenance="carrier estimate",
        ),
        _line("insurance", "unknown", explanation="no insurance quote"),
        _line("domestic_delivery", "exempt", explanation="store pickup"),
        _line("customs_duty", "not_applicable", explanation="personal allowance"),
    ]
    missing = [
        {"component": "customs_duty", "reason": "no verified customs rule"},
        {
            "component": "international_shipping",
            "reason": "no shipping quote for this route",
        },
    ]
    fx_errors = [
        {
            "base": "EUR",
            "quote": "MAD",
            "reason": "no exchange rate available for EUR->MAD",
        }
    ]
    rule_references = [
        {
            "rule_id": "ma.import.vat",
            "version": "2026.1",
            "component": "import_vat",
            "source": "https://example.invalid/customs/ma",
        }
    ]
    estimate_id = await _persist_estimate(
        session_factory,
        owner_id,
        listing,
        status="partial",
        lines=lines,
        missing=missing,
        fx_errors=fx_errors,
        rule_references=rule_references,
        customs_status="unresolved",
        customs_reasons=("country of origin requires review",),
    )
    result = await build_owner_scoped_registry().execute(
        "get_landed_cost_estimate",
        {"estimate_id": str(estimate_id)},
        _context(session_factory, user_id=owner_id, session_id=session_id),
    )
    assert result.ok is True
    data = result.data
    assert data["id"] == str(estimate_id)
    assert data["listing_id"] == str(listing["id"])
    assert data["listing_title"] == listing["title"]
    assert data["product_id"] == str(product_id)
    assert data["status"] == "partial"
    assert data["display_currency"] == "MAD"
    assert data["as_of"] == "2026-01-01"
    assert data["item_price"] == {"amount": "500.00", "currency": "MAD"}
    assert data["exact_total"] == {
        "amount": "1234.567890123456789",
        "currency": "MAD",
    }
    assert data["total"] == {"amount": "1234.57", "currency": "MAD"}
    assert [line["status"] for line in data["lines"]] == [
        "known",
        "estimated",
        "unknown",
        "exempt",
        "not_applicable",
    ]
    assert data["lines"][3]["explanation"] == "store pickup"
    assert data["lines"][4]["explanation"] == "personal allowance"
    assert data["missing"] == missing
    assert data["fx_errors"] == fx_errors
    assert data["fx_snapshots"][0]["source"] == "test-fx"
    assert data["fx_snapshots"][0]["provider_id"] == "test-provider"
    assert data["fx_snapshots"][0]["metadata"] == {"pair": "EUR/MAD"}
    assert data["fx_snapshots"][0]["observed_at"] is not None
    assert data["fx_snapshots"][0]["captured_at"] is not None
    assert data["rule_references"] == [
        {
            "rule_id": "ma.import.vat",
            "version": "2026.1",
            "source": "https://example.invalid/customs/ma",
        }
    ]
    assert data["customs_resolution"] == {
        "status": "unresolved",
        "reasons": ["country of origin requires review"],
    }
    assert data["calculator_version"] == "1"
    assert data["created_at"] is not None


async def test_missing_fx_estimate_remains_unavailable_when_read_via_tool(
    session_factory,
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)
    product_id = await _create_product(session_factory)
    listing = await _create_listing(
        session_factory,
        product_id,
        price="100.00",
        currency="EUR",
    )
    estimate = await _create_estimate_with_service(
        session_factory,
        owner_id,
        listing["id"],
    )
    # Reading the stored estimate must not recalculate against changes.
    async with session_factory() as session:
        stored_listing = await session.get(ProductListing, listing["id"])
        stored_listing.price = Decimal("999.00")
        await session.commit()
    result = await build_owner_scoped_registry().execute(
        "get_landed_cost_estimate",
        {"estimate_id": str(estimate.id)},
        _context(session_factory, user_id=owner_id, session_id=session_id),
    )
    assert result.ok is True
    data = result.data
    assert data["status"] == "unavailable"
    assert data["total"] is None
    assert data["exact_total"] is None
    assert data["item_price"] == {"amount": "100.00", "currency": "EUR"}
    assert data["fx_errors"][0]["base"] == "EUR"
    assert data["fx_errors"][0]["quote"] == "MAD"
    assert "no exchange rate" in data["fx_errors"][0]["reason"]
    assert data["customs_resolution"]["status"] == "unsupported"
    missing_components = {item["component"] for item in data["missing"]}
    assert {"customs_duty", "import_vat"} <= missing_components
    assert any(line["status"] == "unknown" for line in data["lines"])
    assert any(
        line["status"] == "unknown" and line["amount"] is None
        for line in data["lines"]
    )


async def test_missing_shipping_and_customs_dependencies_are_explicit(
    session_factory,
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)
    product_id = await _create_product(session_factory)
    listing = await _create_listing(session_factory, product_id)
    estimate = await _create_estimate_with_service(
        session_factory,
        owner_id,
        listing["id"],
        shipping={
            "status": "estimated",
            "amount": "20.00",
            "currency": "MAD",
            "source": "carrier estimate",
        },
        insurance={
            "status": "unknown",
            "explanation": "no insurance quote",
        },
        domestic_delivery={
            "status": "exempt",
            "explanation": "store pickup",
        },
    )
    result = await build_owner_scoped_registry().execute(
        "get_landed_cost_estimate",
        {"estimate_id": str(estimate.id)},
        _context(session_factory, user_id=owner_id, session_id=session_id),
    )
    assert result.ok is True
    data = result.data
    assert data["status"] == "partial"
    statuses = {line["component"]: line["status"] for line in data["lines"]}
    assert statuses["international_shipping"] == "estimated"
    assert statuses["insurance"] == "unknown"
    assert statuses["domestic_delivery"] == "exempt"
    assert statuses["customs_duty"] == "unknown"
    assert statuses["import_vat"] == "unknown"
    insurance = next(
        line for line in data["lines"] if line["component"] == "insurance"
    )
    assert insurance["amount"] is None
    assert insurance["explanation"] == "no insurance quote"
    assert data["customs_resolution"]["status"] == "unsupported"
    missing_components = {item["component"] for item in data["missing"]}
    assert {"customs_duty", "import_vat"} <= missing_components
    # Estimated shipping and known item price remain distinct subtotals.
    assert data["estimated_subtotal"] == {
        "amount": "20.00",
        "currency": "MAD",
    }
    assert data["known_subtotal"] is not None


async def test_landed_cost_tools_delegate_to_existing_services(
    session_factory, monkeypatch
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)
    product_id = await _create_product(session_factory)
    listing = await _create_listing(session_factory, product_id)
    estimate_id = await _persist_estimate(
        session_factory, owner_id, listing, status="complete"
    )
    calls: list[tuple] = []
    original_get_estimate = LandedCostService.get_estimate
    original_get_insight = LandedCostInsightService.get_insight

    async def tracked_get_estimate(self, user_id, requested_estimate_id):
        calls.append(("estimate", user_id, requested_estimate_id))
        return await original_get_estimate(self, user_id, requested_estimate_id)

    async def tracked_get_insight(
        self, user_id, requested_estimate_id, target_listing_id
    ):
        calls.append(
            ("insight", user_id, requested_estimate_id, target_listing_id)
        )
        return await original_get_insight(
            self, user_id, requested_estimate_id, target_listing_id
        )

    monkeypatch.setattr(
        LandedCostService, "get_estimate", tracked_get_estimate
    )
    monkeypatch.setattr(
        LandedCostInsightService, "get_insight", tracked_get_insight
    )
    context = _context(
        session_factory, user_id=owner_id, session_id=session_id
    )
    registry = build_owner_scoped_registry()

    estimate_result = await registry.execute(
        "get_landed_cost_estimate",
        {"estimate_id": str(estimate_id)},
        context,
    )
    assert estimate_result.ok is True
    insight_result = await registry.execute(
        "get_landed_cost_insight",
        {
            "estimate_id": str(estimate_id),
            "target_listing_id": str(listing["id"]),
        },
        context,
    )
    assert insight_result.ok is True
    assert calls == [
        ("estimate", owner_id, estimate_id),
        ("insight", owner_id, estimate_id, listing["id"]),
    ]


async def test_foreign_user_and_admin_cannot_read_estimate_or_insight(
    session_factory,
):
    owner_id = await _create_user(session_factory)
    foreign_id = await _create_user(session_factory)
    admin_id = await _create_user(session_factory, role="admin")
    await _create_shopping_session(session_factory, owner_id)
    foreign_session_id = await _create_shopping_session(session_factory, foreign_id)
    admin_session_id = await _create_shopping_session(session_factory, admin_id)
    product_id = await _create_product(session_factory)
    listing = await _create_listing(session_factory, product_id)
    estimate_id = await _persist_estimate(
        session_factory, owner_id, listing, status="complete"
    )
    registry = build_owner_scoped_registry()
    for user_id, session_id in (
        (foreign_id, foreign_session_id),
        (admin_id, admin_session_id),
    ):
        context = _context(
            session_factory, user_id=user_id, session_id=session_id
        )
        estimate_result = await registry.execute(
            "get_landed_cost_estimate",
            {"estimate_id": str(estimate_id)},
            context,
        )
        insight_result = await registry.execute(
            "get_landed_cost_insight",
            {
                "estimate_id": str(estimate_id),
                "target_listing_id": str(listing["id"]),
            },
            context,
        )
        for result in (estimate_result, insight_result):
            assert result.ok is False
            assert result.error is not None
            assert result.error.code == ToolErrorCode.NOT_FOUND
            assert result.error.message == "Resource not found."
            assert result.data is None
            assert "Owner-scoped offer" not in result.model_dump_json()


async def test_missing_estimate_or_target_listing_returns_safe_not_found(
    session_factory,
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)
    product_id = await _create_product(session_factory)
    listing = await _create_listing(session_factory, product_id)
    estimate_id = await _persist_estimate(
        session_factory, owner_id, listing, status="complete"
    )
    registry = build_owner_scoped_registry()
    context = _context(
        session_factory, user_id=owner_id, session_id=session_id
    )

    missing_estimate = await registry.execute(
        "get_landed_cost_estimate",
        {"estimate_id": str(uuid4())},
        context,
    )
    missing_insight_estimate = await registry.execute(
        "get_landed_cost_insight",
        {
            "estimate_id": str(uuid4()),
            "target_listing_id": str(listing["id"]),
        },
        context,
    )
    missing_target = await registry.execute(
        "get_landed_cost_insight",
        {
            "estimate_id": str(estimate_id),
            "target_listing_id": str(uuid4()),
        },
        context,
    )
    for result in (
        missing_estimate,
        missing_insight_estimate,
        missing_target,
    ):
        assert result.ok is False
        assert result.error is not None
        assert result.error.code == ToolErrorCode.NOT_FOUND
        assert result.error.message == "Resource not found."


async def test_landed_cost_insight_preserves_estimate_and_limitations(
    session_factory,
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)
    product_id = await _create_product(session_factory)
    listing = await _create_listing(session_factory, product_id, price="500.00")
    estimate_id = await _persist_estimate(
        session_factory,
        owner_id,
        listing,
        status="partial",
        lines=[
            _line("item_price", "known", amount={"amount": "500.00", "currency": "MAD"}),
            _line("customs_duty", "unknown"),
        ],
    )
    result = await build_owner_scoped_registry().execute(
        "get_landed_cost_insight",
        {
            "estimate_id": str(estimate_id),
            "target_listing_id": str(listing["id"]),
        },
        _context(session_factory, user_id=owner_id, session_id=session_id),
    )
    assert result.ok is True
    data = result.data
    assert data["status"] == "unavailable"
    assert data["absence_reason"] == "comparability_rejected"
    assert data["exact_total"] is None
    assert data["display_total"] is None
    assert data["difference_from_listing_price"] is None
    assert data["estimate_id"] == str(estimate_id)
    assert data["listing_id"] == str(listing["id"])
    assert data["product_id"] == str(product_id)
    assert data["estimate_listing_id"] == str(listing["id"])
    assert data["estimate_product_id"] == str(product_id)
    reasons = set(data["comparability"]["reasons"])
    assert "estimate_not_complete" in reasons
    assert "unknown_line" in reasons
    warning_codes = {warning["code"] for warning in data["warnings"]}
    assert "estimate_is_not_final_cost" in warning_codes
    assert "comparability_rejected" in warning_codes
    assert data["fx_snapshots"][0]["source"] == "test-fx"
    assert data["rule_references"][0]["rule_id"] == "test.rule"
    assert data["estimate_created_at"] is not None
    assert data["estimate_as_of"] == "2026-01-01"


async def test_landed_cost_insight_available_preserves_non_final_warning(
    session_factory,
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)
    product_id = await _create_product(session_factory)
    listing = await _create_listing(session_factory, product_id, price="500.00")
    estimate_id = await _persist_estimate(
        session_factory,
        owner_id,
        listing,
        status="complete",
        customs_status="resolved",
        customs_reasons=(),
        lines=[
            _line(
                "item_price",
                "known",
                amount={"amount": "500.00", "currency": "MAD"},
            ),
            _line(
                "customs_duty",
                "known",
                amount={"amount": "734.567890123456789", "currency": "MAD"},
            ),
        ],
    )
    result = await build_owner_scoped_registry().execute(
        "get_landed_cost_insight",
        {
            "estimate_id": str(estimate_id),
            "target_listing_id": str(listing["id"]),
        },
        _context(session_factory, user_id=owner_id, session_id=session_id),
    )
    assert result.ok is True
    data = result.data
    assert data["status"] == "available"
    assert data["absence_reason"] is None
    assert data["exact_total"] == {
        "amount": "1234.567890123456789",
        "currency": "MAD",
    }
    assert data["display_total"] == {"amount": "1234.57", "currency": "MAD"}
    assert data["comparability"]["status"] == "comparable"
    assert any(
        warning["code"] == "estimate_is_not_final_cost"
        for warning in data["warnings"]
    )


# --- Failures, timeouts, budgets, graph, persistence -----------------------


async def test_owner_scoped_tools_do_not_write(session_factory):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)
    await _create_search_result(session_factory, session_id, rank=1)
    await _create_shipping_profile(session_factory, owner_id)
    product_id = await _create_product(session_factory)
    listing = await _create_listing(session_factory, product_id)
    estimate_id = await _persist_estimate(
        session_factory, owner_id, listing, status="complete"
    )
    context = _context(
        session_factory, user_id=owner_id, session_id=session_id
    )
    registry = build_owner_scoped_registry()
    calls = [
        ("get_shopping_session", {}),
        ("get_session_results", {}),
        (
            "get_landed_cost_estimate",
            {"estimate_id": str(estimate_id)},
        ),
        (
            "get_landed_cost_insight",
            {
                "estimate_id": str(estimate_id),
                "target_listing_id": str(listing["id"]),
            },
        ),
        ("get_shipping_profile", {}),
    ]
    for tool_name, arguments in calls:
        result = await registry.execute(tool_name, arguments, context)
        assert result.ok is True
    async with session_factory() as session:
        for model in (
            ShoppingSession,
            SearchResult,
            LandedCostEstimate,
            ShippingProfile,
        ):
            count = await session.scalar(select(func.count()).select_from(model))
            assert count == 1
        stored_estimate = await session.get(LandedCostEstimate, estimate_id)
        assert stored_estimate.status == "complete"
        assert stored_estimate.total_amount == Decimal("1234.57")


async def test_owner_scoped_safe_failure_does_not_leak_internal_exception(
    session_factory, monkeypatch
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)

    async def explode(self, user_id, estimate_id):
        raise RuntimeError("secret database detail")

    monkeypatch.setattr(LandedCostService, "get_estimate", explode)
    result = await build_owner_scoped_registry().execute(
        "get_landed_cost_estimate",
        {"estimate_id": str(uuid4())},
        _context(session_factory, user_id=owner_id, session_id=session_id),
    )
    assert result.ok is False
    assert result.error is not None
    assert result.error.code == ToolErrorCode.EXECUTION_FAILED
    assert result.error.message == "Tool execution failed (RuntimeError)."
    assert "secret" not in result.model_dump_json()
    assert "database" not in result.model_dump_json()


async def test_owner_scoped_not_found_message_does_not_leak_service_detail(
    session_factory, monkeypatch
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)

    async def foreign_detail(self, requested_id, user_id):
        raise NotFoundError("internal owner lookup detail")

    monkeypatch.setattr(
        ShoppingSessionService, "get_session", foreign_detail
    )
    result = await build_owner_scoped_registry().execute(
        "get_shopping_session",
        {"session_id": str(session_id)},
        _context(session_factory, user_id=owner_id, session_id=session_id),
    )
    assert result.ok is False
    assert result.error is not None
    assert result.error.code == ToolErrorCode.NOT_FOUND
    assert result.error.message == "Resource not found."
    assert "internal" not in result.model_dump_json()


async def test_owner_scoped_tool_timeout_is_enforced(
    session_factory, monkeypatch
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)

    async def slow(self, user_id, estimate_id):
        await asyncio.sleep(0.2)

    monkeypatch.setattr(LandedCostService, "get_estimate", slow)
    registry = build_owner_scoped_registry()
    spec = registry.get("get_landed_cost_estimate")
    spec.policy = ToolPolicy(
        owner_scoped=True,
        mutating=False,
        timeout_seconds=0.01,
        max_calls_per_run=3,
    )
    result = await registry.execute(
        "get_landed_cost_estimate",
        {"estimate_id": str(uuid4())},
        _context(
            session_factory, user_id=owner_id, session_id=session_id
        ),
    )
    assert result.ok is False
    assert result.error is not None
    assert result.error.code == ToolErrorCode.TIMEOUT
    assert result.error.message == "Tool execution timed out."


async def test_graph_dispatches_owner_scoped_tool_and_extracts_evidence(
    session_factory,
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)
    product_id = await _create_product(session_factory)
    listing = await _create_listing(session_factory, product_id)
    estimate_id = await _persist_estimate(
        session_factory, owner_id, listing, status="complete"
    )
    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(
                    _tool_call(
                        "get_landed_cost_estimate",
                        {"estimate_id": str(estimate_id)},
                        call_id="estimate-1",
                    ),
                ),
                input_tokens=10,
                output_tokens=4,
                model_name="fake-model",
            ),
            LlmResponse(
                content="The stored estimate is partial evidence.",
                input_tokens=12,
                output_tokens=6,
                model_name="fake-model",
            ),
        ]
    )
    steps: list[dict] = []

    async def record_step(**fields):
        steps.append(fields)

    run_graph = build_agent_graph(
        llm=llm,
        registry=build_agent_registry(),
        context=_context(
            session_factory, user_id=owner_id, session_id=session_id
        ),
        record_step=record_step,
        limits=GraphLimits(max_steps=6, total_timeout_seconds=5),
    )
    outcome = await run_graph("what did my estimate say?")
    assert outcome.answer == "The stored estimate is partial evidence."
    assert outcome.product_ids == [str(product_id)]
    assert outcome.evidence[0]["tool_name"] == "get_landed_cost_estimate"
    assert outcome.evidence[0]["ok"] is True
    assert outcome.evidence[0]["arguments"] == {
        "estimate_id": str(estimate_id)
    }
    assert outcome.evidence[0]["result"]["status"] == "complete"
    assert [step["kind"] for step in steps] == ["llm", "tool", "llm"]
    assert steps[1]["tool_name"] == "get_landed_cost_estimate"
    assert steps[1]["status"] == "completed"
    tool_message = json.loads(llm.calls[1]["messages"][-1]["content"])
    assert tool_message["ok"] is True
    assert tool_message["data"]["id"] == str(estimate_id)


async def test_graph_enforces_per_run_call_budget_for_owner_scoped_tool(
    session_factory,
):
    owner_id = await _create_user(session_factory)
    session_id = await _create_shopping_session(session_factory, owner_id)
    responses = [
        LlmResponse(
            content=None,
            tool_calls=(
                _tool_call(
                    "get_shopping_session",
                    {},
                    call_id=f"call-{index}",
                ),
            ),
        )
        for index in range(4)
    ] + [LlmResponse(content="Finished after budget.")]
    llm = ScriptedLlm(responses)
    steps: list[dict] = []

    async def record_step(**fields):
        steps.append(fields)

    run_graph = build_agent_graph(
        llm=llm,
        registry=build_agent_registry(),
        context=_context(
            session_factory, user_id=owner_id, session_id=session_id
        ),
        record_step=record_step,
        limits=GraphLimits(max_steps=8, total_timeout_seconds=5),
    )
    outcome = await run_graph("read my session repeatedly")
    assert outcome.answer == "Finished after budget."
    assert [item["ok"] for item in outcome.evidence] == [
        True,
        True,
        True,
        False,
    ]
    assert outcome.evidence[-1]["error_code"] == "call_budget_exceeded"
    assert sum(1 for step in steps if step["kind"] == "tool") == 4
    assert sum(1 for step in steps if step["kind"] == "llm") == 5


async def test_execution_persists_owner_scoped_steps_and_evidence(
    session_factory,
):
    user, shopping_session, run = await _create_run(session_factory)
    await _create_search_result(
        session_factory, shopping_session.id, rank=1, notes="saved result"
    )
    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(
                    _tool_call(
                        "get_shopping_session",
                        {},
                        call_id="session-1",
                    ),
                    _tool_call(
                        "get_session_results",
                        {},
                        call_id="results-1",
                    ),
                ),
                input_tokens=8,
                output_tokens=3,
                model_name="fake-model",
            ),
            LlmResponse(
                content="Your session has one stored result.",
                input_tokens=9,
                output_tokens=5,
                model_name="fake-model",
            ),
        ]
    )
    service = AgentExecutionService(
        session_factory=session_factory,
        llm=llm,
        registry=build_agent_registry(),
        clock=lambda: NOW,
    )
    result = await service.execute(
        run.id, user.id, UserRole.USER, "req-owner-scoped"
    )
    assert result.status == "completed"
    assert result.answer == "Your session has one stored result."
    assert [item.tool_name for item in result.evidence] == [
        "get_shopping_session",
        "get_session_results",
    ]
    assert all(item.ok for item in result.evidence)
    assert result.evidence[1].result["count"] == 1
    assert result.evidence[1].result["items"][0]["notes"] == "saved result"
    async with session_factory() as session:
        stored = await session.get(AgentRun, run.id)
        assert stored.status == "completed"
        assert stored.model_name == "fake-model"
        assert stored.prompt_tokens == 17
        assert stored.completion_tokens == 8
        assert stored.output_data["evidence"][0]["tool_name"] == (
            "get_shopping_session"
        )
        steps = await AgentRunStepRepository(session).get_by_run(run.id)
    assert [step.kind for step in steps] == [
        "llm",
        "tool",
        "tool",
        "llm",
    ]
    assert [step.tool_name for step in steps if step.kind == "tool"] == [
        "get_shopping_session",
        "get_session_results",
    ]
    assert steps[1].arguments == {}
    assert steps[1].result_summary["ok"] is True
    assert steps[2].result_summary["data"]["count"] == 1
    assert steps[2].status == "completed"
