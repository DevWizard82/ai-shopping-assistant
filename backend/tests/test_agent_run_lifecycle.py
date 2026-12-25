from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.lifecycle import AgentRunStatus, can_transition
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.models import AgentRun, ShoppingSession, User
from app.repositories import AgentRunStepRepository
from app.schemas.agent import (
    AgentRunExecutionUpdate,
)
from app.services import AgentRunService


async def _create_run(
    db_session: AsyncSession,
    *,
    status: str = "pending",
    with_user: User | None = None,
) -> tuple[User, AgentRun]:
    user = with_user or User(
        email=f"agent-{uuid4()}@example.com",
        role="user",
        is_active=True,
    )
    if with_user is None:
        db_session.add(user)
        await db_session.flush()
    session = ShoppingSession(user_id=user.id, query="agent run test")
    db_session.add(session)
    await db_session.flush()
    run = AgentRun(
        session_id=session.id,
        agent_name="test-agent",
        status=status,
    )
    db_session.add(run)
    await db_session.commit()
    return user, run


# --- AgentRunStep persistence ------------------------------------------------


async def test_steps_are_retrieved_in_step_order(db_session):
    _, run = await _create_run(db_session)
    repository = AgentRunStepRepository(db_session)

    await repository.create(
        run_id=run.id,
        step_index=2,
        kind="llm",
        status="completed",
        result_summary={"text": "third"},
    )
    await repository.create(
        run_id=run.id,
        step_index=0,
        kind="tool",
        status="completed",
        tool_name="search_catalogue",
        tool_call_id="call-1",
        arguments={"query": "phone"},
    )
    await repository.create(
        run_id=run.id,
        step_index=1,
        kind="llm",
        status="failed",
        error={"code": "timeout", "message": "timed out"},
    )
    await db_session.commit()

    steps = await repository.get_by_run(run.id)

    assert [step.step_index for step in steps] == [0, 1, 2]
    assert steps[0].tool_name == "search_catalogue"
    assert steps[1].error == {"code": "timeout", "message": "timed out"}
    assert steps[2].result_summary == {"text": "third"}
    assert steps[0].created_at is not None


async def test_duplicate_step_index_is_rejected(db_session):
    _, run = await _create_run(db_session)
    repository = AgentRunStepRepository(db_session)
    await repository.create(run_id=run.id, step_index=0, kind="llm")
    await db_session.commit()

    with pytest.raises(IntegrityError):
        await repository.create(run_id=run.id, step_index=0, kind="llm")
        await db_session.commit()
    await db_session.rollback()


async def test_step_payloads_are_redacted_before_persistence(db_session):
    _, run = await _create_run(db_session)
    repository = AgentRunStepRepository(db_session)

    step = await repository.create(
        run_id=run.id,
        step_index=0,
        kind="tool",
        tool_name="http",
        arguments={
            "query": "phone",
            "api_key": "sk-secret",
            "nested": {"password": "hunter2", "authorization": "Bearer abc"},
            "prompt_tokens": 12,
        },
        result_summary={"text": "Bearer leaked-token"},
    )
    await db_session.commit()
    run_id = run.id
    db_session.expire_all()

    stored = await repository.get_by_run_and_index(run_id, 0)
    assert stored is not None
    assert stored.arguments == {
        "query": "phone",
        "api_key": "[REDACTED]",
        "nested": {"password": "[REDACTED]", "authorization": "[REDACTED]"},
        "prompt_tokens": 12,
    }
    assert stored.result_summary == {"text": "[REDACTED]"}
    assert step.id == stored.id


# --- Lifecycle transitions ---------------------------------------------------


def test_transition_table():
    assert can_transition("pending", "running")
    assert can_transition("pending", "cancelled")
    assert can_transition("running", "completed")
    assert can_transition("running", "failed")
    assert can_transition("running", "cancelled")
    assert not can_transition("pending", "completed")
    assert not can_transition("completed", "running")
    assert not can_transition("failed", "cancelled")
    assert not can_transition("cancelled", "pending")
    assert not can_transition("unknown", "running")


async def test_claim_moves_pending_run_to_running(db_session):
    user, run = await _create_run(db_session)
    service = AgentRunService(db_session, clock=lambda: datetime(2026, 1, 1, tzinfo=UTC))

    claimed = await service.claim_run(run.id, user.id)

    assert claimed.status == AgentRunStatus.RUNNING.value
    assert claimed.started_at is not None
    assert claimed.started_at.replace(tzinfo=None) == datetime(2026, 1, 1)


async def test_duplicate_claim_is_rejected(db_session):
    user, run = await _create_run(db_session)
    service = AgentRunService(db_session)

    await service.claim_run(run.id, user.id)
    with pytest.raises(ConflictError):
        await service.claim_run(run.id, user.id)


async def test_claim_rejects_non_pending_run(db_session):
    user, run = await _create_run(db_session, status="completed")
    service = AgentRunService(db_session)

    with pytest.raises(ConflictError):
        await service.claim_run(run.id, user.id)


