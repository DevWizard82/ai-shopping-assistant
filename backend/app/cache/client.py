"""Async Redis client factory for the optional cache."""

from __future__ import annotations

from redis.asyncio import Redis

from app.core.config import Settings

DEFAULT_HEALTH_CHECK_INTERVAL = 30


def create_redis_client(settings: Settings) -> Redis | None:
    """Build a lazy async Redis client from settings, or ``None`` if disabled.

    Redis is optional: an unset/blank ``REDIS_URL`` or ``CACHE_ENABLED=false``
    yields ``None`` so callers can fall back to
    :class:`~app.cache.service.NullCache`. The client connects lazily; callers
    should ``ping()`` with a timeout at startup and close it with
    ``await client.aclose()`` on shutdown.
    """
    url = settings.redis_url
    if not settings.cache_enabled or not url:
        return None

    return Redis.from_url(
        url,
        decode_responses=True,
        socket_timeout=settings.cache_socket_timeout_seconds,
        socket_connect_timeout=settings.cache_socket_connect_timeout_seconds,
        health_check_interval=DEFAULT_HEALTH_CHECK_INTERVAL,
    )


__all__ = ["DEFAULT_HEALTH_CHECK_INTERVAL", "create_redis_client"]
