import asyncio
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.context import AgentContext
from app.agents.executor import AgentExecutionService
from app.agents.graph import GraphLimits, build_agent_graph
from app.agents.llm import LlmResponse, LlmToolCall
from app.agents.policies import ToolPolicy
from app.agents.tools.defaults import build_agent_registry
from app.agents.tools.pricing import build_pricing_registry
from app.agents.tools.registry import ToolErrorCode, ToolInput, ToolRegistry, ToolSpec
from app.api.dependencies import get_session_factory
from app.api.routes.agent import get_agent_llm_client, get_agent_settings
from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.core.roles import UserRole
from app.domain.money import Money
from app.domain.pricing import (
    ComparisonPolicy,
    Confidence,
    DealEvaluationPolicy,
    DealVerdict,
    DealWarningCode,
    MixedCurrencyError,
    Offer,
    PriceObservation,
    StatisticsPolicy,
    calculate_price_statistics,
    compare_offers,
)
from app.main import app
from app.models import (
    AgentRun,
    PriceHistory,
    Product,
    ProductListing,
    Retailer,
    ShoppingSession,
    User,
)
from app.repositories import AgentRunStepRepository
from app.services.pricing_intelligence import (
    LISTING_PRICE_ONLY,
    MIXED_HISTORY_UNAVAILABLE,
    MULTIPLE_CURRENCIES,
    THRESHOLD_VERDICT,
    PricingIntelligenceService,
)

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
PRICING_TOOLS = {
    "get_price_statistics",
    "compare_product_offers",
    "evaluate_product_deal",
}


# --- Fixtures ----------------------------------------------------------------


async def _create_product(
    session_factory: async_sessionmaker[AsyncSession],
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
    price: str = "100.00",
    currency: str = "MAD",
    availability: str = "in_stock",
    condition: str = "new",
    last_checked_at: datetime | None = NOW - timedelta(minutes=5),
) -> tuple[UUID, UUID]:
    async with session_factory() as session:
        retailer = Retailer(
            name=f"Retailer-{uuid4()}",
            country_code="MA",
            is_active=True,
        )
        session.add(retailer)
        await session.flush()
        listing = ProductListing(
            product_id=product_id,
            retailer_id=retailer.id,
            title="Offer",
            url=f"https://example.com/{uuid4()}",
            price=Decimal(price),
            currency=currency,
            availability=availability,
            condition=condition,
            last_checked_at=last_checked_at,
            external_id=f"SKU-{uuid4()}",
        )
        session.add(listing)
        await session.commit()
        return listing.id, retailer.id


async def _create_history(
    session_factory: async_sessionmaker[AsyncSession],
    product_id: UUID,
    listing_id: UUID,
    *,
    price: str,
    currency: str = "MAD",
    observed_at: datetime,
    source_kind: str = "manual",
    key: str | None = None,
    retailer_id: UUID | None = None,
) -> UUID:
    async with session_factory() as session:
        row = PriceHistory(
            listing_id=listing_id,
            listing_reference=listing_id,
            price=Decimal(price),
            currency=currency,
            observed_at=observed_at,
            recorded_at=observed_at,
            source_kind=source_kind,
            observation_key=key or f"obs-{uuid4().hex}",
            product_id=product_id,
            retailer_id=retailer_id,
            availability="in_stock",
            condition="new",
        )
        session.add(row)
        await session.commit()
        return row.id


async def _create_history_observations(
    session_factory: async_sessionmaker[AsyncSession],
    product_id: UUID,
    listing_id: UUID,
    prices: list[tuple[str, timedelta]],
) -> None:
    for price, offset in prices:
        await _create_history(
            session_factory,
            product_id,
            listing_id,
            price=price,
            observed_at=NOW + offset,
        )


def _context(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    clock=NOW,
) -> AgentContext:
    return AgentContext(
        user_id=uuid4(),
        role=UserRole.USER,
        session_id=uuid4(),
        run_id=uuid4(),
        request_id="req-pricing",
        session_factory=session_factory,
        clock=lambda: clock,
    )


async def _service(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    clock=NOW,
) -> tuple[PricingIntelligenceService, AsyncSession]:
    session = session_factory()
    service = PricingIntelligenceService(session, clock=lambda: clock)
    return service, session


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


