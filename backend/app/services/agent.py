from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.lifecycle import AgentRunStatus, can_transition
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.models import AgentRun, ShoppingSession
from app.repositories import (
    AgentRunRepository,
    AgentRunStepRepository,
    ShoppingSessionRepository,
)
from app.schemas.agent import AgentRunCreate, AgentRunExecutionUpdate

_TERMINAL_STATUSES = frozenset(
    {
        AgentRunStatus.COMPLETED.value,
        AgentRunStatus.FAILED.value,
        AgentRunStatus.CANCELLED.value,
    }
)


class AgentConcurrencyLimitError(ConflictError):
    """Per-user concurrent agent execution limit exceeded."""


class AgentRateLimitError(BusinessRuleError):
    """Per-user agent execution rate limit exceeded."""


class AgentRunService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        clock: Callable[[], datetime] | None = None,
    ):
        self.session = session
        self.repository = AgentRunRepository(session)
        self.steps = AgentRunStepRepository(session)
        self.sessions = ShoppingSessionRepository(session)
        self.clock = clock or (lambda: datetime.now(UTC))

    async def _get_owned_session(
        self,
        session_id: UUID,
        user_id: UUID,
    ) -> ShoppingSession:
        shopping_session = await self.sessions.get_by_id(session_id)

        if shopping_session is None or shopping_session.user_id != user_id:
            raise NotFoundError("Shopping session not found")

        return shopping_session

    async def get_agent_run(self, run_id: UUID, user_id: UUID) -> AgentRun:
        run = await self.repository.get_by_id(run_id, user_id)

        if run is None:
            raise NotFoundError("Agent run not found")

        return run

    async def get_session_runs(self, session_id: UUID, user_id: UUID) -> list:
        await self._get_owned_session(session_id, user_id)
        return await self.repository.get_by_session(session_id, user_id)

    async def enforce_execution_limits(
        self,
        user_id: UUID,
        *,
        max_concurrent_runs: int | None = None,
        rate_limit_requests: int | None = None,
        rate_limit_window_seconds: int | None = None,
    ) -> None:
        if max_concurrent_runs is not None:
            running = await self.repository.count_running_for_user(user_id)
            if running >= max_concurrent_runs:
                raise AgentConcurrencyLimitError(
                    "Agent execution limit reached; try again later"
                )
        if (
            rate_limit_requests is not None
            and rate_limit_window_seconds is not None
        ):
            since = self.clock() - timedelta(seconds=rate_limit_window_seconds)
            started = await self.repository.count_started_since_for_user(
                user_id, since
            )
            if started >= rate_limit_requests:
                raise AgentRateLimitError("Agent execution rate limit exceeded")

    async def create_agent_run(
        self,
        run_data: AgentRunCreate,
        user_id: UUID,
    ) -> AgentRun:
        try:
            await self._get_owned_session(run_data.session_id, user_id)

            run = await self.repository.create(run_data)
            await self.session.commit()
            await self.session.refresh(run)
            return run
        except Exception:
            await self.session.rollback()
            raise

    async def claim_run(
        self,
        run_id: UUID,
        user_id: UUID,
        *,
        max_concurrent_runs: int | None = None,
        rate_limit_requests: int | None = None,
        rate_limit_window_seconds: int | None = None,
    ) -> AgentRun:
        """Atomically enforce optional per-user limits and claim a pending run."""
        try:
            await self.repository.lock_user_for_claim(user_id)
            existing = await self.repository.get_by_id(run_id, user_id)
            if existing is None:
                await self.session.rollback()
                raise NotFoundError("Agent run not found")
            if existing.status != AgentRunStatus.PENDING.value:
                await self.session.rollback()
                raise ConflictError(
                    "Agent run cannot be claimed from its current status"
                )

            if max_concurrent_runs is not None or (
                rate_limit_requests is not None
                and rate_limit_window_seconds is not None
            ):
                await self.enforce_execution_limits(
                    user_id,
                    max_concurrent_runs=max_concurrent_runs,
                    rate_limit_requests=rate_limit_requests,
                    rate_limit_window_seconds=rate_limit_window_seconds,
                )

            claimed = await self.repository.claim_owned(
                run_id,
                user_id,
                started_at=self.clock(),
            )
            if claimed is None:
                await self.session.rollback()
                raise ConflictError(
                    "Agent run cannot be claimed from its current status"
                )
            await self.session.commit()
            await self.session.refresh(claimed)
            return claimed
        except Exception:
            await self.session.rollback()
            raise

    async def update_execution(
        self,
        run_id: UUID,
        user_id: UUID,
        data: AgentRunExecutionUpdate,
    ) -> AgentRun:
        if not isinstance(data, AgentRunExecutionUpdate):
            raise TypeError("data must be an AgentRunExecutionUpdate")

        try:
            run = await self.get_agent_run(run_id, user_id)
            updates = data.model_dump(exclude_unset=True)
            target_status = updates.get("status")
            if target_status is not None:
                target = AgentRunStatus(target_status).value
                current = run.status
                if target == AgentRunStatus.RUNNING.value and (
                    current == AgentRunStatus.PENDING.value
                ):
                    raise BusinessRuleError(
                        "Agent run must be claimed before it can start"
                    )
                if not can_transition(current, target):
                    raise ConflictError(
                        f"Invalid agent run status transition: {current} -> {target}"
                    )
                updates["status"] = target
                if (
                    target in _TERMINAL_STATUSES
                    and "finished_at" not in updates
                ):
                    updates["finished_at"] = self.clock()
            elif "status" in updates:
                updates.pop("status")

            if not updates:
                return run

            updated = await self.repository.update_owned_if_status(
                run_id,
                user_id,
                expected_status=run.status,
                values=updates,
            )
            if updated is None:
                await self.session.rollback()
                raise ConflictError(
                    "Agent run was modified concurrently; retry the update"
                )
            await self.session.commit()
            await self.session.refresh(updated)
            return updated
        except Exception:
            await self.session.rollback()
            raise

    async def add_step(
        self,
        run_id: UUID,
        user_id: UUID,
        *,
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
    ):
        try:
            await self.get_agent_run(run_id, user_id)
            step = await self.steps.create(
                run_id=run_id,
                step_index=step_index,
                kind=kind,
                status=status,
                tool_name=tool_name,
                tool_call_id=tool_call_id,
                arguments=arguments,
                result_summary=result_summary,
                error=error,
                latency_ms=latency_ms,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
            await self.session.commit()
            await self.session.refresh(step)
            return step
        except Exception:
            await self.session.rollback()
            raise

    async def get_run_steps(self, run_id: UUID, user_id: UUID) -> list:
        await self.get_agent_run(run_id, user_id)
        return await self.steps.get_by_run(run_id)

    async def delete_agent_run(self, run_id: UUID, user_id: UUID) -> None:
        try:
            run = await self.get_agent_run(run_id, user_id)
            await self.repository.delete(run)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
