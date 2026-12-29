import json
from uuid import UUID

import pytest
from sqlalchemy import select

from app.agents.llm import LlmResponse, LlmToolCall
from app.agents.metrics import reset_for_tests, snapshot
from app.api.dependencies import get_session_factory
from app.api.routes.agent import get_agent_llm_client, get_agent_settings
from app.core.config import Settings
from app.main import app
from app.models import AgentRunStep
from tests.helpers import create_product, register_and_login


class ScriptedLlm:
    model = "fake-model"

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def complete(self, messages, tools):
        self.calls.append({"messages": messages, "tools": tools})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _settings(**overrides):
    base = {
        "database_url": "sqlite+aiosqlite:///:memory:",
        "jwt_secret_key": "test-secret-key-that-is-at-least-32-chars",
        "agent_enabled": True,
        "openai_api_key": "test-key",
        "openai_model": "fake-model",
        "agent_max_steps": 6,
        "agent_total_timeout_seconds": 5,
        "agent_max_concurrent_runs_per_user": 1,
        "agent_rate_limit_requests": 10,
        "agent_rate_limit_window_seconds": 60,
    }
    base.update(overrides)
    return Settings(**base)


def _enable(session_factory, llm, **config_overrides):
    config = _settings(**config_overrides)
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_agent_settings] = lambda: config
    app.dependency_overrides[get_agent_llm_client] = lambda: llm
    return config


def _tool_call(name, arguments, call_id="call-1"):
    return LlmToolCall(
        id=call_id,
        name=name,
        arguments=arguments,
        raw_arguments=json.dumps(arguments),
    )


async def _load_steps(session_factory, run_id: UUID):
    async with session_factory() as session:
        result = await session.execute(
            select(AgentRunStep).where(AgentRunStep.run_id == run_id).order_by(AgentRunStep.step_index)
        )
        return list(result.scalars().all())


@pytest.mark.asyncio
async def test_e2e_authenticated_user_can_execute_agent_and_see_evidence(client, session_factory, curator_headers):
    reset_for_tests()
    product = await create_product(client, name="Atlas Phone X", headers=curator_headers)
    _user, headers = await register_and_login(client, "e2e-user@example.com")

    session_resp = await client.post(
        "/api/v1/shopping-sessions/",
        json={"query": "Search my saved catalogue for Atlas Phone X"},
        headers=headers,
    )
    assert session_resp.status_code == 201
    session_id = session_resp.json()["id"]

    run_resp = await client.post(
        "/api/v1/agent-runs/",
        json={"session_id": session_id, "agent_name": "shopping-assistant", "input_data": {"query": "Find Atlas Phone X"}},
        headers=headers,
    )
    assert run_resp.status_code == 201
    run_id = run_resp.json()["id"]

    llm = ScriptedLlm(
        [
            LlmResponse(
                content=None,
                tool_calls=(_tool_call("get_product", {"product_id": product["id"]}, "call-1"),),
                input_tokens=10,
                output_tokens=4,
                model_name="fake-model",
            ),
            LlmResponse(
                content=f"Atlas Phone X (id {product['id']}) is available in the catalogue.",
                input_tokens=8,
                output_tokens=6,
                model_name="fake-model",
            ),
        ]
    )
    _enable(session_factory, llm)

    exec_resp = await client.post(f"/api/v1/agent-runs/{run_id}/execute", headers=headers)
    assert exec_resp.status_code == 200, exec_resp.text
    body = exec_resp.json()
    assert body["status"] == "completed"
    assert body["run_id"] == run_id
    assert product["id"] in body["product_ids"]
    assert body["evidence"][0]["tool_name"] == "get_product"
    assert body["evidence"][0]["ok"] is True
    assert "Atlas Phone X" in body["answer"]

    steps = await _load_steps(session_factory, UUID(run_id))
    assert [s.kind for s in steps] == ["llm", "tool", "llm"]
    assert all(s.status == "completed" for s in steps)

    # same session can have a second run (server-validated history path)
    run2 = await client.post(
        "/api/v1/agent-runs/",
        json={"session_id": session_id, "agent_name": "shopping-assistant", "input_data": {"query": "Tell me more"}},
        headers=headers,
    )
    assert run2.status_code == 201
    llm.responses.extend([
        LlmResponse(content="Follow-up answer based on prior context.", input_tokens=3, output_tokens=3, model_name="fake-model")
    ])
    exec2 = await client.post(f"/api/v1/agent-runs/{run2.json()['id']}/execute", headers=headers)
    assert exec2.status_code == 200
    assert exec2.json()["answer"] == "Follow-up answer based on prior context."
    assert any(m["role"] == "assistant" and "Previous answer" in m["content"] for m in llm.calls[-1]["messages"])

    metrics = snapshot()
    assert metrics["executions_completed"] >= 2
    assert metrics["tool_calls"] >= 1