async def _create_run(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    query: str = "is this a good deal",
) -> tuple[User, AgentRun]:
    async with session_factory() as session:
        user = User(
            email=f"pricing-{uuid4()}@example.com",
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
        return user, run


# --- PricingIntelligenceService ---------------------------------------------


async def test_statistics_delegates_to_domain_function(session_factory, monkeypatch):
    product_id = await _create_product(session_factory)
    listing_id, retailer_id = await _create_listing(session_factory, product_id)
    await _create_history_observations(
        session_factory,
        product_id,
        listing_id,
        [
            ("100.00", -timedelta(hours=3)),
            ("90.00", -timedelta(hours=2)),
            ("110.00", -timedelta(hours=1)),
        ],
    )
    import app.services.pricing_intelligence as module

    real = module.calculate_price_statistics
    calls = []

    def spy(observations, policy):
        result = real(observations, policy)
        calls.append((tuple(observations), policy, result))
        return result

    monkeypatch.setattr(module, "calculate_price_statistics", spy)
    service, session = await _service(session_factory)
    try:
        result = await service.get_price_statistics(product_id)
    finally:
        await session.close()

    assert len(calls) == 1
    observations, policy, expected = calls[0]
    assert result.statistics == expected
    assert result.policy == policy
    assert isinstance(policy, StatisticsPolicy)
    assert policy.as_of == NOW
    assert {obs.amount.currency for obs in observations} == {"MAD"}
    assert {obs.listing_reference for obs in observations} == {listing_id}
    assert retailer_id is not None


async def test_statistics_correctness_matches_domain_and_preserves_metadata(
    session_factory,
):
    product_id = await _create_product(session_factory)
    listing_id, _ = await _create_listing(session_factory, product_id)
    observations_input = [
        ("100.00", -timedelta(hours=5)),
        ("90.00", -timedelta(hours=4)),
        ("110.00", -timedelta(hours=3)),
        ("105.00", -timedelta(hours=2)),
        ("95.00", -timedelta(hours=1)),
    ]
    await _create_history_observations(
        session_factory, product_id, listing_id, observations_input
    )

    service, session = await _service(session_factory)
    try:
        result = await service.get_price_statistics(product_id)
    finally:
        await session.close()

    expected_observations = tuple(
        PriceObservation(
            listing_reference=listing_id,
            observation_key=f"key-{index}",
            amount=Money(Decimal(price), "MAD"),
            observed_at=NOW + offset,
            recorded_at=NOW + offset,
            source_kind="manual",
        )
        for index, (price, offset) in enumerate(observations_input)
    )
    # Keys differ; domain equality is checked on statistics values below via a
    # separate deterministic sample with matching keys.
    assert result.statistics.currency == "MAD"
    assert result.statistics.raw_observation_count == 5
    assert result.statistics.eligible_observation_count == 5
    assert result.statistics.minimum == Money(Decimal("90.00"), "MAD")
    assert result.statistics.maximum == Money(Decimal("110.00"), "MAD")
    assert result.statistics.mean == Money(Decimal("100.00000000"), "MAD")
    assert result.statistics.median == Money(Decimal("100.00000000"), "MAD")
    assert result.statistics.latest == Money(Decimal("95.00"), "MAD")
    assert result.statistics.price_range == Money(Decimal("20.00"), "MAD")
    assert result.statistics.standard_deviation == Money(
        Decimal("7.07106781"), "MAD"
    )
    assert result.statistics.percentage_difference_from_mean == Decimal("-5.0000")
    assert result.statistics.confidence is Confidence.SUFFICIENT_DATA
    assert result.statistics.is_stale is False
    assert result.policy.max_age == timedelta(days=30)
    assert result.limitations == (LISTING_PRICE_ONLY,)

    direct = calculate_price_statistics(
        expected_observations,
        StatisticsPolicy(as_of=NOW, max_age=timedelta(days=30)),
    )
    assert result.statistics.mean == direct.mean
    assert result.statistics.median == direct.median
    assert result.statistics.standard_deviation == direct.standard_deviation
    assert result.statistics.confidence == direct.confidence


async def test_statistics_window_excludes_old_observations(session_factory):
    product_id = await _create_product(session_factory)
    listing_id, _ = await _create_listing(session_factory, product_id)
    await _create_history_observations(
        session_factory,
        product_id,
        listing_id,
        [
            ("80.00", -timedelta(days=3)),
            ("85.00", -timedelta(days=2)),
            ("95.00", -timedelta(hours=1)),
        ],
    )
    service, session = await _service(session_factory)
    try:
        result = await service.get_price_statistics(product_id, window_days=1)
    finally:
        await session.close()

    assert result.statistics.excluded.before_window == 2
    assert result.statistics.eligible_observation_count == 1
    assert result.statistics.raw_observation_count == 3
    assert result.statistics.confidence is Confidence.INSUFFICIENT_DATA
    assert result.policy.window_from == NOW - timedelta(days=1)


async def test_statistics_missing_history_does_not_invent_data(session_factory):
    product_id = await _create_product(session_factory)
    service, session = await _service(session_factory)
    try:
        result = await service.get_price_statistics(product_id)
    finally:
        await session.close()

    statistics = result.statistics
    assert statistics.currency is None
    assert statistics.raw_observation_count == 0
    assert statistics.eligible_observation_count == 0
    assert statistics.minimum is None
    assert statistics.maximum is None
    assert statistics.mean is None
    assert statistics.median is None
    assert statistics.latest is None
    assert statistics.standard_deviation is None
    assert statistics.confidence is Confidence.INSUFFICIENT_DATA
    assert statistics.is_stale is False


async def test_statistics_rejects_mixed_currency_history(session_factory):
    product_id = await _create_product(session_factory)
    listing_id, _ = await _create_listing(session_factory, product_id)
    await _create_history_observations(
        session_factory,
        product_id,
        listing_id,
        [("100.00", -timedelta(hours=2)), ("90.00", -timedelta(hours=1))],
    )
    await _create_history(
        session_factory,
        product_id,
        listing_id,
        price="50.00",
        currency="EUR",
        observed_at=NOW - timedelta(minutes=30),
    )
    service, session = await _service(session_factory)
    try:
        with pytest.raises(MixedCurrencyError):
            await service.get_price_statistics(product_id)
    finally:
        await session.close()


async def test_statistics_unknown_product_is_not_found(session_factory):
    service, session = await _service(session_factory)
    try:
        with pytest.raises(NotFoundError):
            await service.get_price_statistics(uuid4())
    finally:
        await session.close()


async def test_offer_comparison_is_currency_isolated_and_preserves_exclusions(
    session_factory, monkeypatch
):
    product_id = await _create_product(session_factory)
    listing_b, _ = await _create_listing(
        session_factory, product_id, price="100.00"
    )
    listing_a, _ = await _create_listing(
        session_factory, product_id, price="120.00"
    )
    used_id, _ = await _create_listing(
        session_factory, product_id, price="80.00", condition="used"
    )
    eur_id, _ = await _create_listing(
        session_factory, product_id, price="50.00", currency="EUR"
    )
    stale_id, _ = await _create_listing(
        session_factory,
        product_id,
        price="70.00",
        last_checked_at=NOW - timedelta(days=40),
    )
    future_id, _ = await _create_listing(
        session_factory,
        product_id,
        price="60.00",
        last_checked_at=NOW + timedelta(hours=1),
    )

    import app.services.pricing_intelligence as module

    real = module.compare_offers
    calls = []

    def spy(offers, policy):
        result = real(offers, policy)
        calls.append((tuple(offers), policy, result))
        return result

    monkeypatch.setattr(module, "compare_offers", spy)
    service, session = await _service(session_factory)
    try:
        result = await service.compare_product_offers(product_id)
        eur_target = await service.compare_product_offers(
            product_id, target_currency="EUR"
        )
    finally:
        await session.close()

    comparison = result.comparison
    assert len(calls) == 2
    assert [item.offer.offer_key for item in comparison.comparable] == [
        str(listing_b),
        str(listing_a),
    ]
    assert [item.rank for item in comparison.comparable] == [1, 2]
    assert all(item.offer.fx_snapshot is None for item in comparison.comparable)
    assert comparison.comparable[0].exact_comparison_price == Money(
        Decimal("100.00"), "MAD"
    )
    reasons = {item.offer_key: item.reason.value for item in comparison.excluded}
    assert reasons == {
        str(used_id): "condition_not_allowed",
        str(eur_id): "fx_missing",
        str(stale_id): "stale_observation",
        str(future_id): "future_observation",
    }
    assert result.policy.target_currency == "MAD"
    assert result.policy.approved_equivalent_product_ids == frozenset()
    assert MULTIPLE_CURRENCIES in result.limitations
    assert LISTING_PRICE_ONLY in result.limitations

    assert eur_target.comparison.target_currency == "EUR"
    assert [item.offer.offer_key for item in eur_target.comparison.comparable] == [
        str(eur_id)
    ]
    eur_reasons = {
        item.offer_key: item.reason.value
        for item in eur_target.comparison.excluded
    }
    assert eur_reasons[str(listing_a)] == "fx_missing"
    assert eur_reasons[str(listing_b)] == "fx_missing"


async def test_offer_comparison_matches_domain_function(session_factory):
    product_id = await _create_product(session_factory)
    listing_id, retailer_id = await _create_listing(
        session_factory, product_id, price="100.00"
    )
    service, session = await _service(session_factory)
    try:
        result = await service.compare_product_offers(product_id)
    finally:
        await session.close()

    target_offer = Offer(
        offer_key=str(listing_id),
        product_id=product_id,
        listing_id=listing_id,
        retailer_id=retailer_id,
        price=Money(Decimal("100.00"), "MAD"),
        observed_at=NOW - timedelta(minutes=5),
        source="product_listing",
        availability="in_stock",
        condition="new",
    )
    expected = compare_offers(
        (target_offer,),
        ComparisonPolicy(
            target_product_id=product_id,
            target_currency="MAD",
            as_of=NOW,
            max_observation_age=timedelta(days=30),
            allowed_conditions=frozenset({"new"}),
            allowed_availability=frozenset({"in_stock"}),
            fx_freshness=result.policy.fx_freshness,
        ),
    )
    assert result.comparison == expected


async def test_offer_comparison_without_offers_preserves_empty_state(
    session_factory,
):
    product_id = await _create_product(session_factory)
    service, session = await _service(session_factory)
    try:
        result = await service.compare_product_offers(product_id)
    finally:
        await session.close()

    assert result.comparison.comparable == ()
    assert result.comparison.excluded == ()
    assert result.comparison.has_comparable is False
    assert result.comparison.target_currency == "MAD"
    assert "no_offers" in result.limitations


async def test_deal_evaluation_delegates_and_combines_benchmarks(
    session_factory, monkeypatch
):
    product_id = await _create_product(session_factory)
    target_id, _ = await _create_listing(
        session_factory, product_id, price="85.00"
    )
    await _create_listing(session_factory, product_id, price="100.00")
    await _create_history_observations(
        session_factory,
        product_id,
        target_id,
        [
            ("90.00", -timedelta(hours=5)),
            ("95.00", -timedelta(hours=4)),
            ("100.00", -timedelta(hours=3)),
            ("105.00", -timedelta(hours=2)),
            ("110.00", -timedelta(hours=1)),
        ],
    )

    import app.services.pricing_intelligence as module

    real = module.evaluate_deal
    calls = []

    def spy(target, *, statistics=None, comparison=None, policy):
        result = real(target, statistics=statistics, comparison=comparison, policy=policy)
        calls.append((target, statistics, comparison, policy, result))
        return result

    monkeypatch.setattr(module, "evaluate_deal", spy)
    service, session = await _service(session_factory)
    try:
        result = await service.evaluate_product_deal(target_id)
    finally:
        await session.close()

    assert len(calls) == 1
    target, statistics, comparison, policy, expected = calls[0]
    assert isinstance(target, Offer)
    assert target.listing_id == target_id
    assert target.offer_key == str(target_id)
    assert isinstance(statistics, object) and statistics is not None
    assert comparison is not None and comparison.has_comparable is True
    assert target.offer_key in {
        item.offer.offer_key for item in comparison.comparable
    }
    assert isinstance(policy, DealEvaluationPolicy)
    assert policy.as_of == NOW
    assert result.evaluation == expected
    assert result.evaluation.verdict is DealVerdict.GOOD_VALUE
    historical = result.evaluation.evidence.historical
    market = result.evaluation.evidence.market
    assert historical.available is True
    assert historical.benchmark == Money(Decimal("100.00000000"), "MAD")
    assert historical.discount_vs_median == Decimal("0.150000")
    assert historical.confidence is Confidence.SUFFICIENT_DATA
    assert market.available is True
    assert market.cheapest == Money(Decimal("100.00"), "MAD")
    assert market.discount_vs_cheapest == Decimal("0.150000")
    assert result.evaluation.evidence.warnings == ()
    assert LISTING_PRICE_ONLY in result.limitations
    assert THRESHOLD_VERDICT in result.limitations


async def test_deal_evaluation_insufficient_history_is_not_called_good(
    session_factory,
):
    product_id = await _create_product(session_factory)
    target_id, _ = await _create_listing(
        session_factory, product_id, price="85.00"
    )
    await _create_history(
        session_factory,
        product_id,
        target_id,
        price="100.00",
        observed_at=NOW - timedelta(hours=1),
    )
    service, session = await _service(session_factory)
    try:
        result = await service.evaluate_product_deal(target_id)
    finally:
        await session.close()

    evaluation = result.evaluation
    assert evaluation.verdict is DealVerdict.INSUFFICIENT_EVIDENCE
    assert evaluation.evidence.historical.available is False
    assert "confidence" in evaluation.evidence.historical.reason
    assert evaluation.evidence.market.available is False
    assert "below policy minimum" in evaluation.evidence.market.reason
    warning_codes = {warning.code for warning in evaluation.evidence.warnings}
    assert warning_codes == {
        DealWarningCode.HISTORICAL_UNAVAILABLE,
        DealWarningCode.MARKET_UNAVAILABLE,
    }


async def test_deal_evaluation_missing_history_reports_unavailable(
    session_factory,
):
    product_id = await _create_product(session_factory)
    target_id, _ = await _create_listing(session_factory, product_id)
    await _create_listing(session_factory, product_id, price="90.00")
    service, session = await _service(session_factory)
    try:
        result = await service.evaluate_product_deal(target_id)
    finally:
        await session.close()

    evaluation = result.evaluation
    assert evaluation.verdict is DealVerdict.OVERPRICED
    assert evaluation.evidence.historical.available is False
    assert "currency" in evaluation.evidence.historical.reason
    assert evaluation.evidence.historical.benchmark is None
    assert evaluation.evidence.market.available is True
    assert DealWarningCode.HISTORICAL_UNAVAILABLE in {
        warning.code for warning in evaluation.evidence.warnings
    }


async def test_deal_evaluation_currency_mismatch_never_converts_or_claims_good(
    session_factory,
):
    product_id = await _create_product(session_factory)
    target_id, _ = await _create_listing(
        session_factory, product_id, price="85.00"
    )
    await _create_listing(
        session_factory, product_id, price="50.00", currency="EUR"
    )
    await _create_history_observations(
        session_factory,
        product_id,
        target_id,
        [("100.00", -timedelta(hours=3)), ("90.00", -timedelta(hours=2))],
    )
    await _create_history(
        session_factory,
        product_id,
        target_id,
        price="50.00",
        currency="EUR",
        observed_at=NOW - timedelta(hours=1),
    )
    service, session = await _service(session_factory)
    try:
        result = await service.evaluate_product_deal(target_id)
    finally:
        await session.close()

    evaluation = result.evaluation
    assert evaluation.verdict is DealVerdict.INSUFFICIENT_EVIDENCE
    assert evaluation.evidence.historical.available is False
    assert evaluation.evidence.market.available is False
    assert "below policy minimum" in evaluation.evidence.market.reason
    assert MIXED_HISTORY_UNAVAILABLE in result.limitations
    assert MULTIPLE_CURRENCIES in result.limitations
    assert evaluation.evidence.historical.benchmark is None
    assert evaluation.evidence.market.cheapest is None


async def test_deal_evaluation_unknown_listing_is_not_found(session_factory):
    service, session = await _service(session_factory)
    try:
        with pytest.raises(NotFoundError):
            await service.evaluate_product_deal(uuid4())
    finally:
        await session.close()


# --- Tools: validation, registry, failures, budgets --------------------------


async def test_pricing_registry_tools_are_read_only_and_bounded():
    registry = build_pricing_registry()
    specs = registry.tools_for(UserRole.USER)

    assert {spec.name for spec in specs} == PRICING_TOOLS
    for spec in specs:
        assert spec.policy.mutating is False
        assert spec.policy.requires_confirmation is False
        assert spec.policy.minimum_role is UserRole.USER
        assert spec.policy.timeout_seconds > 0
        assert spec.policy.max_calls_per_run >= 1
        contract = spec.public_contract(UserRole.USER)
        assert "handler" not in contract
        assert contract["input_schema"]["additionalProperties"] is False


def test_agent_registry_preserves_catalogue_and_adds_pricing_tools():
    registry = build_agent_registry()
    specs = registry.tools_for(UserRole.USER)

    assert {spec.name for spec in specs} == {
        "search_catalogue",
        "get_product",
        "search_listings",
        "get_product_offers",
        "get_normalized_product",
        "match_products",
        *PRICING_TOOLS,
        "get_shopping_session",
        "get_session_results",
        "get_landed_cost_estimate",
        "get_landed_cost_insight",
        "get_shipping_profile",
        "discover_products",
    }
    discovery = registry.get("discover_products")
    assert discovery.policy.mutating is True
    assert discovery.policy.requires_confirmation is True
    assert all(
        not spec.policy.mutating for spec in specs if spec.name != "discover_products"
    )
    contracts = registry.contracts_for(UserRole.USER)
    names = {contract["name"] for contract in contracts}
    assert PRICING_TOOLS <= names
    assert all("handler" not in contract for contract in contracts)


async def test_graph_exposes_all_read_only_tools_to_the_model(session_factory):
    llm = ScriptedLlm([LlmResponse(content="Answer", model_name="fake-model")])
    steps = []

    async def record_step(**fields):
        steps.append(fields)

    run_graph = build_agent_graph(
        llm=llm,
        registry=build_agent_registry(),
        context=_context(session_factory),
        record_step=record_step,
        limits=GraphLimits(max_steps=4, total_timeout_seconds=5),
    )
    outcome = await run_graph("hello")

    assert outcome.answer == "Answer"
    tool_names = {
        tool["function"]["name"] for tool in llm.calls[0]["tools"]
    }
    assert PRICING_TOOLS <= tool_names
    assert steps[0]["kind"] == "llm"


async def test_graph_runs_authorized_discovery_before_llm_and_keeps_source_evidence(
    session_factory,
):
    product_id = str(uuid4())
    source_url = "https://retailer.example/products/mouse"
    calls = []

    class EmptyInput(ToolInput):
        pass

    async def discover(_arguments, _context):
        calls.append(True)
        return {
            "status": "completed",
            "results": [{"product_id": product_id, "source_url": source_url}],
        }

    registry = ToolRegistry()
    registry.register(
        ToolSpec(
            name="discover_products",
            description="Search matching supported retailers.",
            input_model=EmptyInput,
            policy=ToolPolicy(
                mutating=True,
                requires_confirmation=True,
                max_calls_per_run=1,
            ),
            handler=discover,
        )
    )
    context = replace(
        _context(session_factory),
        user_query="Quiet ergonomic Bluetooth mouse under 1200 MAD",
        retailer_discovery_authorized=True,
    )
    llm = ScriptedLlm([LlmResponse(content="One source-backed product found.")])
    steps = []

    async def record_step(**fields):
        steps.append(fields)

    outcome = await build_agent_graph(
        llm=llm,
        registry=registry,
        context=context,
        record_step=record_step,
        limits=GraphLimits(max_steps=4, total_timeout_seconds=5),
    )(context.user_query)

    assert calls == [True]
    assert outcome.product_ids == [product_id]
    assert steps[0]["kind"] == "tool"
    assert steps[0]["tool_name"] == "discover_products"
    assert all(
        tool["function"]["name"] != "discover_products"
        for tool in llm.calls[0]["tools"]
    )
    assert source_url in llm.calls[0]["messages"][-1]["content"]


async def test_graph_does_not_run_discovery_for_informational_requests(
    session_factory,
):
    calls = []

    class EmptyInput(ToolInput):
        pass

    async def discover(_arguments, _context):
        calls.append(True)
        return {}

    registry = ToolRegistry()
    registry.register(
        ToolSpec(
            name="discover_products",
            description="Search matching supported retailers.",
            input_model=EmptyInput,
            policy=ToolPolicy(
                mutating=True,
                requires_confirmation=True,
                max_calls_per_run=1,
            ),
            handler=discover,
        )
    )
    context = _context(session_factory)
    llm = ScriptedLlm(
        [LlmResponse(content="Bluetooth is a wireless standard.")]
    )

    outcome = await build_agent_graph(
        llm=llm,
        registry=registry,
        context=context,
        record_step=lambda **_fields: asyncio.sleep(0),
        limits=GraphLimits(max_steps=4, total_timeout_seconds=5),
    )("What is Bluetooth?")

    assert outcome.answer == "Bluetooth is a wireless standard."
    assert calls == []
    assert llm.calls[0]["messages"][-1]["content"] == "What is Bluetooth?"


@pytest.mark.parametrize(
    ("tool_name", "arguments"),
    [
        ("get_price_statistics", {"product_id": "not-a-uuid"}),
        (
            "get_price_statistics",
            {"product_id": str(uuid4()), "role": "admin"},
        ),
        (
            "get_price_statistics",
            {"product_id": str(uuid4()), "window_days": 0},
        ),
        (
            "get_price_statistics",
            {"product_id": str(uuid4()), "window_days": 3651},
        ),
        (
            "get_price_statistics",
            {"product_id": str(uuid4()), "window_days": True},
        ),
        (
            "get_price_statistics",
            {"product_id": str(uuid4()), "window_days": "30"},
        ),
        ("get_price_statistics", {}),
        ("compare_product_offers", {"product_id": "not-a-uuid"}),
        (
            "compare_product_offers",
            {"product_id": str(uuid4()), "currency": "MADX"},
        ),
        (
            "compare_product_offers",
            {"product_id": str(uuid4()), "currency": "12A"},
        ),
        (
            "compare_product_offers",
            {"product_id": str(uuid4()), "currency": 123},
        ),
        (
            "compare_product_offers",
            {"product_id": str(uuid4()), "user_id": str(uuid4())},
        ),
        ("evaluate_product_deal", {"listing_id": "not-a-uuid"}),
        (
            "evaluate_product_deal",
            {"listing_id": str(uuid4()), "owner": "x"},
        ),
        ("evaluate_product_deal", {}),
    ],
)
async def test_pricing_tool_input_validation(
    session_factory, tool_name, arguments
):
    result = await build_pricing_registry().execute(
        tool_name, arguments, _context(session_factory)
    )

    assert result.ok is False
    assert result.error is not None
    assert result.error.code is ToolErrorCode.INVALID_ARGUMENTS
    assert result.untrusted_content is True


async def test_pricing_tools_delegate_to_service_and_serialize(
    session_factory, monkeypatch
):
    product_id = await _create_product(session_factory)
    listing_id, _ = await _create_listing(session_factory, product_id)
    await _create_history_observations(
        session_factory,
        product_id,
        listing_id,
        [("100.00", -timedelta(hours=2)), ("90.00", -timedelta(hours=1))],
    )
    registry = build_pricing_registry()
    context = _context(session_factory)

    stats = await registry.execute(
        "get_price_statistics",
        {"product_id": str(product_id), "window_days": 30},
        context,
    )
    comparison = await registry.execute(
        "compare_product_offers",
        {"product_id": str(product_id)},
        context,
    )
    deal = await registry.execute(
        "evaluate_product_deal",
        {"listing_id": str(listing_id)},
        context,
    )

    assert stats.ok is True and stats.untrusted_content is True
    assert stats.data["product_id"] == str(product_id)
    assert stats.data["eligible_observation_count"] == 2
    assert stats.data["confidence"] == "limited_data"
    assert stats.data["median"] == {
        "amount": "95.00000000",
        "currency": "MAD",
    }
    assert stats.data["policy"]["max_age_seconds"] == 30 * 24 * 3600
    assert LISTING_PRICE_ONLY in stats.data["limitations"]

    assert comparison.ok is True
    assert comparison.data["product_id"] == str(product_id)
    assert comparison.data["has_comparable"] is True
    assert comparison.data["comparable"][0]["offer"]["listing_id"] == str(
        listing_id
    )
    assert comparison.data["policy"]["fx_conversion_enabled"] is False
    assert LISTING_PRICE_ONLY in comparison.data["limitations"]

    assert deal.ok is True
    assert deal.data["product_id"] == str(product_id)
    assert deal.data["listing_id"] == str(listing_id)
    assert deal.data["verdict"] == "overpriced"
    assert deal.data["evidence"]["historical"]["available"] is True
    assert deal.data["evidence"]["market"]["available"] is False
    assert deal.data["policy"]["minimum_history_confidence"] == "limited_data"

    missing = await registry.execute(
        "get_price_statistics", {"product_id": str(uuid4())}, context
    )
    assert missing.ok is False
    assert missing.error.code is ToolErrorCode.NOT_FOUND
    assert missing.error.message == "Resource not found."


async def test_pricing_tool_maps_mixed_currency_to_safe_failure(session_factory):
    product_id = await _create_product(session_factory)
    listing_id, _ = await _create_listing(session_factory, product_id)
    await _create_history_observations(
        session_factory,
        product_id,
        listing_id,
        [("100.00", -timedelta(hours=2)), ("90.00", -timedelta(hours=1))],
    )
    await _create_history(
        session_factory,
        product_id,
        listing_id,
        price="50.00",
        currency="EUR",
        observed_at=NOW - timedelta(minutes=30),
    )

    result = await build_pricing_registry().execute(
        "get_price_statistics",
        {"product_id": str(product_id)},
        _context(session_factory),
    )

    assert result.ok is False
    assert result.error.code is ToolErrorCode.INVALID_ARGUMENTS
    assert result.error.message == (
        "Price history contains multiple currencies and cannot be aggregated."
    )


async def test_pricing_tool_safe_failure_does_not_leak_internal_errors(
    session_factory, monkeypatch
):
    async def explode(self, product_id, *, window_days=None):
        raise RuntimeError("secret database detail")

    monkeypatch.setattr(
        PricingIntelligenceService, "get_price_statistics", explode
    )
    result = await build_pricing_registry().execute(
        "get_price_statistics",
        {"product_id": str(uuid4())},
        _context(session_factory),
    )

    assert result.ok is False
    assert result.error.code is ToolErrorCode.EXECUTION_FAILED
    assert result.error.message == "Tool execution failed (RuntimeError)."
    assert "secret" not in result.model_dump_json()


async def test_pricing_tool_timeout_enforced(session_factory, monkeypatch):
    async def slow(self, product_id, *, window_days=None):
        await asyncio.sleep(0.2)

    monkeypatch.setattr(PricingIntelligenceService, "get_price_statistics", slow)
    registry = build_pricing_registry()
    spec = registry.get("get_price_statistics")
    spec.policy = ToolPolicy(
        owner_scoped=False,
        mutating=False,
        timeout_seconds=0.01,
        max_calls_per_run=3,
    )

    result = await registry.execute(
        "get_price_statistics",
        {"product_id": str(uuid4())},
        _context(session_factory),
    )

    assert result.ok is False
    assert result.error.code is ToolErrorCode.TIMEOUT
    assert result.error.message == "Tool execution timed out."


async def test_graph_pricing_dispatch_persists_evidence_and_step_order(
    session_factory,
):
    product_id = await _create_product(session_factory)
    listing_id, _ = await _create_listing(session_factory, product_id)
    await _create_history_observations(
        session_factory,
        product_id,
        listing_id,
        [("100.00", -timedelta(hours=2)), ("90.00", -timedelta(hours=1))],
    )
    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(
                    _tool_call(
                        "get_price_statistics",
                        {"product_id": str(product_id)},
                        call_id="price-1",
                    ),
                ),
                input_tokens=10,
                output_tokens=4,
                model_name="fake-model",
            ),
            LlmResponse(
                content="Prices have median 95 MAD but limited history.",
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
        context=_context(session_factory),
        record_step=record_step,
        limits=GraphLimits(max_steps=6, total_timeout_seconds=5),
    )

    outcome = await run_graph("price history?")

    assert outcome.answer == "Prices have median 95 MAD but limited history."
    assert outcome.product_ids == [str(product_id)]
    assert outcome.evidence[0]["tool_name"] == "get_price_statistics"
    assert outcome.evidence[0]["ok"] is True
    assert outcome.evidence[0]["result"]["median"] == {
        "amount": "95.00000000",
        "currency": "MAD",
    }
    assert [step["kind"] for step in steps] == ["llm", "tool", "llm"]
    assert steps[1]["tool_name"] == "get_price_statistics"
    assert steps[1]["arguments"] == {"product_id": str(product_id)}
    tool_message = json.loads(llm.calls[1]["messages"][-1]["content"])
    assert tool_message["data"]["confidence"] == "limited_data"


