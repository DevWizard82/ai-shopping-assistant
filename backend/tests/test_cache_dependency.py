from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.api.dependencies import CacheDep, get_cache
from app.cache.service import NullCache, RedisCache
from app.main import lifespan


class FakeCache(NullCache):
    """Distinct cache type used to prove an override was applied."""


def make_request(app: FastAPI) -> Request:
    return Request({"type": "http", "app": app})


async def test_get_cache_returns_exact_null_cache_instance():
    cache = NullCache()
    app = FastAPI()
    app.state.cache = cache

    resolved = await get_cache(make_request(app))

    assert resolved is cache
    assert isinstance(resolved, NullCache)
    assert await get_cache(make_request(app)) is cache


async def test_get_cache_returns_exact_redis_cache_instance():
    cache = RedisCache(MagicMock())
    app = FastAPI()
    app.state.cache = cache

    resolved = await get_cache(make_request(app))

    assert resolved is cache
    assert isinstance(resolved, RedisCache)


def test_dependency_override_is_received_by_route():
    app = FastAPI()
    app.state.cache = NullCache()

    @app.get("/cache")
    async def read_cache(cache: CacheDep):
        return {"type": type(cache).__name__}

    fake = FakeCache()
    app.dependency_overrides[get_cache] = lambda: fake

    with TestClient(app) as client:
        response = client.get("/cache")

    assert response.status_code == 200
    assert response.json() == {"type": "FakeCache"}


def test_cache_dependency_uses_lifespan_initialized_cache(monkeypatch):
    engine = MagicMock()
    engine.dispose = AsyncMock()
    monkeypatch.setattr("app.main.engine", engine)

    redis_client = MagicMock()
    redis_client.ping = AsyncMock(return_value=True)
    redis_client.aclose = AsyncMock()
    monkeypatch.setattr("app.main.create_redis_client", lambda settings: redis_client)

    app = FastAPI(lifespan=lifespan)

    @app.get("/cache")
    async def read_cache(cache: CacheDep):
        return {"type": type(cache).__name__}

    with TestClient(app) as client:
        response = client.get("/cache")

    assert response.status_code == 200
    assert response.json() == {"type": "RedisCache"}
    redis_client.aclose.assert_awaited_once()
    engine.dispose.assert_awaited_once()
