"""Event storage and replay for SSE streaming of agent execution events.

Supports:
- Redis-backed durable event storage via Redis Streams.
- Replay via Last-Event-ID.
- Multi-worker visibility through shared Redis.
- Fallback to in-memory store if Redis is unavailable.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any
from uuid import UUID

from app.cache.client import create_redis_client
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_background_tasks: set[asyncio.Task[Any]] = set()
_TERMINAL_EVENTS = frozenset({"execution_completed", "execution_failed"})


class RedisEventStore:
    """Durable event store backed by Redis Streams with in-memory fallback."""

    def __init__(self) -> None:
        self.redis: Any = None
        self._initialized = False
        self._use_fallback = False
        self._memory_store: dict[str, list[dict[str, Any]]] = {}

    async def _ensure_redis(self) -> None:
        if self._initialized:
            return
        try:
            redis = create_redis_client(settings)
            if redis is None:
                self._use_fallback = True
            else:
                await asyncio.wait_for(redis.ping(), timeout=1.0)
                self.redis = redis
                self._use_fallback = False
        except Exception:
            self.redis = None
            self._use_fallback = True
        finally:
            self._initialized = True

    def _append_memory(
        self,
        run_id: str,
        event_type: str,
        data: dict[str, Any] | None = None,
    ) -> str:
        events = self._memory_store.setdefault(run_id, [])
        event_id = f"{int(time.time() * 1000)}-{len(events)}"
        events.append(
            {
                "id": event_id,
                "run_id": run_id,
                "event_type": event_type,
                "timestamp": time.time(),
                "data": data or {},
            }
        )
        return event_id

    async def publish_event(
        self,
        run_id: str,
        event_type: str,
        data: dict[str, Any] | None = None,
    ) -> str:
        """Publish an event to the run's Redis stream. Returns event ID."""
        await self._ensure_redis()
        if self._use_fallback or self.redis is None:
            return self._append_memory(run_id, event_type, data)

        stream_key = f"agent:events:{run_id}"
        fields = {
            "run_id": run_id,
            "event_type": event_type,
            "timestamp": str(time.time()),
            "data": json.dumps(data or {}, default=str),
        }
        try:
            event_id = await self.redis.xadd(
                stream_key,
                fields,
                id="*",
                maxlen=500,
                approximate=True,
            )
            await self.redis.expire(stream_key, 3600)
            return str(event_id)
        except Exception as exc:
            logger.warning(
                "Redis event publish failed (%s); using in-memory fallback",
                type(exc).__name__,
            )
            self._use_fallback = True
            return self._append_memory(run_id, event_type, data)

    @staticmethod
    def _decode_stream_entry(
        run_id: str,
        event_id: Any,
        raw: dict[str, Any],
    ) -> dict[str, Any]:
        raw_data = raw.get("data", "{}")
        if isinstance(raw_data, str):
            try:
                parsed_data = json.loads(raw_data)
            except ValueError:
                parsed_data = {}
        elif isinstance(raw_data, dict):
            parsed_data = raw_data
        else:
            parsed_data = {}

        return {
            "id": str(event_id),
            "run_id": run_id,
            "event_type": str(raw.get("event_type", "message")),
            "timestamp": raw.get("timestamp"),
            "data": parsed_data,
        }

    async def get_events(
        self,
        run_id: str,
        last_event_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return all events for a run since last_event_id."""
        await self._ensure_redis()
        if self._use_fallback or self.redis is None:
            all_events = self._memory_store.get(run_id, [])
            if not last_event_id:
                return list(all_events)
            for idx, ev in enumerate(all_events):
                if ev.get("id") == last_event_id:
                    return list(all_events[idx + 1 :])
            return list(all_events)

        stream_key = f"agent:events:{run_id}"
        start_id = f"({last_event_id}" if last_event_id else "-"
        try:
            entries = await self.redis.xrange(stream_key, start_id, "+", count=100)
            return [
                self._decode_stream_entry(run_id, eid, data)
                for eid, data in entries
            ]
        except Exception:
            return []

    async def subscribe_events(
        self,
        run_id: str,
        last_event_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Get new events from the stream since last_event_id."""
        await self._ensure_redis()
        if self._use_fallback or self.redis is None:
            events = await self.get_events(run_id, last_event_id)
            if not events:
                await asyncio.sleep(0.25)
                events = await self.get_events(run_id, last_event_id)
            return events

        stream_key = f"agent:events:{run_id}"
        events = await self.get_events(run_id, last_event_id)
        if events:
            return events

        start_id = last_event_id or "0-0"
        try:
            response = await asyncio.wait_for(
                self.redis.xread({stream_key: start_id}, count=50, block=1500),
                timeout=2.5,
            )
            if response:
                _, entries = response[0]
                return [
                    self._decode_stream_entry(run_id, eid, data)
                    for eid, data in entries
                ]
        except (TimeoutError, asyncio.TimeoutError):
            return []
        except Exception:
            return []

        return []

    async def cleanup(self) -> None:
        """Close owned Redis client if initialized."""
        if self.redis is not None:
            try:
                await self.redis.aclose()
            except Exception:
                pass
            self.redis = None
        self._initialized = False


event_store = RedisEventStore()


def emit_event(
    run_id: UUID | str,
    event_type: str,
    data: dict[str, Any] | None = None,
) -> None:
    """Best-effort non-blocking event emission for agent execution."""
    run_id_str = str(run_id)
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        event_store._append_memory(run_id_str, event_type, data)
        return

    task = loop.create_task(event_store.publish_event(run_id_str, event_type, data))
    _background_tasks.add(task)

    def _on_done(done_task: asyncio.Task[Any]) -> None:
        _background_tasks.discard(done_task)
        if not done_task.cancelled() and done_task.exception() is not None:
            logger.debug(
                "Background emit_event failed (%s)",
                type(done_task.exception()).__name__,
            )

    task.add_done_callback(_on_done)


__all__ = ["RedisEventStore", "emit_event", "event_store", "_TERMINAL_EVENTS"]
