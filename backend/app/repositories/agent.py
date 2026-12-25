from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AgentRun, ShoppingSession, User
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

    async def lock_user_for_claim(self, user_id: UUID) -> None:
        """Serialize concurrent run claims per user at the database row level.

        In PostgreSQL, ``SELECT ... FOR UPDATE`` on the user's row prevents
        concurrent requests across worker processes from racing past per-user
        execution limits while allowing different users to proceed in parallel.
        """
        await self.session.execute(
            select(User.id).where(User.id == user_id).with_for_update()
        )

    async def claim_owned(
        self,
        run_id: UUID,
        user_id: UUID,
        *,
        started_at: datetime,
    ) -> AgentRun | None:
        """Atomically transition an owned pending run to running."""
        owned_session_ids = select(ShoppingSession.id).where(
            ShoppingSession.user_id == user_id
        )
        result = await self.session.execute(
            update(AgentRun)
            .where(
                AgentRun.id == run_id,
                AgentRun.status == "pending",
                AgentRun.session_id.in_(owned_session_ids),
            )
            .values(status="running", started_at=started_at)
            .returning(AgentRun)
            .execution_options(synchronize_session=False)
        )
        return result.scalar_one_or_none()

    async def update_owned_if_status(
        self,
        run_id: UUID,
        user_id: UUID,
        *,
        expected_status: str,
        values: dict[str, Any],
    ) -> AgentRun | None:
        """Atomically apply values only if the owned run still has expected status."""
        owned_session_ids = select(ShoppingSession.id).where(
            ShoppingSession.user_id == user_id
        )
        result = await self.session.execute(
            update(AgentRun)
            .where(
                AgentRun.id == run_id,
                AgentRun.status == expected_status,
                AgentRun.session_id.in_(owned_session_ids),
            )
            .values(**values)
            .returning(AgentRun)
            .execution_options(synchronize_session=False)
        )
        return result.scalar_one_or_none()

    async def delete(self, run: AgentRun) -> None:
        await self.session.delete(run)
        await self.session.flush()

    async def count_running_for_user(self, user_id: UUID) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(AgentRun)
            .join(ShoppingSession, AgentRun.session_id == ShoppingSession.id)
            .where(
                ShoppingSession.user_id == user_id,
                AgentRun.status == "running",
            )
        )
        return int(result.scalar_one())

    async def count_started_since_for_user(
        self, user_id: UUID, since: datetime
    ) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(AgentRun)
            .join(ShoppingSession, AgentRun.session_id == ShoppingSession.id)
            .where(
                ShoppingSession.user_id == user_id,
                AgentRun.started_at.is_not(None),
                AgentRun.started_at >= since,
            )
        )
        return int(result.scalar_one())
