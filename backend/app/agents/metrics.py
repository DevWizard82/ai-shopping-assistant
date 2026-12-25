"""Minimal in-process agent execution metrics.

Counters are process-local and reset on restart. They intentionally avoid
prompts, credentials, tool arguments and raw provider payloads.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from threading import Lock


@dataclass
class AgentMetrics:
    executions_started: int = 0
    executions_completed: int = 0
    executions_failed: int = 0
    executions_timed_out: int = 0
    provider_errors: int = 0
    tool_calls: int = 0
    tool_failures: int = 0
    total_duration_ms: int = 0
    by_status: Counter[str] = field(default_factory=Counter)

    def snapshot(self) -> dict[str, int | dict[str, int]]:
        return {
            "executions_started": self.executions_started,
            "executions_completed": self.executions_completed,
            "executions_failed": self.executions_failed,
            "executions_timed_out": self.executions_timed_out,
            "provider_errors": self.provider_errors,
            "tool_calls": self.tool_calls,
            "tool_failures": self.tool_failures,
            "total_duration_ms": self.total_duration_ms,
            "by_status": dict(self.by_status),
        }


_LOCK = Lock()
_METRICS = AgentMetrics()


def record_execution_started() -> None:
    with _LOCK:
        _METRICS.executions_started += 1


def record_execution_finished(status: str, duration_ms: int) -> None:
    with _LOCK:
        _METRICS.by_status[status] += 1
        _METRICS.total_duration_ms += max(duration_ms, 0)
        if status == "completed":
            _METRICS.executions_completed += 1
        elif status == "timed_out":
            _METRICS.executions_timed_out += 1
            _METRICS.executions_failed += 1
        else:
            _METRICS.executions_failed += 1


def record_provider_error() -> None:
    with _LOCK:
        _METRICS.provider_errors += 1


def record_tool_result(ok: bool) -> None:
    with _LOCK:
        _METRICS.tool_calls += 1
        if not ok:
            _METRICS.tool_failures += 1


def snapshot() -> dict[str, int | dict[str, int]]:
    with _LOCK:
        return _METRICS.snapshot()


def reset_for_tests() -> None:
    global _METRICS
    with _LOCK:
        _METRICS = AgentMetrics()
