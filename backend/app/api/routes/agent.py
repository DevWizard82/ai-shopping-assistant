from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.events import _TERMINAL_EVENTS, event_store
from app.agents.executor import (
    AgentExecutionFailedError,
    AgentExecutionService,
    AgentExecutionTimeoutError,
)
from app.agents.llm import (
    AgentConfigurationError,
    AgentDisabledError,
    LlmClient,
    build_llm_client,
)
from app.agents.tools.defaults import build_agent_registry
from app.api.dependencies import CacheDep, CurrentUser, SessionFactoryDep, get_db
from app.core.config import Settings, settings
from app.schemas.agent import AgentRunCreate, AgentRunRead, AgentRunStepRead
from app.schemas.agent_execution import AgentExecutionRead
from app.services import AgentRunService
from app.services.agent import AgentConcurrencyLimitError, AgentRateLimitError

router = APIRouter()

_TERMINAL_RUN_STATUSES = frozenset({"completed", "failed", "cancelled", "timed_out"})


def get_agent_run_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> AgentRunService:
    return AgentRunService(session)


def get_agent_settings() -> Settings:
    return settings


async def get_agent_llm_client(
    config: Annotated[Settings, Depends(get_agent_settings)],
) -> AsyncGenerator[LlmClient, None]:
    """Build the provider client per request and close it afterwards.

    Missing configuration and the feature gate fail with 503 before any run is
    claimed. No provider network call happens during application startup.
    """
    try:
        llm = build_llm_client(config)
    except AgentDisabledError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Agent execution is disabled",
        ) from exc
    except AgentConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Agent provider is not configured",
        ) from exc

    try:
        yield llm
    finally:
        aclose = getattr(llm, "aclose", None)
        if callable(aclose):
            await aclose()


@router.post(
    "/",
    response_model=AgentRunRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_agent_run(
    data: AgentRunCreate,
    current_user: CurrentUser,
    service: Annotated[AgentRunService, Depends(get_agent_run_service)],
):
    return await service.create_agent_run(data, current_user.id)


@router.get(
    "/session/{session_id}",
    response_model=list[AgentRunRead],
)
async def get_session_agent_runs(
    session_id: UUID,
    current_user: CurrentUser,
    service: Annotated[AgentRunService, Depends(get_agent_run_service)],
):
    return await service.get_session_runs(session_id, current_user.id)


@router.get("/{run_id}", response_model=AgentRunRead)
async def get_agent_run(
    run_id: UUID,
    current_user: CurrentUser,
    service: Annotated[AgentRunService, Depends(get_agent_run_service)],
):
    return await service.get_agent_run(run_id, current_user.id)


@router.get("/{run_id}/steps", response_model=list[AgentRunStepRead])
async def get_agent_run_steps(
    run_id: UUID,
    current_user: CurrentUser,
    service: Annotated[AgentRunService, Depends(get_agent_run_service)],
):
    return await service.get_run_steps(run_id, current_user.id)


@router.get("/{run_id}/events")
async def stream_agent_run_events(
    run_id: UUID,
    request: Request,
    current_user: CurrentUser,
    service: Annotated[AgentRunService, Depends(get_agent_run_service)],
    last_event_id_query: str | None = Query(default=None, alias="last_event_id"),
    last_event_id_header: str | None = Header(default=None, alias="Last-Event-ID"),
):
    """Stream SSE events for an owned agent run with Last-Event-ID replay."""
    run = await service.get_agent_run(run_id, current_user.id)
    run_id_str = str(run_id)
    cursor = last_event_id_header or last_event_id_query

    async def event_stream():
        nonlocal cursor
        idle_polls = 0
        while True:
            if await request.is_disconnected():
                break

            events = await event_store.subscribe_events(run_id_str, cursor)
            if events:
                idle_polls = 0
                for ev in events:
                    ev_id = ev.get("id", "")
                    ev_type = ev.get("event_type", "message")
                    payload = json.dumps(ev.get("data", {}), default=str)
                    cursor = str(ev_id) if ev_id else cursor
                    yield f"id: {ev_id}\nevent: {ev_type}\ndata: {payload}\n\n"
                    if ev_type in _TERMINAL_EVENTS:
                        return
            else:
                idle_polls += 1
                if run.status in _TERMINAL_RUN_STATUSES:
                    terminal_type = (
                        "execution_completed"
                        if run.status == "completed"
                        else "execution_failed"
                    )
                    yield (
                        f"event: {terminal_type}\n"
                        f"data: {json.dumps({'run_id': run_id_str, 'status': run.status})}\n\n"
                    )
                    return
                if idle_polls >= 40:
                    return
                await asyncio.sleep(0.05)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{run_id}/execute", response_model=AgentExecutionRead)
async def execute_agent_run(
    run_id: UUID,
    current_user: CurrentUser,
    session_factory: SessionFactoryDep,
    cache: CacheDep,
    config: Annotated[Settings, Depends(get_agent_settings)],
    llm: Annotated[LlmClient, Depends(get_agent_llm_client)],
):
    """Execute an owned pending run with the read-only consumer agent."""
    service = AgentExecutionService(
        session_factory=session_factory,
        cache=cache,
        llm=llm,
        registry=build_agent_registry(),
        max_steps=config.agent_max_steps,
        total_timeout_seconds=config.agent_total_timeout_seconds,
        max_input_chars=config.agent_max_input_chars,
        max_concurrent_runs=config.agent_max_concurrent_runs_per_user,
        rate_limit_requests=config.agent_rate_limit_requests,
        rate_limit_window_seconds=config.agent_rate_limit_window_seconds,
    )
    try:
        return await service.execute(
            run_id=run_id,
            user_id=current_user.id,
            role=current_user.role,
            request_id=str(uuid4()),
        )
    except AgentConcurrencyLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Agent execution concurrency limit exceeded",
        ) from exc
    except AgentRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Agent execution rate limit exceeded",
        ) from exc
    except AgentExecutionTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Agent execution timed out",
        ) from exc
    except AgentExecutionFailedError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Agent execution failed",
        ) from exc


@router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent_run(
    run_id: UUID,
    current_user: CurrentUser,
    service: Annotated[AgentRunService, Depends(get_agent_run_service)],
):
    await service.delete_agent_run(run_id, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
