from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AgentRun, ShoppingSession
from app.schemas.agent import AgentRunCreate


class AgentRunRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, run_id: UUID, user_id: UUID) -> AgentRun | None:
        result = await self.session.execute(
            select(AgentRun)
            .join(ShoppingSession, AgentRun.session_id == ShoppingSession.id)
            .where(
                AgentRun.id == run_id,
                ShoppingSession.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_session(
        self,
        session_id: UUID,
        user_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[AgentRun]:
        result = await self.session.execute(
            select(AgentRun)
            .join(ShoppingSession, AgentRun.session_id == ShoppingSession.id)
            .where(
                AgentRun.session_id == session_id,
                ShoppingSession.user_id == user_id,
            )
            .order_by(AgentRun.started_at.desc().nullslast())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def create(
        self,
        run_data: AgentRunCreate,
    ) -> AgentRun:
        run = AgentRun(**run_data.model_dump())

        self.session.add(run)
        await self.session.flush()

        return run

    async def update_execution(
        self,
        run: AgentRun,
        *,
        status: str,
        output_data: dict | None = None,
        error_message: str | None = None,
        model_name: str | None = None,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        started_at: datetime | None = None,
        finished_at: datetime | None = None,
    ) -> AgentRun:
        run.status = status
        run.output_data = output_data
        run.error_message = error_message
        run.model_name = model_name
        run.prompt_tokens = prompt_tokens
        run.completion_tokens = completion_tokens
        run.started_at = started_at
        run.finished_at = finished_at

        await self.session.flush()
        return run

    async def delete(self, run: AgentRun) -> None:
        await self.session.delete(run)
        await self.session.flush()
