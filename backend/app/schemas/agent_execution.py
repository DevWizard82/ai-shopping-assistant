from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AgentEvidenceRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_name: str
    tool_call_id: str | None = None
    ok: bool
    arguments: dict | None = None
    result: Any | None = None
    error_code: str | None = None


class AgentExecutionRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    status: str
    answer: str
    evidence: list[AgentEvidenceRead]
    product_ids: list[UUID]
    limitations: list[str]
