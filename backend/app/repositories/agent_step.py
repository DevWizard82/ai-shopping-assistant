from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.redaction import redact_json
from app.models import AgentRunStep


class AgentRunStepRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        *,
        run_id: UUID,
        step_index: int,
        kind: str,
        status: str = "pending",
        tool_name: str | None = None,
        tool_call_id: str | None = None,
        arguments: dict | None = None,
        result_summary: dict | None = None,
        error: dict | None = None,
        latency_ms: int | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> AgentRunStep:
        step = AgentRunStep(
            run_id=run_id,
            step_index=step_index,
            kind=kind,
            status=status,
            tool_name=tool_name,
            tool_call_id=tool_call_id,
            arguments=redact_json(arguments) if arguments is not None else None,
            result_summary=(
                redact_json(result_summary) if result_summary is not None else None
            ),
            error=redact_json(error) if error is not None else None,
            latency_ms=latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
        self.session.add(step)
        await self.session.flush()
        return step

    async def get_by_run(self, run_id: UUID) -> list[AgentRunStep]:
        result = await self.session.execute(
            select(AgentRunStep)
            .where(AgentRunStep.run_id == run_id)
            .order_by(AgentRunStep.step_index.asc())
        )
        return list(result.scalars().all())

    async def get_by_run_and_index(
        self, run_id: UUID, step_index: int
    ) -> AgentRunStep | None:
        result = await self.session.execute(
            select(AgentRunStep).where(
                AgentRunStep.run_id == run_id,
                AgentRunStep.step_index == step_index,
            )
        )
        return result.scalar_one_or_none()
