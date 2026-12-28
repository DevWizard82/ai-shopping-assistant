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


async def get_redis() -> Redis | None:
    """Get or create the shared Redis client."""
    return create_redis_client(settings)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: initialize cache with Redis if available
    redis = await get_redis()
    if redis:
        cache = RedisCache(client=redis)
    else:
        cache = NullCache()
    app.state.cache = cache
    yield
    # Shutdown: close cache
    if hasattr(app.state, "cache"):
        await app.state.cache.aclose()


app = FastAPI(
    title="AI Shopping Assistant",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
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
