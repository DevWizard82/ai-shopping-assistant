
from fastapi import FastAPI

from app.api.routes import health
from app.core.config import settings

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="An intelligent shopping assistant for the Moroccan market.",
)

app.include_router(
    health.router,
    prefix=settings.api_v1_prefix,
    tags=["Health"],
)
