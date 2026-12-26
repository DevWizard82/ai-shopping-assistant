"""Cache abstraction with a Redis backend and a no-op fallback.

Cache failures are best-effort: every Redis operation is caught and treated as
a cache miss/no-op so the application keeps serving from PostgreSQL.
"""

from __future__ import annotations

import json
import logging
import math
import threading
import time as time_module
from collections.abc import Callable
from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from typing import Any, Protocol
from uuid import UUID

from pydantic import BaseModel
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.cache.keys import MAX_KEY_LENGTH

logger = logging.getLogger(__name__)

SCAN_BATCH_SIZE = 100

CACHE_ERRORS = (RedisError, OSError, TimeoutError)


class CacheService(Protocol):
    """Minimal async cache contract used by the application."""

    async def get(self, key: str) -> Any | None: ...

    async def set(self, key: str, value: Any, ttl: int | None = None) -> None: ...

    async def delete(self, *keys: str) -> None: ...

    async def delete_prefix(self, prefix: str) -> int: ...

    async def increment_rate_limit(
        self,
        key: str,
        *,
        window_seconds: int,
    ) -> tuple[int, int]: ...


_RATE_LIMIT_LUA = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
    redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
end
local ttl = redis.call('TTL', KEYS[1])
if ttl < 0 then
    redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
    ttl = tonumber(ARGV[1])
end
return {current, ttl}
"""


class _MemoryRateLimiter:
    """Thread-safe bounded in-memory fixed-window rate limiter."""

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time_module.monotonic,
        max_entries: int = 10_000,
    ) -> None:
        self._clock = clock
        self._max_entries = max_entries
        self._lock = threading.Lock()
        self._windows: dict[str, tuple[int, float]] = {}

    def increment(self, key: str, *, window_seconds: int) -> tuple[int, int]:
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        now = self._clock()
        with self._lock:
            entry = self._windows.get(key)
            if entry is not None and entry[1] > now:
                count = entry[0] + 1
                expires_at = entry[1]
            else:
                if len(self._windows) >= self._max_entries:
                    expired = [
                        k for k, (_, exp) in self._windows.items() if exp <= now
                    ]
                    for k in expired:
                        del self._windows[k]
                    if len(self._windows) >= self._max_entries:
                        oldest = min(
                            self._windows,
                            key=lambda k: self._windows[k][1],
                        )
                        del self._windows[oldest]
                count = 1
                expires_at = now + window_seconds
            self._windows[key] = (count, expires_at)
            retry_after = max(1, math.ceil(expires_at - now))
            return count, retry_after


class NullCache:
    """No-op cache used when Redis is disabled or unavailable."""

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time_module.monotonic,
    ) -> None:
        self._rate_limiter = _MemoryRateLimiter(clock=clock)

    async def get(self, key: str) -> Any | None:
        return None

    async def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        return None

    async def delete(self, *keys: str) -> None:
        return None

    async def delete_prefix(self, prefix: str) -> int:
        return 0

    async def increment_rate_limit(
        self,
        key: str,
        *,
        window_seconds: int,
    ) -> tuple[int, int]:
        return self._rate_limiter.increment(key, window_seconds=window_seconds)


class RedisCache:
    """JSON cache on top of an async Redis client.

    Keys are always namespaced under ``prefix``. A missing, unreadable or
    corrupted entry is reported as a miss; ``None`` values are not cached.
    """

    def __init__(
        self,
        client: Redis,
        *,
        prefix: str = "aisa",
        default_ttl: int = 300,
        clock: Callable[[], float] = time_module.monotonic,
    ) -> None:
        prefix = prefix.strip(":")
        if not prefix:
            raise ValueError("cache prefix must not be empty")
        if default_ttl <= 0:
            raise ValueError("default_ttl must be positive")

        self._client = client
        self._prefix = prefix
        self._default_ttl = default_ttl
        self._fallback_limiter = _MemoryRateLimiter(clock=clock)

    @property
    def prefix(self) -> str:
        return self._prefix

    def _key(self, key: str) -> str:
        key = key.strip(":")
        if not key:
            raise ValueError("cache key must not be empty")

        full_key = f"{self._prefix}:{key}"
        if len(full_key) > MAX_KEY_LENGTH:
            raise ValueError(f"cache key exceeds {MAX_KEY_LENGTH} characters")
        return full_key

    def _pattern(self, prefix: str) -> str:
        prefix = prefix.strip("*").strip(":")
        if not prefix:
            raise ValueError("cache prefix must not be empty")
        return f"{self._prefix}:{prefix}:*"

    async def get(self, key: str) -> Any | None:
        full_key = self._key(key)
        try:
            raw = await self._client.get(full_key)
        except CACHE_ERRORS as exc:
            self._log_failure("get", exc)
            return None

        if raw is None:
            return None

        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            logger.warning("Discarding corrupted cache entry (key=%s)", full_key)
            await self.delete(key)
            return None

    async def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        if ttl is not None and ttl <= 0:
            raise ValueError("ttl must be positive")

        full_key = self._key(key)
        try:
            payload = json.dumps(value, default=_json_default)
        except (TypeError, ValueError) as exc:
            logger.warning(
                "Skipping cache set for unserializable value (%s)",
                type(exc).__name__,
            )
            return

        try:
            await self._client.set(full_key, payload, ex=ttl or self._default_ttl)
        except CACHE_ERRORS as exc:
            self._log_failure("set", exc)

    async def delete(self, *keys: str) -> None:
        if not keys:
            return

        full_keys = [self._key(key) for key in keys]
        try:
            await self._client.delete(*full_keys)
        except CACHE_ERRORS as exc:
            self._log_failure("delete", exc)

    async def delete_prefix(self, prefix: str) -> int:
        """Delete every key under ``prefix`` using SCAN + UNLINK.

        ``prefix`` is a logical namespace without a trailing colon or wildcard,
        e.g. ``"v1:products:list"``.
        """
        pattern = self._pattern(prefix)
        deleted = 0
        batch: list[str] = []

        try:
            async for key in self._client.scan_iter(
                match=pattern,
                count=SCAN_BATCH_SIZE,
            ):
                batch.append(key)
                if len(batch) >= SCAN_BATCH_SIZE:
                    deleted += await self._client.unlink(*batch)
                    batch.clear()

            if batch:
                deleted += await self._client.unlink(*batch)
        except CACHE_ERRORS as exc:
            self._log_failure("delete_prefix", exc)

        return deleted

    async def increment_rate_limit(
        self,
        key: str,
        *,
        window_seconds: int,
    ) -> tuple[int, int]:
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        full_key = self._key(key)
        try:
            result = await self._client.eval(
                _RATE_LIMIT_LUA,
                1,
                full_key,
                str(window_seconds),
            )
            count = int(result[0])
            ttl = max(1, int(result[1]))
            return count, ttl
        except CACHE_ERRORS as exc:
            self._log_failure("increment_rate_limit", exc)
            return self._fallback_limiter.increment(
                full_key,
                window_seconds=window_seconds,
            )

    @staticmethod
    def _log_failure(operation: str, exc: Exception) -> None:
        # Never log the connection URL or credentials.
        logger.warning(
            "Redis cache %s failed (%s); continuing without cache",
            operation,
            type(exc).__name__,
        )


def _json_default(value: Any) -> Any:
    """Serialize Pydantic JSON-compatible extras (UUID, datetime, Decimal, ...)."""
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (set, frozenset)):
        return list(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


__all__ = [
    "SCAN_BATCH_SIZE",
    "CacheService",
    "NullCache",
    "RedisCache",
]
