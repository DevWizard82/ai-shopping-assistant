from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.agents.lifecycle import AgentRunStatus
from app.schemas.common import ORMBaseSchema


class AgentRunCreate(ORMBaseSchema):
    session_id: UUID
    agent_name: str = Field(min_length=2, max_length=100)
    input_data: dict = Field(default_factory=dict)


class AgentRunRead(ORMBaseSchema):
    id: UUID
    session_id: UUID | None
    agent_name: str
    status: str
    input_data: dict
    output_data: dict | None
    error_message: str | None
    model_name: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    started_at: datetime | None
    finished_at: datetime | None


class AgentRunExecutionUpdate(ORMBaseSchema):
    status: AgentRunStatus | None = None
    output_data: dict | None = None
    error_message: str | None = None
    model_name: str | None = None
    prompt_tokens: int | None = Field(default=None, ge=0)
    completion_tokens: int | None = Field(default=None, ge=0)
    started_at: datetime | None = None
    finished_at: datetime | None = None


class AgentRunStepRead(ORMBaseSchema):
    id: UUID
    run_id: UUID
    step_index: int
    kind: str
    status: str
    tool_name: str | None
    tool_call_id: str | None
    arguments: dict | None
    result_summary: dict | None
    error: dict | None
    latency_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    created_at: datetime
