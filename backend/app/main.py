import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.api.exception_handlers import register_exception_handlers
from app.api.routes.agent import router as agent_router
from app.api.routes.auth import router as auth_router
from app.api.routes.health import router as health_router
from app.api.routes.listings import router as listings_router
from app.api.routes.matching import router as matching_router
from app.api.routes.normalization import router as normalization_router
from app.api.routes.price_history import router as price_history_router
from app.api.routes.retailer_integration import router as retailer_integration_router
from app.api.routes.retailers import router as retailers_router
from app.api.routes.search_result import router as search_result_router
from app.api.routes.shipping import router as shipping_router
from app.api.routes.shopping import router as shopping_router
from app.api.routes.users import router as users_router
from app.api.routes.wishlist import router as wishlist_router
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

# Include routers
app.include_router(agent_router, prefix="/api/v1/agent-runs", tags=["agent-runs"])
app.include_router(auth_router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(health_router, prefix="/api/v1/health", tags=["health"])
app.include_router(listings_router, prefix="/api/v1/listings", tags=["listings"])
app.include_router(matching_router, prefix="/api/v1/matching", tags=["matching"])
app.include_router(normalization_router, prefix="/api/v1/normalization", tags=["normalization"])
app.include_router(price_history_router, prefix="/api/v1/price-history", tags=["price-history"])
app.include_router(retailer_integration_router, prefix="/api/v1/retailer-integration", tags=["retailer-integration"])
app.include_router(retailers_router, prefix="/api/v1/retailers", tags=["retailers"])
app.include_router(search_result_router, prefix="/api/v1/search-results", tags=["search-results"])
app.include_router(shipping_router, prefix="/api/v1/shipping", tags=["shipping"])
app.include_router(shopping_router, prefix="/api/v1/shopping", tags=["shopping"])
app.include_router(users_router, prefix="/api/v1/users", tags=["users"])
app.include_router(wishlist_router, prefix="/api/v1/wishlist", tags=["wishlist"])


register_exception_handlers(app)
