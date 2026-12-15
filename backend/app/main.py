from fastapi import FastAPI

from app.api.exception_handlers import register_exception_handlers
from app.api.routes import (
    agent,
    auth,
    health,
    listings,
    price_history,
    products,
    retailers,
    search_result,
    shipping,
    shopping,
    users,
    wishlist,
)
from app.core.config import settings

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="An intelligent shopping assistant for the Moroccan market.",
)

register_exception_handlers(app)

prefix = settings.api_v1_prefix

app.include_router(health.router, prefix=prefix, tags=["Health"])
app.include_router(auth.router, prefix=f"{prefix}/auth", tags=["Authentication"])
app.include_router(products.router, prefix=f"{prefix}/products", tags=["Products"])
app.include_router(retailers.router, prefix=f"{prefix}/retailers", tags=["Retailers"])
app.include_router(listings.router, prefix=f"{prefix}/listings", tags=["Listings"])
app.include_router(users.router, prefix=f"{prefix}/users", tags=["Users"])
app.include_router(
    shopping.router, prefix=f"{prefix}/shopping-sessions", tags=["Shopping Sessions"]
)
app.include_router(wishlist.router, prefix=f"{prefix}/wishlist", tags=["Wishlist"])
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
