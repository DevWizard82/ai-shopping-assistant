import asyncio

from fastapi import APIRouter, Request

from app.cache.service import RedisCache

router = APIRouter()


@router.get("/health")
async def health_check(request: Request):
    cache = getattr(request.app.state, "cache", None)
    if isinstance(cache, RedisCache):
        try:
            await asyncio.wait_for(cache._client.ping(), timeout=1.0)
            cache_status = "redis"
        except Exception:
            cache_status = "redis_degraded"
    else:
        cache_status = "null"

    return {
        "status": "healthy",
        "service": "AI Shopping Assistant API",
        "cache": cache_status,
    }
