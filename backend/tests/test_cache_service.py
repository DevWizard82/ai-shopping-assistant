import fnmatch
import json
import logging
import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import BaseModel
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.cache.client import DEFAULT_HEALTH_CHECK_INTERVAL, create_redis_client
from app.cache.keys import (
    LISTING_PREFIX,
    MAX_KEY_LENGTH,
    PRODUCT_PREFIX,
)
from app.cache.service import NullCache, RedisCache
from app.core.config import Settings


class FakeRedis:
    """Small async Redis stand-in covering the commands the cache uses."""

    def __init__(self, *, data=None, errors=None):
        self.data = dict(data or {})
        self.errors = errors or {}
        self.calls = []

    def _check(self, method):
        if method in self.errors:
            raise self.errors[method]

    async def get(self, key):
        self._check("get")
        self.calls.append(("get", key))
        return self.data.get(key)

    async def set(self, key, value, ex=None):
        self._check("set")
        self.calls.append(("set", key, value, ex))
        self.data[key] = value
        return True

    async def delete(self, *keys):
        self._check("delete")
        self.calls.append(("delete", keys))
        removed = 0
        for key in keys:
            if key in self.data:
                del self.data[key]
                removed += 1
        return removed

    async def scan_iter(self, match=None, count=None):
        self._check("scan_iter")
        self.calls.append(("scan_iter", match, count))
        for key in list(self.data):
            if fnmatch.fnmatch(key, match or "*"):
                yield key

    async def unlink(self, *keys):
        self._check("unlink")
        self.calls.append(("unlink", keys))
        removed = 0
        for key in keys:
            if key in self.data:
                del self.data[key]
                removed += 1
        return removed


def make_cache(fake=None, **kwargs):
    return RedisCache(fake or FakeRedis(), **kwargs)


async def test_set_and_get_json_round_trip():
    fake = FakeRedis()
    cache = make_cache(fake)
    payload = {"name": "Kettle", "price": 12.5, "available": True, "tags": ["kitchen"]}

    await cache.set("offer:1", payload)

    assert fake.data["aisa:offer:1"] == json.dumps(payload)
    assert await cache.get("offer:1") == payload


async def test_json_default_handles_pydantic_json_compatible_values():
    fake = FakeRedis()
    cache = make_cache(fake)
    offer_id = uuid.uuid4()
    seen_at = datetime(2026, 12, 15, 10, 30, tzinfo=UTC)

    await cache.set(
        "offer:2",
        {
            "id": offer_id,
            "seen_at": seen_at,
            "price": Decimal("19.99"),
            "tags": {"b", "a"},
        },
    )

    stored = json.loads(fake.data["aisa:offer:2"])
    assert stored["id"] == str(offer_id)
    assert stored["seen_at"] == seen_at.isoformat()
    assert stored["price"] == "19.99"
    assert sorted(stored["tags"]) == ["a", "b"]


async def test_pydantic_model_is_stored_as_json_dict():
    class Offer(BaseModel):
        id: uuid.UUID
        price: Decimal
        seen_at: datetime

    fake = FakeRedis()
    cache = make_cache(fake)
    offer = Offer(id=uuid.uuid4(), price=Decimal("5.00"), seen_at=datetime.now(UTC))

    await cache.set("offer:3", offer)

    stored = json.loads(fake.data["aisa:offer:3"])
    assert stored == offer.model_dump(mode="json")
    assert await cache.get("offer:3") == offer.model_dump(mode="json")


async def test_default_ttl_and_per_operation_override():
    fake = FakeRedis()
    cache = make_cache(fake, default_ttl=120)

    await cache.set("a", 1)
    await cache.set("b", 2, ttl=7)

    sets = [call for call in fake.calls if call[0] == "set"]
    assert sets[0] == ("set", "aisa:a", "1", 120)
    assert sets[1] == ("set", "aisa:b", "2", 7)


@pytest.mark.parametrize("ttl", [0, -1])
async def test_non_positive_ttl_is_rejected(ttl):
    cache = make_cache()

    with pytest.raises(ValueError):
        await cache.set("a", 1, ttl=ttl)


async def test_cache_miss_returns_none():
    assert await make_cache().get("missing") is None


async def test_corrupted_json_is_a_miss_and_is_deleted():
    fake = FakeRedis(data={"aisa:broken": "{not valid json"})
    cache = make_cache(fake)

    assert await cache.get("broken") is None
    assert "aisa:broken" not in fake.data


async def test_unserializable_value_is_skipped(caplog):
    fake = FakeRedis()
    cache = make_cache(fake)

    with caplog.at_level(logging.WARNING, logger="app.cache.service"):
        await cache.set("bad", object())

    assert fake.data == {}
    assert not [call for call in fake.calls if call[0] == "set"]
    assert "unserializable" in caplog.text


@pytest.mark.parametrize(
    ("method", "invoke"),
    [
        ("get", lambda cache: cache.get("k")),
        ("set", lambda cache: cache.set("k", 1)),
        ("delete", lambda cache: cache.delete("k")),
        ("scan_iter", lambda cache: cache.delete_prefix("v1:products")),
        ("unlink", lambda cache: cache.delete_prefix("v1:products")),
    ],
)
async def test_redis_errors_never_propagate(method, invoke):
    fake = FakeRedis(
        data={"aisa:v1:products:list:1": "1"},
        errors={method: RedisError("boom")},
    )
    cache = make_cache(fake)

    result = await invoke(cache)

    if method == "get":
        assert result is None
    elif method == "scan_iter":
        assert result == 0


