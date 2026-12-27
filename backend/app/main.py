import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.api.exception_handlers import register_exception_handlers
from app.api.routes import (
    agent,
    auth,
    health,
    landed_cost,
    listings,
    matching,
    notifications,
    normalization,
    price_history,
    products,
    retailer_integration,
    retailers,
    search_result,
    shipping,
    shopping,
    users,
    wishlist,
)
from app.cache.client import create_redis_client
from app.cache.service import CacheService, NullCache, RedisCache
from app.core.config import settings
from app.db.session import engine

logger = logging.getLogger(__name__)

# Outer bound for the startup PING; socket timeouts (1 s by default) apply per op.
CACHE_STARTUP_TIMEOUT_SECONDS = 2.0


async def _close_redis(client: Redis) -> None:
    try:
        await client.aclose()
    except Exception as exc:  # noqa: BLE001 - cleanup must not block engine disposal
        logger.warning("Redis client close failed (%s)", type(exc).__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    cache: CacheService = NullCache()
    redis_client = None

    try:
        redis_client = create_redis_client(settings)
    except (RedisError, OSError, ValueError) as exc:
        logger.warning("Redis client creation failed (%s)", type(exc).__name__)

    if redis_client is not None:
        try:
            await asyncio.wait_for(
                redis_client.ping(),
                timeout=CACHE_STARTUP_TIMEOUT_SECONDS,
            )
        except (RedisError, OSError, TimeoutError) as exc:
            logger.warning("Redis unavailable (%s)", type(exc).__name__)
            await _close_redis(redis_client)
            redis_client = None
        else:
            cache = RedisCache(
                redis_client,
                prefix=settings.cache_key_prefix,
                default_ttl=settings.cache_default_ttl_seconds,
            )
            logger.info("Redis cache enabled (prefix=%s)", settings.cache_key_prefix)

    if redis_client is None:
        logger.info("Redis cache not active; using NullCache")

    app.state.cache = cache

    try:
        yield
    finally:
        if redis_client is not None:
            await _close_redis(redis_client)
        await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="An intelligent shopping assistant for the Moroccan market.",
    lifespan=lifespan,
)

if settings.environment == "development":
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:8081",
            "http://127.0.0.1:8081",
            "http://localhost:19006",
            "http://127.0.0.1:19006",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

register_exception_handlers(app)

prefix = settings.api_v1_prefix

app.include_router(health.router, prefix=prefix, tags=["Health"])
app.include_router(auth.router, prefix=f"{prefix}/auth", tags=["Authentication"])
app.include_router(products.router, prefix=f"{prefix}/products", tags=["Products"])
app.include_router(
    normalization.router,
    prefix=f"{prefix}/products",
    tags=["Normalization"],
)
app.include_router(
    matching.router,
    prefix=f"{prefix}/matching",
    tags=["Matching"],
)
app.include_router(retailers.router, prefix=f"{prefix}/retailers", tags=["Retailers"])
app.include_router(
    retailer_integration.router,
    prefix=f"{prefix}/retailers",
    tags=["Retailer Integration"],
)
app.include_router(
    landed_cost.router,
    prefix=f"{prefix}/landed-cost",
    tags=["Landed Cost"],
)
app.include_router(listings.router, prefix=f"{prefix}/listings", tags=["Listings"])
app.include_router(users.router, prefix=f"{prefix}/users", tags=["Users"])
app.include_router(
    shopping.router, prefix=f"{prefix}/shopping-sessions", tags=["Shopping Sessions"]
)
app.include_router(wishlist.router, prefix=f"{prefix}/wishlist", tags=["Wishlist"])
app.include_router(
    notifications.router,
    prefix=f"{prefix}/notifications",
    tags=["Notifications"],
)
app.include_router(
    shipping.router, prefix=f"{prefix}/shipping-profiles", tags=["Shipping Profiles"]
)
app.include_router(
    price_history.router, prefix=f"{prefix}/price-history", tags=["Price History"]
)
app.include_router(
    search_result.router, prefix=f"{prefix}/search-results", tags=["Search Results"]
)
app.include_router(agent.router, prefix=f"{prefix}/agent-runs", tags=["Agent Runs"])
