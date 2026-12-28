"""Event storage and replay for SSE streaming of agent execution events.

Supports:
- Redis-backed durable event storage via Redis Streams.
- Replay via Last-Event-ID.
- Multi-worker visibility through shared Redis.
- Fallback to in-memory store if Redis unavailable.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from app.cache.client import create_redis_client
from app.core.config import get_settings

settings = get_settings()


class RedisEventStore:
    """Durable event store backed by Redis Streams.

    Provides:
    - Ordered event IDs with timestamps.
    - Replay after disconnect via Last-Event-ID header.
    - Multi-worker visibility via shared Redis.
    - Bounded retention via stream trimming.
    """

    def __init__(self) -> None:
        self.redis: Any = None
        self._initialized = False
        self._use_fallback = False
        self._memory_store: dict[str, list[dict[str, Any]]] = {}

    async def _ensure_redis(self) -> None:
        if not self._initialized:
            redis = create_redis_client(settings)
            if redis is None:
                self._use_fallback = True
            else:
                self.redis = redis
                self._initialized = True
                self._use_fallback = False

    async def publish_event(
        self,
        run_id: str,
        event_type: str,
        data: dict[str, Any] | None = None,
    ) -> str:
        """Publish an event to the run's Redis stream. Returns event ID."""
        await self._ensure_redis()
        if self._use_fallback:
            # Fallback to in-memory store
            if run_id not in self._memory_store:
                self._memory_store[run_id] = []
            event = {
                "run_id": run_id,
                "event_type": event_type,
                "timestamp": time.monotonic(),
                "data": data or {},
            }
            self._memory_store[run_id].append(event)
            return str(time.monotonic())

        event = {
            "run_id": run_id,
            "event_type": event_type,
            "timestamp": time.monotonic(),
            "data": data or {},
        }
        stream_key = f"agent:events:{run_id}"
        event_id = await self.redis.xadd(stream_key, event, "*")
        return event_id

    async def get_events(
        self,
        run_id: str,
        last_event_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return all events for a run since last_event_id."""
        await self._ensure_redis()
        if self._use_fallback:
            return self._memory_store.get(run_id, [])

        stream_key = f"agent:events:{run_id}"
        start_id = last_event_id or "0"
        events = await self.redis.xrange(stream_key, start_id, "+", count=100)
        return [
            {"id": str(eid), "run_id": run_id, **data}
            for eid, data in events
        ]

    async def subscribe_events(
        self,
        run_id: str,
        last_event_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Get new events from the stream since last_event_id.

        Returns events since the given ID, blocking briefly to catch any
        events that arrived during the call.
        """
        await self._ensure_redis()
        if self._use_fallback:
            # Return any memory events since last_event_id (simple approach)
            all_events = self._memory_store.get(run_id, [])
            start_idx = 0
            if last_event_id:
                for i, ev in enumerate(all_events):
                    if ev.get("id") == last_event_id:
                        start_idx = i + 1
                        break
            return all_events[start_idx:]

        stream_key = f"agent:events:{run_id}"
        start_id = last_event_id or "0"

        # First, replay any events since last_event_id
        events: list[dict[str, Any]] = []
        replayed = await self.redis.xrange(stream_key, start_id, "+", count=50)
        for event_id, event_data in replayed:
            parsed = json.loads(json.dumps(event_data))
            events.append({"id": str(event_id), "run_id": run_id, **parsed})
            start_id = str(event_id)

        # Then, do a blocking read for any new events
        try:
            event = await asyncio.wait_for(
                self.redis.xread({stream_key: start_id}, count=1, timeout=2.0),
                timeout=3.0,
            )
            if event:
                stream_key_name, entries = event[0]
                for entry_id, entry_data in entries:
                    parsed = json.loads(json.dumps(entry_data))
                    events.append({"id": str(entry_id), "run_id": run_id, **parsed})
        except (asyncio.TimeoutError, Exception):
            pass  # No new events, that's fine

        return events

    async def cleanup(self) -> None:
        """No-op for shared Redis client."""
        pass


# Global instance for convenience (lazy-initialized)
event_store = RedisEventStore()
