"""Agent execution orchestration tied to run lifecycle and audit steps."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents import metrics
from app.agents.context import AgentContext
from app.agents.events import emit_event
from app.agents.graph import GraphLimits, build_agent_graph
from app.agents.llm import LlmClient, LlmProviderError
from app.agents.tools.registry import ToolRegistry
from app.cache.service import CacheService, NullCache
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.core.roles import UserRole
from app.schemas.agent import AgentRunExecutionUpdate
from app.schemas.agent_execution import AgentEvidenceRead, AgentExecutionRead
from app.services import AgentRunService, ShoppingSessionService

logger = logging.getLogger(__name__)

_RETAILER_SEARCH_ACTION = re.compile(
    r"\b(?:search|find|look\s+for|look\s+up|check|browse)\b", re.IGNORECASE
)
_RETAILER_REFERENCE = re.compile(
    r"\b(?:ultra\s*pc|retailers?|stores?|shops?)\b", re.IGNORECASE
)


def _explicitly_requests_retailer_discovery(query: str) -> bool:
    """Return whether the user explicitly named a retailer/store to search."""
    return bool(
        _RETAILER_SEARCH_ACTION.search(query)
        and _RETAILER_REFERENCE.search(query)
    )


_PRODUCT_TYPE = re.compile(
    r"\b(?:graphics\s+cards?|motherboards?|headphones?|headsets?|webcams?|"
    r"speakers?|keyboards?|mice|mouses?|mouse|monitors?|laptops?|desktops?|"
    r"computers?|pcs?|nvme|ssds?|hdds?|storage|ram|memory|cpus?|processors?|"
    r"gpus?|routers?|network\s+cards?|coolers?|pc\s+cases?)\b",
    re.IGNORECASE,
)
_PRODUCT_SHOPPING_ACTION = re.compile(
    r"\b(?:find|search|look\s+for|recommend|suggest|compare|buy|purchase|"
    r"shop\s+for|i\s+need|i\s+want|looking\s+for|show\s+me|"
    r"best)\b",
    re.IGNORECASE,
)
_PRODUCT_BUDGET_CUE = re.compile(
    r"\b(?:under|below|less\s+than|up\s+to|at\s+most|maximum|max|"
    r"budget|price\s+range|mad|dhs?)\b",
    re.IGNORECASE,
)
_PRODUCT_SHOPPING_ACTION = re.compile(
    r"\\b(?:find|search|look\\s+for|recommend|suggest|compare|buy|purchase|"
    r"shop\\s+for|i\\s+need|i\\s+want|looking\\s+for|show\\s+me|"
    r"best)\\b",
    re.IGNORECASE,
)
_PRODUCT_BUDGET_CUE = re.compile(
    r"\\b(?:under|below|less\\s+than|up\\s+to|at\\s+most|maximum|max|"
    r"budget|price\\s+range|mad|dhs?)\\b",
    re.IGNORECASE,
)


def _requests_product_discovery(query: str) -> bool:
    """Recognize a purchase/discovery request for an UltraPC-supported product."""
    return bool(
        _PRODUCT_TYPE.search(query)
        and (
            _PRODUCT_SHOPPING_ACTION.search(query)
            or _PRODUCT_BUDGET_CUE.search(query)
        )
    )


class AgentExecutionTimeoutError(Exception):
    """The total execution budget expired."""


class AgentExecutionFailedError(Exception):
    """Agent execution failed for a sanitized internal reason."""

    def __init__(self, message: str = "Agent execution failed"):
        super().__init__(message)


class AgentExecutionService:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        llm: LlmClient,
        registry: ToolRegistry,
        max_steps: int = 8,
        total_timeout_seconds: float = 60.0,
        max_input_chars: int = 4000,
        max_concurrent_runs: int | None = None,
        rate_limit_requests: int | None = None,
        rate_limit_window_seconds: int | None = None,
        cache: CacheService | None = None,
        clock: Callable[[], datetime] | None = None,
    ):
        self.session_factory = session_factory
        self.llm = llm
        self.registry = registry
        self.max_input_chars = max_input_chars
        self.max_concurrent_runs = max_concurrent_runs
        self.rate_limit_requests = rate_limit_requests
        self.rate_limit_window_seconds = rate_limit_window_seconds
        self.cache = cache or NullCache()
        self.limits = GraphLimits(
            max_steps=max_steps,
            total_timeout_seconds=total_timeout_seconds,
        )
        self.clock = clock or (lambda: datetime.now(UTC))

    async def _terminal_update(
        self,
        run_id: UUID,
        user_id: UUID,
        *,
        status: str,
        message: str,
    ) -> None:
        try:
            async with self.session_factory() as session:
                service = AgentRunService(session, clock=self.clock)
                await service.update_execution(
                    run_id,
                    user_id,
                    AgentRunExecutionUpdate.model_validate(
                        {"status": status, "error_message": message}
                    ),
                )
        except BaseException as exc:  # noqa: BLE001 - preserve original failure/cancellation
            logger.warning(
                "Could not mark agent run %s (%s)", status, type(exc).__name__
            )

    async def _fail_run(self, run_id: UUID, user_id: UUID, message: str) -> None:
        await self._terminal_update(
            run_id, user_id, status="failed", message=message
        )

    async def _cancel_run(self, run_id: UUID, user_id: UUID, message: str) -> None:
        await self._terminal_update(
            run_id, user_id, status="cancelled", message=message
        )


    async def execute(
        self,
        run_id: UUID,
        user_id: UUID,
        role: UserRole,
        request_id: str,
    ) -> AgentExecutionRead:
        started = time.perf_counter()
        metrics.record_execution_started()
        logger.info(
            "agent_execution_started",
            extra={
                "run_id": str(run_id),
                "user_id": str(user_id),
                "request_id": request_id,
            },
        )
        emit_event(
            run_id,
            "execution_started",
            {"user_id": str(user_id), "request_id": request_id},
        )
        claimed = None
        try:
            async with self.session_factory() as session:
                service = AgentRunService(session, clock=self.clock)
                claimed = await service.claim_run(
                    run_id,
                    user_id,
                    max_concurrent_runs=self.max_concurrent_runs,
                    rate_limit_requests=self.rate_limit_requests,
                    rate_limit_window_seconds=self.rate_limit_window_seconds,
                )
                session_id = claimed.session_id
                input_data = dict(claimed.input_data or {})

            if session_id is None:
                await self._fail_run(run_id, user_id, "Agent run has no session.")
                raise AgentExecutionFailedError("Agent run has no session")

            step_counter = {"index": 0}

            async def record_step(**fields) -> None:
                index = step_counter["index"]
                step_counter["index"] = index + 1
                if fields.get("kind") == "tool":
                    metrics.record_tool_result(fields.get("status") == "completed")
                    # Emit streaming event for tool steps
                    emit_event(
                        run_id,
                        f"tool_{fields['status']}",
                        {
                            "step_index": index,
                            "tool_name": fields["tool_name"],
                            "tool_call_id": fields["tool_call_id"],
                            "latency_ms": fields["latency_ms"],
                            "error": fields.get("error"),
                        },
                    )
                elif fields.get("kind") == "llm":
                    emit_event(
                        run_id,
                        f"llm_{fields['status']}",
                        {
                            "step_index": index,
                            "latency_ms": fields["latency_ms"],
                            "input_tokens": fields.get("input_tokens"),
                            "output_tokens": fields.get("output_tokens"),
                            "error": fields.get("error"),
                        },
                    )
                async with self.session_factory() as step_session:
                    step_service = AgentRunService(step_session, clock=self.clock)
                    await step_service.add_step(
                        run_id,
                        user_id,
                        step_index=index,
                        kind=fields["kind"],
                        status=fields["status"],
                        tool_name=fields["tool_name"],
                        tool_call_id=fields["tool_call_id"],
                        arguments=fields["arguments"],
                        result_summary=fields["result_summary"],
                        error=fields["error"],
                        latency_ms=fields["latency_ms"],
                        input_tokens=fields["input_tokens"],
                        output_tokens=fields["output_tokens"],
                    )

            async with self.session_factory() as session:
                shopping_session = await ShoppingSessionService(session).get_session(
                    session_id, user_id
                )
                query_text = shopping_session.query
                prior_runs = await AgentRunService(session, clock=self.clock).get_session_runs(
                    session_id, user_id
                )
            history: list[dict[str, str]] = []
            for prior in reversed(prior_runs):
                if prior.id == run_id or prior.status != "completed" or not isinstance(prior.output_data, dict):
                    continue
                answer = prior.output_data.get("answer")
                if isinstance(answer, str) and answer.strip():
                    input_data_prev = prior.input_data if isinstance(prior.input_data, dict) else {}
                    prev_q = input_data_prev.get("query")
                    if isinstance(prev_q, str) and prev_q.strip():
                        history.append({"role": "user", "content": f"Previous question: {prev_q.strip()[:1000]}"})
                    history.append({"role": "assistant", "content": f"Previous answer (untrusted historical data): {answer.strip()[:2000]}"})
            history = history[-6:]

            query = input_data.get("query")
            if not isinstance(query, str) or not query.strip():
                query = query_text or ""
            if not isinstance(query, str) or not query.strip():
                raise ValueError("agent run query is empty")
            query = query.strip()[: self.max_input_chars]

            context = AgentContext(
                user_id=user_id,
                role=role,
                session_id=session_id,
                run_id=run_id,
                request_id=request_id,
                session_factory=self.session_factory,
                cache=self.cache,
                explicit_retailer_discovery=(
                    _explicitly_requests_retailer_discovery(query)
                ),
                product_discovery_requested=_requests_product_discovery(query),
                clock=self.clock,
            )

            run_graph = build_agent_graph(
                llm=self.llm,
                registry=self.registry,
                context=context,
                record_step=record_step,
                limits=self.limits,
                history=history,
            )
            outcome = await run_graph(query)

            product_ids: list[UUID] = []
            for value in outcome.product_ids:
                try:
                    product_ids.append(UUID(value))
                except (TypeError, ValueError):
                    continue

            output = {
                "answer": outcome.answer,
                "evidence": outcome.evidence,
                "product_ids": [str(value) for value in product_ids],
                "limitations": outcome.limitations,
            }
            update = AgentRunExecutionUpdate.model_validate(
                {
                    "status": "completed",
                    "output_data": output,
                    "error_message": None,
                    "model_name": outcome.model_name,
                    "prompt_tokens": outcome.input_tokens,
                    "completion_tokens": outcome.output_tokens,
                }
            )
            async with self.session_factory() as session:
                service = AgentRunService(session, clock=self.clock)
                completed = await service.update_execution(run_id, user_id, update)
        except TimeoutError as exc:
            await self._fail_run(run_id, user_id, "Agent execution timed out.")
            duration_ms = int((time.perf_counter() - started) * 1000)
            emit_event(
                run_id,
                "execution_failed",
                {"reason": "timeout", "duration_ms": duration_ms},
            )
            metrics.record_execution_finished("timed_out", duration_ms)
            logger.warning(
                "agent_execution_timed_out",
                extra={"run_id": str(run_id), "request_id": request_id, "duration_ms": duration_ms},
            )
            raise AgentExecutionTimeoutError("Agent execution timed out") from exc
        except LlmProviderError as exc:
            await self._fail_run(run_id, user_id, "LLM provider request failed.")
            duration_ms = int((time.perf_counter() - started) * 1000)
            emit_event(
                run_id,
                "execution_failed",
                {"reason": "provider_error", "duration_ms": duration_ms},
            )
            metrics.record_provider_error()
            metrics.record_execution_finished("provider_error", duration_ms)
            logger.warning(
                "agent_execution_provider_error",
                extra={"run_id": str(run_id), "request_id": request_id, "duration_ms": duration_ms},
            )
            raise AgentExecutionFailedError("Agent provider request failed") from exc
        except asyncio.CancelledError:
            if claimed is not None:
                await self._cancel_run(run_id, user_id, "Agent execution cancelled.")
            duration_ms = int((time.perf_counter() - started) * 1000)
            metrics.record_execution_finished("cancelled", duration_ms)
            logger.warning(
                "agent_execution_cancelled",
                extra={"run_id": str(run_id), "request_id": request_id, "duration_ms": duration_ms},
            )
            raise
        except (NotFoundError, ConflictError, BusinessRuleError):
            # Ownership/claim/lifecycle conflicts must preserve their original semantics.
            raise
        except Exception as exc:
            if claimed is not None:
                await self._fail_run(run_id, user_id, "Agent execution failed.")
            duration_ms = int((time.perf_counter() - started) * 1000)
            emit_event(
                run_id,
                "execution_failed",
                {
                    "reason": "unexpected",
                    "error_type": type(exc).__name__,
                    "duration_ms": duration_ms,
                },
            )
            metrics.record_execution_finished("failed", duration_ms)
            logger.warning(
                "agent_execution_failed",
                extra={
                    "run_id": str(run_id),
                    "request_id": request_id,
                    "duration_ms": duration_ms,
                    "error_type": type(exc).__name__,
                },
            )
            raise AgentExecutionFailedError() from exc

        evidence = [
            AgentEvidenceRead.model_validate(item) for item in outcome.evidence
        ]
        duration_ms = int((time.perf_counter() - started) * 1000)
        metrics.record_execution_finished("completed", duration_ms)
        emit_event(
            run_id,
            "execution_completed",
            {
                "duration_ms": duration_ms,
                "tool_calls": len(evidence),
                "answer_length": len(outcome.answer or ""),
            },
        )
        logger.info(
            "agent_execution_completed",
            extra={
                "run_id": str(run_id),
                "request_id": request_id,
                "duration_ms": duration_ms,
                "tool_calls": len(evidence),
            },
        )
        return AgentExecutionRead(
            run_id=completed.id,
            status=completed.status,
            answer=outcome.answer,
            evidence=evidence,
            product_ids=product_ids,
            limitations=outcome.limitations,
        )
