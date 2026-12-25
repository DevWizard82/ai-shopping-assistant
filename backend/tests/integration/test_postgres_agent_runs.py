"""PostgreSQL verification for agent run steps and atomic claiming."""

import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import ConflictError
from app.models import AgentRun, AgentRunStep, ShoppingSession, User
from app.repositories import AgentRunStepRepository
from app.services import AgentRunService

pytestmark = [pytest.mark.integration, pytest.mark.postgres]


async def _create_run(
    session_factory: async_sessionmaker[AsyncSession],
) -> tuple[User, AgentRun]:
    async with session_factory() as session:
        user = User(
            email=f"pg-agent-{uuid4()}@example.com",
            role="user",
            is_active=True,
        )
        session.add(user)
        await session.flush()
        shopping_session = ShoppingSession(
            user_id=user.id,
            query="postgres agent test",
        )
        session.add(shopping_session)
        await session.flush()
        run = AgentRun(
            session_id=shopping_session.id,
            agent_name="test-agent",
            status="pending",
        )
        session.add(run)
        await session.commit()
        return user, run


async def test_agent_run_steps_schema_and_cascade(
    session_factory: async_sessionmaker[AsyncSession],
):
    _, run = await _create_run(session_factory)
    async with session_factory() as session:
        repository = AgentRunStepRepository(session)
        await repository.create(
            run_id=run.id,
            step_index=0,
            kind="tool",
            tool_name="search_catalogue",
            status="completed",
            arguments={"query": "phone", "api_key": "secret"},
            latency_ms=12,
        )
        await session.commit()

        step = (await repository.get_by_run(run.id))[0]
        assert step.created_at.tzinfo is not None
        assert step.arguments == {"query": "phone", "api_key": "[REDACTED]"}

        with pytest.raises(IntegrityError):
            await repository.create(
                run_id=run.id,
                step_index=0,
                kind="llm",
            )
            await session.commit()
        await session.rollback()

    async with session_factory() as session:
        await session.execute(
            text("DELETE FROM agent_runs WHERE id = :run_id"),
            {"run_id": run.id},
        )
        await session.commit()
        remaining = (
            await session.execute(
                select(AgentRunStep).where(AgentRunStep.run_id == run.id)
            )
        ).scalars().all()
        assert remaining == []


async def test_agent_run_status_constraint_exists(
    session_factory: async_sessionmaker[AsyncSession],
):
    _, run = await _create_run(session_factory)
    async with session_factory() as session:
        with pytest.raises(IntegrityError):
            await session.execute(
                text("UPDATE agent_runs SET status = 'bogus' WHERE id = :run_id"),
                {"run_id": run.id},
            )
            await session.commit()
        await session.rollback()


async def test_concurrent_claim_allows_exactly_one_winner(
    session_factory: async_sessionmaker[AsyncSession],
):
    user, run = await _create_run(session_factory)
    run_id = run.id
    user_id = user.id

    async def attempt() -> str:
        async with session_factory() as session:
            try:
                claimed = await AgentRunService(session).claim_run(run_id, user_id)
            except ConflictError:
                return "conflict"
            assert claimed.status == "running"
            assert claimed.started_at is not None
            return "claimed"

    results = await asyncio.gather(attempt(), attempt())

    assert sorted(results) == ["claimed", "conflict"]

    async with session_factory() as session:
        stored = (
            await session.execute(select(AgentRun).where(AgentRun.id == run_id))
        ).scalar_one()
        assert stored.status == "running"


class _ScriptedLlm:
    model = "fake-model"

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    async def complete(self, messages, tools):
        self.calls += 1
        return self.responses.pop(0)


async def test_concurrent_execution_claims_once_and_persists_steps(
    session_factory: async_sessionmaker[AsyncSession],
):
    from decimal import Decimal

    from app.agents.executor import AgentExecutionService
    from app.agents.llm import LlmResponse, LlmToolCall
    from app.agents.tools.catalogue import build_catalogue_registry
    from app.core.roles import UserRole
    from app.models import Product, ProductListing, Retailer

    user, run = await _create_run(session_factory)
    run_id = run.id
    user_id = user.id

    async with session_factory() as session:
        product = Product(
            name="PostgreSQL Phone",
            brand="Atlas",
            category="electronics.smartphone",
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
        session.add(
            ProductListing(
                product_id=product.id,
                retailer_id=retailer.id,
                title="Offer",
                url=f"https://example.com/{uuid4()}",
                price=Decimal("100.00"),
                currency="MAD",
                external_id=f"SKU-{uuid4()}",
            )
        )
        await session.commit()
        product_id = product.id

    llm = _ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(
                    LlmToolCall(
                        id="call-1",
                        name="get_product",
                        arguments={"product_id": str(product_id)},
                        raw_arguments=f'{{"product_id":"{product_id}"}}',
                    ),
                ),
                input_tokens=5,
                output_tokens=2,
                model_name="fake-model",
            ),
            LlmResponse(
                content="PostgreSQL Phone found.",
                input_tokens=6,
                output_tokens=3,
                model_name="fake-model",
            ),
        ]
    )

    async def attempt() -> str:
        service = AgentExecutionService(
            session_factory=session_factory,
            llm=llm,
            registry=build_catalogue_registry(),
        )
        try:
            result = await service.execute(
                run_id, user_id, UserRole.USER, "req-concurrent"
            )
        except ConflictError:
            return "conflict"
        assert result.status == "completed"
        assert result.evidence[0].result["name"] == "PostgreSQL Phone"
        return "completed"

    results = await asyncio.gather(attempt(), attempt())

    assert sorted(results) == ["completed", "conflict"]
    assert llm.calls == 2

    async with session_factory() as session:
        stored = (
            await session.execute(select(AgentRun).where(AgentRun.id == run_id))
        ).scalar_one()
        assert stored.status == "completed"
        assert stored.model_name == "fake-model"
        assert stored.prompt_tokens == 11
        assert stored.completion_tokens == 5
        steps = (
            await session.execute(
                select(AgentRunStep)
                .where(AgentRunStep.run_id == run_id)
                .order_by(AgentRunStep.step_index)
            )
        ).scalars().all()
        assert [step.kind for step in steps] == ["llm", "tool", "llm"]
        assert steps[1].arguments == {"product_id": str(product_id)}
        assert steps[1].result_summary["ok"] is True


