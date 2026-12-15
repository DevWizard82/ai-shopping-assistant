"""Cache abstraction with a Redis backend and a no-op fallback.

Cache failures are best-effort: every Redis operation is caught and treated as
a cache miss/no-op so the application keeps serving from PostgreSQL.
"""

from __future__ import annotations

import json
import logging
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


class NullCache:
    """No-op cache used when Redis is disabled or unavailable."""

    async def get(self, key: str) -> Any | None:
        return None

    async def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        return None

    async def delete(self, *keys: str) -> None:
        return None

    async def delete_prefix(self, prefix: str) -> int:
        return 0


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
    ) -> None:
        prefix = prefix.strip(":")
        if not prefix:
            raise ValueError("cache prefix must not be empty")
        if default_ttl <= 0:
            raise ValueError("default_ttl must be positive")

        self._client = client
        self._prefix = prefix
        self._default_ttl = default_ttl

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