async def test_error_logs_do_not_leak_url_or_credentials(caplog):
    fake = FakeRedis(errors={"get": RedisError("redis://user:secret@host:6379/0")})
    cache = make_cache(fake)

    with caplog.at_level(logging.WARNING, logger="app.cache.service"):
        assert await cache.get("k") is None

    assert "secret" not in caplog.text
    assert "redis://" not in caplog.text
    assert "RedisError" in caplog.text


async def test_prefix_isolation_between_cache_instances():
    fake = FakeRedis()
    first = make_cache(fake, prefix="app-a")
    second = make_cache(fake, prefix="app-b")

    await first.set("k", "a")
    await second.set("k", "b")

    assert fake.data == {"app-a:k": '"a"', "app-b:k": '"b"'}
    assert await first.get("k") == "a"
    assert await second.get("k") == "b"


async def test_delete_removes_only_requested_keys():
    fake = FakeRedis()
    cache = make_cache(fake)
    await cache.set("a", 1)
    await cache.set("b", 2)

    await cache.delete("a")

    assert await cache.get("a") is None
    assert await cache.get("b") == 2


async def test_delete_prefix_uses_scan_and_unlink_only():
    fake = FakeRedis(
        data={
            f"aisa:{PRODUCT_PREFIX}:list:skip=0:limit=20": "[]",
            f"aisa:{PRODUCT_PREFIX}:item:{uuid.uuid4()}": "{}",
            f"aisa:{LISTING_PREFIX}:list:skip=0:limit=20": "[]",
        }
    )
    cache = make_cache(fake)

    deleted = await cache.delete_prefix(PRODUCT_PREFIX)

    assert deleted == 2
    assert [key for key in fake.data if key.startswith("aisa:v1:listings")] != []
    assert ("scan_iter", f"aisa:{PRODUCT_PREFIX}:*", 100) in fake.calls
    unlink_calls = [call for call in fake.calls if call[0] == "unlink"]
    assert unlink_calls
    assert all(call[0] != "delete" for call in fake.calls)


async def test_delete_prefix_batches_unlink_in_scan_batches():
    fake = FakeRedis(
        data={f"aisa:{PRODUCT_PREFIX}:list:{index}": "1" for index in range(150)}
    )
    cache = make_cache(fake)

    deleted = await cache.delete_prefix(PRODUCT_PREFIX)

    assert deleted == 150
    unlink_calls = [call for call in fake.calls if call[0] == "unlink"]
    assert [len(call[1]) for call in unlink_calls] == [100, 50]
    assert fake.data == {}


async def test_delete_prefix_leaves_other_namespaces_untouched():
    fake = FakeRedis(
        data={
            f"aisa:{PRODUCT_PREFIX}:list:1": "1",
            f"aisa:{LISTING_PREFIX}:search:q=abc": "[]",
        }
    )
    cache = make_cache(fake)

    assert await cache.delete_prefix(PRODUCT_PREFIX) == 1
    assert f"aisa:{LISTING_PREFIX}:search:q=abc" in fake.data


async def test_keys_are_bounded_and_must_not_be_empty():
    cache = make_cache()

    with pytest.raises(ValueError):
        await cache.get("")
    with pytest.raises(ValueError):
        await cache.set("x" * MAX_KEY_LENGTH, 1)


@pytest.mark.parametrize("prefix", ["", "*", ":"])
async def test_delete_prefix_rejects_empty_prefix(prefix):
    with pytest.raises(ValueError):
        await make_cache().delete_prefix(prefix)


async def test_null_cache_is_a_no_op():
    cache = NullCache()

    await cache.set("k", {"a": 1}, ttl=5)

    assert await cache.get("k") is None
    await cache.delete("k")
    assert await cache.delete_prefix("v1:products") == 0


def make_settings(**overrides):
    values = {
        "database_url": "sqlite+aiosqlite:///:memory:",
        "jwt_secret_key": "test-secret-key-that-is-at-least-32-chars",
    }
    values.update(overrides)
    return Settings(**values)


@pytest.mark.parametrize(
    "overrides",
    [
        {"redis_url": None},
        {"redis_url": ""},
        {"redis_url": "   "},
        {"redis_url": "redis://localhost:6379/0", "cache_enabled": False},
    ],
)
def test_redis_client_is_optional(overrides):
    assert create_redis_client(make_settings(**overrides)) is None


async def test_redis_client_factory_uses_settings():
    settings = make_settings(
        redis_url="redis://localhost:6379/0",
        cache_socket_timeout_seconds=2.5,
        cache_socket_connect_timeout_seconds=3.0,
    )

    client = create_redis_client(settings)

    assert isinstance(client, Redis)
    kwargs = client.connection_pool.connection_kwargs
    assert kwargs["decode_responses"] is True
    assert kwargs["socket_timeout"] == 2.5
    assert kwargs["socket_connect_timeout"] == 3.0
    assert kwargs["health_check_interval"] == DEFAULT_HEALTH_CHECK_INTERVAL

    await client.aclose()
