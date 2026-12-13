from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models import AgentRun
from app.repositories import AgentRunRepository, ShoppingSessionRepository
from app.schemas.agent import AgentRunCreate


class AgentRunService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = AgentRunRepository(session)
        self.sessions = ShoppingSessionRepository(session)

    async def get_agent_run(self, run_id: UUID) -> AgentRun:
        run = await self.repository.get_by_id(run_id)

        if run is None:
            raise NotFoundError("Agent run not found")

        return run

    async def get_session_runs(self, session_id: UUID) -> list:
        if await self.sessions.get_by_id(session_id) is None:
            raise NotFoundError("Shopping session not found")

        return await self.repository.get_by_session(session_id)

    async def create_agent_run(self, run_data: AgentRunCreate) -> AgentRun:
        try:
            if (
                run_data.session_id is not None
                and await self.sessions.get_by_id(run_data.session_id) is None
            ):
                raise NotFoundError("Shopping session not found")

            run = await self.repository.create(run_data)
            await self.session.commit()
            await self.session.refresh(run)
            return run
        except Exception:
            await self.session.rollback()
            raise

    async def update_execution(
        self,
        run_id: UUID,
        status: str,
        output_data: dict | None = None,
        error_message: str | None = None,
        model_name: str | None = None,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        started_at: datetime | None = None,
        finished_at: datetime | None = None,
    ) -> AgentRun:
        try:
            run = await self.get_agent_run(run_id)

            updated = await self.repository.update_execution(
                run=run,
                status=status,
                output_data=output_data,
                error_message=error_message,
                model_name=model_name,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                started_at=started_at,
                finished_at=finished_at,
            )
            await self.session.commit()
            await self.session.refresh(updated)
            return updated
        except Exception:
            await self.session.rollback()
            raise

    async def delete_agent_run(self, run_id: UUID) -> None:
        try:
            run = await self.get_agent_run(run_id)
            await self.repository.delete(run)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
