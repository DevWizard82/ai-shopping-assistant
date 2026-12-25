"""Agent run lifecycle states and allowed transitions."""

from __future__ import annotations

from enum import StrEnum


class AgentRunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


ALLOWED_TRANSITIONS: dict[AgentRunStatus, frozenset[AgentRunStatus]] = {
    AgentRunStatus.PENDING: frozenset(
        {AgentRunStatus.RUNNING, AgentRunStatus.CANCELLED}
    ),
    AgentRunStatus.RUNNING: frozenset(
        {
            AgentRunStatus.COMPLETED,
            AgentRunStatus.FAILED,
            AgentRunStatus.CANCELLED,
        }
    ),
    AgentRunStatus.COMPLETED: frozenset(),
    AgentRunStatus.FAILED: frozenset(),
    AgentRunStatus.CANCELLED: frozenset(),
}

ALL_STATUSES = tuple(status.value for status in AgentRunStatus)


def can_transition(current: str, target: str) -> bool:
    try:
        source = AgentRunStatus(current)
        destination = AgentRunStatus(target)
    except ValueError:
        return False
    return destination in ALLOWED_TRANSITIONS[source]
