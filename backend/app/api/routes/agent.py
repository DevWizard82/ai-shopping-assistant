from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser, get_db
from app.schemas.agent import (
    AgentRunCreate,
    AgentRunExecutionUpdate,
    AgentRunRead,
)
from app.services import AgentRunService

router = APIRouter()


def get_agent_run_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> AgentRunService:
    return AgentRunService(session)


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


@router.patch("/{run_id}/execution", response_model=AgentRunRead)
async def update_agent_execution(
    run_id: UUID,
    data: AgentRunExecutionUpdate,
    current_user: CurrentUser,
    service: Annotated[AgentRunService, Depends(get_agent_run_service)],
):
    return await service.update_execution(
        run_id=run_id,
        user_id=current_user.id,
        status=data.status,
        output_data=data.output_data,
        error_message=data.error_message,
        model_name=data.model_name,
        prompt_tokens=data.prompt_tokens,
        completion_tokens=data.completion_tokens,
        started_at=data.started_at,
        finished_at=data.finished_at,
    )


@router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent_run(
    run_id: UUID,
    current_user: CurrentUser,
    service: Annotated[AgentRunService, Depends(get_agent_run_service)],
):
    await service.delete_agent_run(run_id, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