async def test_postgres_agent_execution_dispatches_pricing_tool(
    session_factory: async_sessionmaker[AsyncSession],
):
    from datetime import UTC, datetime, timedelta
    from decimal import Decimal

    from app.agents.executor import AgentExecutionService
    from app.agents.llm import LlmResponse, LlmToolCall
    from app.agents.tools.defaults import build_agent_registry
    from app.core.roles import UserRole
    from app.models import PriceHistory, Product, ProductListing, Retailer

    user, run = await _create_run(session_factory)
    now = datetime.now(UTC)
    async with session_factory() as session:
        product = Product(
            name="PostgreSQL Pricing Phone",
            brand="Atlas",
            category="electronics.smartphone",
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
            title="Offer",
            url=f"https://example.com/{uuid4()}",
            price=Decimal("95.00"),
            currency="MAD",
            availability="in_stock",
            condition="new",
            last_checked_at=now - timedelta(minutes=5),
            external_id=f"SKU-{uuid4()}",
        )
        session.add(listing)
        await session.flush()
        for index, price in enumerate(("100.00", "90.00", "95.00")):
            observed_at = now - timedelta(hours=3 - index)
            session.add(
                PriceHistory(
                    listing_id=listing.id,
                    listing_reference=listing.id,
                    price=Decimal(price),
                    currency="MAD",
                    observed_at=observed_at,
                    recorded_at=observed_at,
                    source_kind="manual",
                    observation_key=f"pg-obs-{uuid4().hex}",
                    product_id=product.id,
                    retailer_id=retailer.id,
                    availability="in_stock",
                    condition="new",
                )
            )
        await session.commit()
        product_id = product.id

    llm = _ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(
                    LlmToolCall(
                        id="call-1",
                        name="get_price_statistics",
                        arguments={"product_id": str(product_id)},
                        raw_arguments=f'{{"product_id":"{product_id}"}}',
                    ),
                ),
                input_tokens=4,
                output_tokens=2,
                model_name="fake-model",
            ),
            LlmResponse(
                content="Median historical price is 95 MAD.",
                input_tokens=5,
                output_tokens=3,
                model_name="fake-model",
            ),
        ]
    )
    service = AgentExecutionService(
        session_factory=session_factory,
        llm=llm,
        registry=build_agent_registry(),
        max_steps=6,
        total_timeout_seconds=10,
    )

    result = await service.execute(
        run.id, user.id, UserRole.USER, "req-postgres-pricing"
    )

    assert result.status == "completed"
    assert result.product_ids == [product_id]
    assert result.evidence[0].tool_name == "get_price_statistics"
    assert result.evidence[0].ok is True
    assert result.evidence[0].result["median"] == {
        "amount": "95.00000000",
        "currency": "MAD",
    }
    assert result.evidence[0].result["confidence"] == "limited_data"

    async with session_factory() as session:
        stored = (
            await session.execute(select(AgentRun).where(AgentRun.id == run.id))
        ).scalar_one()
        assert stored.status == "completed"
        assert stored.prompt_tokens == 9
        assert stored.completion_tokens == 5
        steps = (
            await session.execute(
                select(AgentRunStep)
                .where(AgentRunStep.run_id == run.id)
                .order_by(AgentRunStep.step_index)
            )
        ).scalars().all()
        assert [step.kind for step in steps] == ["llm", "tool", "llm"]
        assert steps[1].tool_name == "get_price_statistics"
        assert steps[1].arguments == {"product_id": str(product_id)}
        assert steps[1].result_summary["ok"] is True


