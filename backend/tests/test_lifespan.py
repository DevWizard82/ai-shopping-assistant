from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from app.cache.service import NullCache, RedisCache
from app.core.config import Settings
from app.main import app as fastapi_app
from app.main import lifespan


def make_settings(**overrides):
    values = {
        "database_url": "sqlite+aiosqlite:///:memory:",
        "jwt_secret_key": "test-secret-key-that-is-at-least-32-chars",
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
def fake_engine(monkeypatch):
    engine = MagicMock()
    engine.dispose = AsyncMock()
    monkeypatch.setattr("app.main.engine", engine)
    return engine


@pytest.fixture
def fake_redis(monkeypatch):
    client = MagicMock()
    client.ping = AsyncMock(return_value=True)
    client.aclose = AsyncMock()
    monkeypatch.setattr("app.main.create_redis_client", lambda settings: client)
    return client


async def test_startup_initializes_redis_cache(fake_engine, fake_redis):
    app = FastAPI()

    async with lifespan(app):
        assert isinstance(app.state.cache, RedisCache)
        fake_redis.ping.assert_awaited_once()
        fake_redis.aclose.assert_not_awaited()
        fake_engine.dispose.assert_not_awaited()

    fake_redis.aclose.assert_awaited_once()
    fake_engine.dispose.assert_awaited_once()


@pytest.mark.parametrize(
    "error",
    [
        RedisConnectionError("down"),
        OSError("down"),
        TimeoutError(),
    ],
    ids=["redis-error", "os-error", "timeout"],
)
async def test_unavailable_redis_falls_back_to_null_cache(
    fake_engine, monkeypatch, error
):
    client = MagicMock()
    client.ping = AsyncMock(side_effect=error)
    client.aclose = AsyncMock()
    monkeypatch.setattr("app.main.create_redis_client", lambda settings: client)
    app = FastAPI()

    async with lifespan(app):
        assert isinstance(app.state.cache, NullCache)

    client.aclose.assert_awaited_once()
    fake_engine.dispose.assert_awaited_once()


async def test_client_creation_failure_falls_back_to_null_cache(
    fake_engine, monkeypatch
):
    monkeypatch.setattr(
        "app.main.create_redis_client",
        MagicMock(side_effect=ValueError("invalid url")),
    )
    app = FastAPI()

    async with lifespan(app):
        assert isinstance(app.state.cache, NullCache)

    fake_engine.dispose.assert_awaited_once()


async def test_unconfigured_redis_uses_null_cache(fake_engine, monkeypatch):
    monkeypatch.setattr("app.main.settings", make_settings(redis_url=None))
    app = FastAPI()

    async with lifespan(app):
        assert isinstance(app.state.cache, NullCache)

    fake_engine.dispose.assert_awaited_once()


async def test_disabled_redis_uses_null_cache(fake_engine, monkeypatch):
    monkeypatch.setattr(
        "app.main.settings",
        make_settings(
            redis_url="redis://localhost:6379/0",
            cache_enabled=False,
        ),
    )
    app = FastAPI()

    async with lifespan(app):
        assert isinstance(app.state.cache, NullCache)

    fake_engine.dispose.assert_awaited_once()


async def test_engine_is_disposed_when_redis_close_fails(fake_engine, fake_redis):
    fake_redis.aclose = AsyncMock(side_effect=RuntimeError("close failed"))
    app = FastAPI()

    async with lifespan(app):
        assert isinstance(app.state.cache, RedisCache)

    fake_engine.dispose.assert_awaited_once()


async def test_redis_is_closed_when_engine_dispose_fails(fake_engine, fake_redis):
    fake_engine.dispose = AsyncMock(side_effect=RuntimeError("dispose failed"))
    app = FastAPI()

    with pytest.raises(RuntimeError, match="dispose failed"):
        async with lifespan(app):
            assert isinstance(app.state.cache, RedisCache)

    fake_redis.aclose.assert_awaited_once()


def test_application_starts_and_serves_when_redis_is_unavailable(
    fake_engine, monkeypatch
):
    client = MagicMock()
    client.ping = AsyncMock(side_effect=RedisConnectionError("down"))
    client.aclose = AsyncMock()
    monkeypatch.setattr("app.main.create_redis_client", lambda settings: client)

    with TestClient(fastapi_app) as test_client:
        assert isinstance(fastapi_app.state.cache, NullCache)
        assert test_client.get("/api/v1/health").status_code == 200

    client.aclose.assert_awaited_once()
    fake_engine.dispose.assert_awaited_once()
