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

CACHE_STARTUP_TIMEOUT_SECONDS = 2.0


@asynccontextmanager
async def lifespan(app: FastAPI):
    redis: Redis | None = None
    try:
        redis = create_redis_client(settings)
    except Exception as exc:
        logger.warning(
            "Redis client creation failed (%s); falling back to NullCache",
            type(exc).__name__,
        )
        redis = None

    if redis is not None:
        try:
            await asyncio.wait_for(
                redis.ping(),
                timeout=CACHE_STARTUP_TIMEOUT_SECONDS,
            )
            app.state.cache = RedisCache(
                client=redis,
                prefix=settings.cache_key_prefix,
                default_ttl=settings.cache_default_ttl_seconds,
            )
        except (RedisError, OSError, TimeoutError, asyncio.TimeoutError) as exc:
            logger.warning(
                "Redis unavailable at startup (%s); falling back to NullCache",
                type(exc).__name__,
            )
            try:
                await redis.aclose()
            except Exception as close_exc:
                logger.warning(
                    "Failed to close unreachable Redis client (%s)",
                    type(close_exc).__name__,
                )
            redis = None
            app.state.cache = NullCache()
    else:
        app.state.cache = NullCache()

    try:
        yield
    finally:
        if redis is not None:
            try:
                await redis.aclose()
            except Exception as exc:
                logger.warning(
                    "Failed to close Redis client during shutdown (%s)",
                    type(exc).__name__,
                )
        await engine.dispose()


app = FastAPI(
    title="AI Shopping Assistant",
    version="0.1.0",
    lifespan=lifespan,
)

cors_origins = list(
    dict.fromkeys(
        [
            settings.frontend_url.rstrip("/"),
            "http://localhost:8081",
            "http://127.0.0.1:8081",
            "http://localhost:19006",
            "http://localhost:3000",
        ]
    )
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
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