async def test_postgres_concurrent_different_runs_enforce_per_user_concurrency_limit(
    session_factory: async_sessionmaker[AsyncSession],
):
    from app.agents.executor import AgentExecutionService
    from app.agents.llm import LlmResponse
    from app.agents.tools.catalogue import build_catalogue_registry
    from app.core.roles import UserRole
    from app.services.agent import AgentConcurrencyLimitError

    user_a, run_a1 = await _create_run(session_factory)
    # Attach run_a2 to a second session owned by user_a to verify cross-session enforcement.
    async with session_factory() as session:
        session_a2 = ShoppingSession(user_id=user_a.id, query="second session")
        session.add(session_a2)
        await session.flush()
        run_a2_obj = AgentRun(
            session_id=session_a2.id,
            agent_name="test-agent",
            status="pending",
            input_data={"query": "second"},
        )
        session.add(run_a2_obj)
        await session.commit()
        run_a2_id = run_a2_obj.id

    user_b, run_b1 = await _create_run(session_factory)

    class _BarrierLlm:
        model = "fake-model"

        def __init__(self):
            self.entered = 0

        async def complete(self, messages, tools):
            self.entered += 1
            await asyncio.sleep(0.08)
            return LlmResponse(content="ok", model_name="fake-model")

    llm = _BarrierLlm()

    async def execute_run(run_id, uid):
        service = AgentExecutionService(
            session_factory=session_factory,
            llm=llm,
            registry=build_catalogue_registry(),
            max_concurrent_runs=1,
            rate_limit_requests=10,
            rate_limit_window_seconds=60,
        )
        try:
            res = await service.execute(run_id, uid, UserRole.USER, "req-pg-limit")
            return res.status
        except AgentConcurrencyLimitError:
            return "limit_exceeded"

    results = await asyncio.gather(
        execute_run(run_a1.id, user_a.id),
        execute_run(run_a2_id, user_a.id),
        execute_run(run_b1.id, user_b.id),
    )

    assert sorted(results[:2]) == ["completed", "limit_exceeded"]
    assert results[2] == "completed"


async def test_postgres_cancellation_owner_isolation_and_rate_limiting(
    session_factory: async_sessionmaker[AsyncSession],
):
    from app.core.exceptions import NotFoundError
    from app.schemas.agent import AgentRunExecutionUpdate
    from app.services.agent import AgentRateLimitError

    owner, run_to_cancel = await _create_run(session_factory)
    other_user, _ = await _create_run(session_factory)

    # Owner isolation: another user cannot get, claim, or cancel the owner's run.
    async with session_factory() as session:
        service = AgentRunService(session)
        with pytest.raises(NotFoundError):
            await service.get_agent_run(run_to_cancel.id, other_user.id)
        with pytest.raises(NotFoundError):
            await service.claim_run(run_to_cancel.id, other_user.id)
        with pytest.raises(NotFoundError):
            await service.update_execution(
                run_to_cancel.id,
                other_user.id,
                AgentRunExecutionUpdate.model_validate({"status": "cancelled"}),
            )

    # Cancellation persists in PostgreSQL with finished_at set.
    async with session_factory() as session:
        cancelled = await AgentRunService(session).update_execution(
            run_to_cancel.id,
            owner.id,
            AgentRunExecutionUpdate.model_validate({"status": "cancelled"}),
        )
        assert cancelled.status == "cancelled"
        assert cancelled.finished_at is not None

    async with session_factory() as session:
        stored = (
            await session.execute(
                select(AgentRun).where(AgentRun.id == run_to_cancel.id)
            )
        ).scalar_one()
        assert stored.status == "cancelled"
        assert stored.finished_at is not None

    # Rate limiting: second claim within the window is rejected once limit=1 is reached.
    async with session_factory() as session:
        shopping_session = ShoppingSession(user_id=owner.id, query="rate limit test")
        session.add(shopping_session)
        await session.flush()
        run_1 = AgentRun(
            session_id=shopping_session.id,
            agent_name="test-agent",
            status="pending",
        )
        run_2 = AgentRun(
            session_id=shopping_session.id,
            agent_name="test-agent",
            status="pending",
        )
        session.add_all([run_1, run_2])
        await session.commit()
        run_1_id, run_2_id = run_1.id, run_2.id

    async with session_factory() as session:
        service = AgentRunService(session)
        claimed = await service.claim_run(
            run_1_id,
            owner.id,
            max_concurrent_runs=5,
            rate_limit_requests=1,
            rate_limit_window_seconds=60,
        )
        assert claimed.status == "running"

        with pytest.raises(AgentRateLimitError):
            await service.claim_run(
                run_2_id,
                owner.id,
                max_concurrent_runs=5,
                rate_limit_requests=1,
                rate_limit_window_seconds=60,
            )


async def test_postgres_agent_run_indexes_exist(
    session_factory: async_sessionmaker[AsyncSession],
):
    async with session_factory() as session:
        index_names = set(
            (
                await session.execute(
                    text(
                        "SELECT indexname FROM pg_indexes "
                        "WHERE schemaname = 'public' "
                        "AND tablename IN ('agent_runs', 'agent_run_steps')"
                    )
                )
            )
            .scalars()
            .all()
        )
        assert {
            "ix_agent_runs_session_id",
            "ix_agent_runs_started_at",
            "ix_agent_run_steps_run_id",
            "ix_agent_run_steps_run_step",
            "uq_agent_run_steps_run_step",
        }.issubset(index_names)