@pytest.mark.asyncio
async def test_e2e_foreign_user_cannot_execute_or_read_run(client, session_factory, curator_headers):
    reset_for_tests()
    await create_product(client, name="Atlas Phone X", headers=curator_headers)
    _owner, owner_headers = await register_and_login(client, "owner@example.com")
    _, other_headers = await register_and_login(client, "other@example.com")

    session_resp = await client.post("/api/v1/shopping-sessions/", json={"query": "Find phone"}, headers=owner_headers)
    session_id = session_resp.json()["id"]
    run_resp = await client.post("/api/v1/agent-runs/", json={"session_id": session_id, "agent_name": "shopping-assistant"}, headers=owner_headers)
    run_id = run_resp.json()["id"]

    llm = ScriptedLlm([LlmResponse(content="should not run")])
    _enable(session_factory, llm)

    assert (await client.get(f"/api/v1/agent-runs/{run_id}", headers=other_headers)).status_code == 404
    assert (await client.post(f"/api/v1/agent-runs/{run_id}/execute", headers=other_headers)).status_code == 404
    assert llm.calls == []


@pytest.mark.asyncio
async def test_rate_limit_returns_429(client, session_factory):
    reset_for_tests()
    _, headers = await register_and_login(client, "ratelimit@example.com")
    session_resp = await client.post("/api/v1/shopping-sessions/", json={"query": "test query"}, headers=headers)
    session_id = session_resp.json()["id"]
    llm = ScriptedLlm([
        LlmResponse(content="one", model_name="fake-model"),
        LlmResponse(content="two", model_name="fake-model"),
    ])
    _enable(session_factory, llm, agent_rate_limit_requests=1, agent_rate_limit_window_seconds=60)

    run1 = await client.post("/api/v1/agent-runs/", json={"session_id": session_id, "agent_name": "shopping-assistant"}, headers=headers)
    run2 = await client.post("/api/v1/agent-runs/", json={"session_id": session_id, "agent_name": "shopping-assistant"}, headers=headers)
    first = await client.post(f"/api/v1/agent-runs/{run1.json()['id']}/execute", headers=headers)
    second = await client.post(f"/api/v1/agent-runs/{run2.json()['id']}/execute", headers=headers)
    assert first.status_code == 200
    assert second.status_code == 429
    assert "rate limit" in second.json()["detail"].lower()


@pytest.mark.asyncio
async def test_concurrent_different_runs_same_user_enforces_concurrency_limit(
    client, session_factory
):
    import asyncio

    reset_for_tests()
    _, headers = await register_and_login(client, "concurrent-limit@example.com")
    session_resp = await client.post(
        "/api/v1/shopping-sessions/",
        json={"query": "concurrent query"},
        headers=headers,
    )
    session_id = session_resp.json()["id"]
    run1 = await client.post(
        "/api/v1/agent-runs/",
        json={"session_id": session_id, "agent_name": "shopping-assistant"},
        headers=headers,
    )
    run2 = await client.post(
        "/api/v1/agent-runs/",
        json={"session_id": session_id, "agent_name": "shopping-assistant"},
        headers=headers,
    )

    entered = asyncio.Event()
    release = asyncio.Event()

    class _BarrierLlm:
        model = "fake-model"

        async def complete(self, messages, tools):
            entered.set()
            await release.wait()
            return LlmResponse(content="done", model_name="fake-model")

    _enable(
        session_factory,
        _BarrierLlm(),
        agent_max_concurrent_runs_per_user=1,
        agent_rate_limit_requests=10,
    )

    first_task = asyncio.create_task(
        client.post(f"/api/v1/agent-runs/{run1.json()['id']}/execute", headers=headers)
    )
    await entered.wait()
    second_resp = await client.post(
        f"/api/v1/agent-runs/{run2.json()['id']}/execute", headers=headers
    )
    release.set()
    first_resp = await first_task

    assert first_resp.status_code == 200
    assert second_resp.status_code == 429
    assert "concurrency limit" in second_resp.json()["detail"].lower()
