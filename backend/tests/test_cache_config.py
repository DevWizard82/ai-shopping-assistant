import pytest
from pydantic import ValidationError

from app.core.config import Settings

REQUIRED = {
    "database_url": "sqlite+aiosqlite:///:memory:",
    "jwt_secret_key": "test-secret-key-that-is-at-least-32-chars",
}


def test_redis_is_disabled_when_unset():
    settings = Settings(**REQUIRED, redis_url=None)

    assert settings.redis_url is None
    assert settings.cache_configured is False


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_redis_url_disables_cache(value):
    settings = Settings(**REQUIRED, redis_url=value)

    assert settings.redis_url is None
    assert settings.cache_configured is False


def test_valid_redis_url_enables_cache():
    settings = Settings(**REQUIRED, redis_url="redis://localhost:6379/0")

    assert settings.cache_configured is True


def test_cache_can_be_disabled_explicitly():
    settings = Settings(
        **REQUIRED,
        redis_url="redis://localhost:6379/0",
        cache_enabled=False,
    )

    assert settings.cache_configured is False


def test_unsupported_redis_url_scheme_is_rejected():
    with pytest.raises(ValidationError):
        Settings(**REQUIRED, redis_url="http://localhost:6379")


@pytest.mark.parametrize(
    "overrides",
    [
        {"cache_default_ttl_seconds": 0},
        {"cache_socket_timeout_seconds": 0},
        {"cache_socket_connect_timeout_seconds": -1},
        {"cache_key_prefix": "bad prefix"},
        {"cache_key_prefix": ""},
    ],
)
def test_invalid_cache_settings_are_rejected(overrides):
    with pytest.raises(ValidationError):
        Settings(**REQUIRED, **overrides)