async def test_graph_enforces_pricing_tool_call_budget(session_factory):
    product_id = await _create_product(session_factory)
    listing_id, _ = await _create_listing(session_factory, product_id)
    await _create_history_observations(
        session_factory,
        product_id,
        listing_id,
        [("100.00", -timedelta(hours=2)), ("90.00", -timedelta(hours=1))],
    )
    repeated = [
        LlmResponse(
            content=None,
            tool_calls=(
                _tool_call(
                    "get_price_statistics",
                    {"product_id": str(product_id)},
                    call_id=f"call-{index}",
                ),
            ),
        )
        for index in range(4)
    ] + [LlmResponse(content="Finished after budget.")]
    llm = ScriptedLlm(repeated)
    steps: list[dict] = []

    async def record_step(**fields):
        steps.append(fields)

    run_graph = build_agent_graph(
        llm=llm,
        registry=build_agent_registry(),
        context=_context(session_factory),
        record_step=record_step,
        limits=GraphLimits(max_steps=8, total_timeout_seconds=5),
    )

    outcome = await run_graph("repeated pricing")

    assert outcome.answer == "Finished after budget."
    assert [item["ok"] for item in outcome.evidence] == [True, True, True, False]
    assert outcome.evidence[-1]["error_code"] == "call_budget_exceeded"
    assert sum(1 for step in steps if step["kind"] == "tool") == 4
    assert sum(1 for step in steps if step["kind"] == "llm") == 5