async def test_invalid_lifecycle_update_is_rejected(db_session):
    user, run = await _create_run(db_session, status="completed")
    service = AgentRunService(db_session)

    with pytest.raises(ConflictError):
        await service.update_execution(
            run.id,
            user.id,
            AgentRunExecutionUpdate.model_validate({"status": "running"}),
        )


async def test_update_execution_cannot_bypass_claim(db_session):
    user, run = await _create_run(db_session)
    service = AgentRunService(db_session)

    with pytest.raises(BusinessRuleError):
        await service.update_execution(
            run.id,
            user.id,
            AgentRunExecutionUpdate.model_validate({"status": "running"}),
        )


async def test_ownership_errors_do_not_leak_existence(db_session):
    owner, run = await _create_run(db_session)
    other = User(
        email=f"other-{uuid4()}@example.com",
        role="user",
        is_active=True,
    )
    db_session.add(other)
    await db_session.commit()
    run_id = run.id
    owner_id = owner.id
    other_id = other.id
    service = AgentRunService(db_session)

    with pytest.raises(NotFoundError):
        await service.claim_run(run_id, other_id)
    with pytest.raises(NotFoundError):
        await service.update_execution(
            run_id,
            other_id,
            AgentRunExecutionUpdate.model_validate({"status": "completed"}),
        )
    with pytest.raises(NotFoundError):
        await service.delete_agent_run(run_id, other_id)
    with pytest.raises(NotFoundError):
        await service.claim_run(uuid4(), owner_id)


# --- update_execution optional-field handling --------------------------------


async def test_status_only_update_preserves_existing_optional_fields(db_session):
    user, run = await _create_run(db_session)
    service = AgentRunService(db_session)
    await service.claim_run(run.id, user.id)
    await service.update_execution(
        run.id,
        user.id,
        AgentRunExecutionUpdate.model_validate(
            {
                "output_data": {"answer": "ok"},
                "model_name": "test-model",
                "prompt_tokens": 10,
                "completion_tokens": 5,
            }
        ),
    )

    updated = await service.update_execution(
        run.id,
        user.id,
        AgentRunExecutionUpdate.model_validate({"status": "completed"}),
    )

    assert updated.status == "completed"
    assert updated.output_data == {"answer": "ok"}
    assert updated.model_name == "test-model"
    assert updated.prompt_tokens == 10
    assert updated.completion_tokens == 5
    assert updated.finished_at is not None


async def test_explicit_null_clears_only_the_given_field(db_session):
    user, run = await _create_run(db_session)
    service = AgentRunService(db_session)
    await service.claim_run(run.id, user.id)
    await service.update_execution(
        run.id,
        user.id,
        AgentRunExecutionUpdate.model_validate(
            {
                "output_data": {"answer": "ok"},
                "error_message": "temporary",
                "model_name": "test-model",
            }
        ),
    )

    updated = await service.update_execution(
        run.id,
        user.id,
        AgentRunExecutionUpdate.model_validate({"error_message": None}),
    )

    assert updated.error_message is None
    assert updated.output_data == {"answer": "ok"}
    assert updated.model_name == "test-model"


async def test_pending_run_can_be_cancelled_without_claim(db_session):
    user, run = await _create_run(db_session)
    service = AgentRunService(db_session)

    cancelled = await service.update_execution(
        run.id,
        user.id,
        AgentRunExecutionUpdate.model_validate({"status": "cancelled"}),
    )

    assert cancelled.status == "cancelled"
    assert cancelled.finished_at is not None


# --- API security ------------------------------------------------------------


async def test_public_api_cannot_forge_execution_metadata(client, user_a):
    _, headers = user_a
    session_response = await client.post(
        "/api/v1/shopping-sessions/",
        json={"query": "forge me"},
        headers=headers,
    )
    assert session_response.status_code == 201
    session_id = session_response.json()["id"]

    created = await client.post(
        "/api/v1/agent-runs/",
        json={"session_id": session_id, "agent_name": "test-agent"},
        headers=headers,
    )
    assert created.status_code == 201
    run = created.json()
    run_id = run["id"]
    assert run["status"] == "pending"

    for headers_for_request in (headers, {}):
        response = await client.patch(
            f"/api/v1/agent-runs/{run_id}/execution",
            json={
                "status": "completed",
                "output_data": {"forged": True},
                "model_name": "forged-model",
                "prompt_tokens": 999,
                "finished_at": "2026-01-01T00:00:00Z",
            },
            headers=headers_for_request,
        )
        assert response.status_code in (401, 404, 405)

    fetched = await client.get(f"/api/v1/agent-runs/{run_id}", headers=headers)
    assert fetched.status_code == 200
    body = fetched.json()
    assert body["status"] == "pending"
    assert body["output_data"] is None
    assert body["model_name"] is None
    assert body["prompt_tokens"] is None
    assert body["finished_at"] is None