# --- Execution persistence and API integration -------------------------------


async def test_execution_persists_pricing_steps_and_structured_evidence(
    session_factory,
):
    user, run = await _create_run(session_factory)
    product_id = await _create_product(session_factory)
    target_id, _ = await _create_listing(
        session_factory, product_id, price="85.00"
    )
    await _create_listing(session_factory, product_id, price="100.00")
    await _create_history_observations(
        session_factory,
        product_id,
        target_id,
        [
            ("90.00", -timedelta(hours=5)),
            ("95.00", -timedelta(hours=4)),
            ("100.00", -timedelta(hours=3)),
            ("105.00", -timedelta(hours=2)),
            ("110.00", -timedelta(hours=1)),
        ],
    )
    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(
                    _tool_call(
                        "evaluate_product_deal",
                        {"listing_id": str(target_id)},
                        call_id="deal-1",
                    ),
                ),
                input_tokens=8,
                output_tokens=3,
                model_name="fake-model",
            ),
            LlmResponse(
                content="The deterministic verdict is good_value.",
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

    result = await service.execute(run.id, user.id, UserRole.USER, "req-pricing")

    assert result.status == "completed"
    assert result.answer == "The deterministic verdict is good_value."
    assert result.product_ids == [product_id]
    assert result.evidence[0].tool_name == "evaluate_product_deal"
    assert result.evidence[0].ok is True
    evidence = result.evidence[0].result
    assert evidence["verdict"] == "good_value"
    assert evidence["evidence"]["historical"]["benchmark"] == {
        "amount": "100.00000000",
        "currency": "MAD",
    }
    assert evidence["evidence"]["market"]["cheapest"] == {
        "amount": "100.00",
        "currency": "MAD",
    }
    assert evidence["evidence"]["historical"]["discount_vs_median"] == "0.150000"
    assert LISTING_PRICE_ONLY in evidence["limitations"]

    async with session_factory() as session:
        stored = (
            await session.execute(select(AgentRun).where(AgentRun.id == run.id))
        ).scalar_one()
        assert stored.status == "completed"
        assert stored.model_name == "fake-model"
        assert stored.prompt_tokens == 17
        assert stored.completion_tokens == 8
        assert stored.output_data["evidence"][0]["tool_name"] == (
            "evaluate_product_deal"
        )
        steps = await AgentRunStepRepository(session).get_by_run(run.id)
    assert [step.kind for step in steps] == ["llm", "tool", "llm"]
    assert steps[1].tool_name == "evaluate_product_deal"
    assert steps[1].arguments == {"listing_id": str(target_id)}
    assert steps[1].result_summary["ok"] is True
    assert steps[1].result_summary["data"]["verdict"] == "good_value"
    assert steps[1].status == "completed"


async def test_execute_endpoint_uses_pricing_agent_registry(
    client, session_factory, user_a
):
    _, headers = user_a
    real_now = datetime.now(UTC)
    product_id = await _create_product(session_factory)
    target_id, _ = await _create_listing(
        session_factory,
        product_id,
        price="85.00",
        last_checked_at=real_now - timedelta(minutes=5),
    )
    for price, offset in [
        ("90.00", -timedelta(hours=5)),
        ("95.00", -timedelta(hours=4)),
        ("100.00", -timedelta(hours=3)),
        ("105.00", -timedelta(hours=2)),
        ("110.00", -timedelta(hours=1)),
    ]:
        await _create_history(
            session_factory,
            product_id,
            target_id,
            price=price,
            observed_at=real_now + offset,
        )
    session_response = await client.post(
        "/api/v1/shopping-sessions/",
        json={"query": "is this a good deal"},
        headers=headers,
    )
    assert session_response.status_code == 201, session_response.text
    run_response = await client.post(
        "/api/v1/agent-runs/",
        json={
            "session_id": session_response.json()["id"],
            "agent_name": "catalogue-agent",
        },
        headers=headers,
    )
    assert run_response.status_code == 201, run_response.text
    run_id = run_response.json()["id"]

    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(
                    _tool_call(
                        "evaluate_product_deal",
                        {"listing_id": str(target_id)},
                        call_id="deal-1",
                    ),
                ),
                input_tokens=7,
                output_tokens=2,
                model_name="fake-model",
            ),
            LlmResponse(
                content="The deterministic verdict is good_value.",
                input_tokens=5,
                output_tokens=3,
                model_name="fake-model",
            ),
        ]
    )
    config = Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        jwt_secret_key="test-secret-key-that-is-at-least-32-chars",
        agent_enabled=True,
        openai_api_key="test-key",
        openai_model="configured-model",
        agent_max_steps=6,
        agent_total_timeout_seconds=5,
    )
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_agent_settings] = lambda: config
    app.dependency_overrides[get_agent_llm_client] = lambda: llm

    response = await client.post(
        f"/api/v1/agent-runs/{run_id}/execute", headers=headers
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["product_ids"] == [str(product_id)]
    assert body["evidence"][0]["tool_name"] == "evaluate_product_deal"
    assert body["evidence"][0]["result"]["verdict"] == "good_value"
    assert body["evidence"][0]["result"]["evidence"]["historical"][
        "benchmark"
    ] == {"amount": "100.00000000", "currency": "MAD"}
