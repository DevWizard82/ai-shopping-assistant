import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from redis.exceptions import RedisError

from app.api.dependencies import get_cache
from app.cache.keys import (
    PRODUCT_ITEM_TTL_SECONDS,
    PRODUCT_LIST_PREFIX,
    PRODUCT_LIST_TTL_SECONDS,
    product_item,
    product_list,
)
from app.cache.service import NullCache, RedisCache
from app.core.exceptions import NotFoundError
from app.main import app
from app.models import Product
from app.schemas.product import ProductCreate, ProductRead, ProductUpdate
from app.services import ProductService

PRODUCT_ID = uuid.UUID("12345678-1234-5678-1234-567812345678")


class FakeCache(NullCache):
    """In-memory cache that records operations."""

    def __init__(self):
        self.values = {}
        self.sets = []
        self.deleted = []
        self.deleted_prefixes = []

    async def get(self, key):
        return self.values.get(key)

    async def set(self, key, value, ttl=None):
        self.sets.append((key, value, ttl))
        self.values[key] = value

    async def delete(self, *keys):
        self.deleted.extend(keys)
        for key in keys:
            self.values.pop(key, None)

    async def delete_prefix(self, prefix):
        self.deleted_prefixes.append(prefix)
        removed = 0
        for key in list(self.values):
            if key.startswith(prefix):
                del self.values[key]
                removed += 1
        return removed


class BrokenRedis:
    """Async Redis stand-in whose every operation fails."""

    async def get(self, *args, **kwargs):
        raise RedisError("down")

    async def set(self, *args, **kwargs):
        raise RedisError("down")

    async def delete(self, *args, **kwargs):
        raise RedisError("down")

    async def unlink(self, *args, **kwargs):
        raise RedisError("down")

    async def scan_iter(self, *args, **kwargs):
        raise RedisError("down")
        yield  # pragma: no cover - makes this an async generator


def make_product(**overrides):
    values = {
        "id": PRODUCT_ID,
        "name": "Kettle",
        "brand": "Acme",
        "category": "kitchen",
        "attributes": {"color": "black"},
        "created_at": datetime.now(UTC),
        "updated_at": datetime.now(UTC),
    }
    values.update(overrides)
    return Product(**values)


def make_service(cache, repository=None, session=None):
    service = ProductService(session or MagicMock(), cache)
    service.repository = repository or MagicMock()
    return service


def make_write_session():
    session = MagicMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.refresh = AsyncMock()
    return session


async def test_detail_miss_then_hit_queries_repository_once():
    product = make_product()
    repository = MagicMock()
    repository.get_by_id = AsyncMock(return_value=product)
    cache = FakeCache()
    service = make_service(cache, repository)

    first = await service.get_product(product.id)
    second = await service.get_product(product.id)

    assert repository.get_by_id.await_count == 1
    assert isinstance(first, ProductRead)
    assert first == second
    assert cache.sets[0][0] == product_item(product.id)
    assert cache.sets[0][2] == PRODUCT_ITEM_TTL_SECONDS
    assert cache.values[product_item(product.id)] == first.model_dump(mode="json")


async def test_detail_keys_are_isolated_by_product_id():
    products = [make_product(), make_product(id=uuid.uuid4())]
    repository = MagicMock()
    repository.get_by_id = AsyncMock(side_effect=products)
    cache = FakeCache()
    service = make_service(cache, repository)

    first = await service.get_product(products[0].id)
    second = await service.get_product(products[1].id)

    assert repository.get_by_id.await_count == 2
    assert first.id != second.id
    assert set(cache.values) == {
        product_item(products[0].id),
        product_item(products[1].id),
    }


async def test_missing_product_is_not_cached():
    repository = MagicMock()
    repository.get_by_id = AsyncMock(return_value=None)
    cache = FakeCache()
    service = make_service(cache, repository)

    with pytest.raises(NotFoundError):
        await service.get_product(PRODUCT_ID)
    with pytest.raises(NotFoundError):
        await service.get_product(PRODUCT_ID)

    assert repository.get_by_id.await_count == 2
    assert cache.values == {}


async def test_list_miss_then_hit_queries_repository_once():
    products = [make_product(), make_product(id=uuid.uuid4())]
    repository = MagicMock()
    repository.get_all = AsyncMock(return_value=products)
    repository.count = AsyncMock(return_value=2)
    cache = FakeCache()
    service = make_service(cache, repository)

    first = await service.get_products(skip=0, limit=20)
    second = await service.get_products(skip=0, limit=20)

    assert repository.get_all.await_count == 1
    assert repository.count.await_count == 1
    assert first == second
    assert first["total"] == 2
    assert all(isinstance(item, ProductRead) for item in first["items"])
    assert cache.sets[0][2] == PRODUCT_LIST_TTL_SECONDS


async def test_list_keys_are_isolated_by_pagination():
    repository = MagicMock()
    repository.get_all = AsyncMock(return_value=[])
    repository.count = AsyncMock(return_value=0)
    cache = FakeCache()
    service = make_service(cache, repository)

    await service.get_products(skip=0, limit=20)
    await service.get_products(skip=20, limit=20)
    await service.get_products(skip=0, limit=10)

    assert repository.get_all.await_count == 3
    assert set(cache.values) == {
        product_list(skip=0, limit=20),
        product_list(skip=20, limit=20),
        product_list(skip=0, limit=10),
    }


async def test_create_invalidates_list_cache_after_commit():
    product = make_product()
    repository = MagicMock()
    repository.create = AsyncMock(return_value=product)
    cache = FakeCache()
    session = make_write_session()
    service = make_service(cache, repository, session)

    result = await service.create_product(ProductCreate(name="Kettle"))

    assert result is product
    session.commit.assert_awaited_once()
    assert cache.deleted_prefixes == [PRODUCT_LIST_PREFIX]
    assert cache.deleted == []


async def test_update_invalidates_item_and_list_after_commit():
    product = make_product()
    repository = MagicMock()
    repository.get_by_id = AsyncMock(return_value=product)
    repository.update = AsyncMock(return_value=product)
    cache = FakeCache()
    session = make_write_session()
    service = make_service(cache, repository, session)

    result = await service.update_product(product.id, ProductUpdate(name="New"))

    assert result is product
    assert repository.update.await_args.args[0] is product
    assert cache.deleted == [product_item(product.id)]
    assert cache.deleted_prefixes == [PRODUCT_LIST_PREFIX]


async def test_delete_invalidates_item_and_list_after_commit():
    product = make_product()
    repository = MagicMock()
    repository.get_by_id = AsyncMock(return_value=product)
    repository.delete = AsyncMock()
    cache = FakeCache()
    session = make_write_session()
    service = make_service(cache, repository, session)

    await service.delete_product(product.id)

    assert cache.deleted == [product_item(product.id)]
    assert cache.deleted_prefixes == [PRODUCT_LIST_PREFIX]


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("create_product", (ProductCreate(name="Kettle"),)),
        ("update_product", (PRODUCT_ID, ProductUpdate(name="New"))),
        ("delete_product", (PRODUCT_ID,)),
    ],
)
async def test_failed_commit_does_not_invalidate(method, args):
    product = make_product()
    repository = MagicMock()
    repository.get_by_id = AsyncMock(return_value=product)
    repository.create = AsyncMock(return_value=product)
    repository.update = AsyncMock(return_value=product)
    repository.delete = AsyncMock()
    cache = FakeCache()
    session = make_write_session()
    session.commit = AsyncMock(side_effect=RuntimeError("db down"))
    service = make_service(cache, repository, session)

    with pytest.raises(RuntimeError, match="db down"):
        await getattr(service, method)(*args)

    session.rollback.assert_awaited_once()
    assert cache.deleted == []
    assert cache.deleted_prefixes == []


async def test_redis_read_and_write_failures_fall_back_to_database():
    product = make_product()
    repository = MagicMock()
    repository.get_by_id = AsyncMock(return_value=product)
    service = ProductService(MagicMock(), RedisCache(BrokenRedis()))
    service.repository = repository

    result = await service.get_product(product.id)

    assert result.id == product.id
    assert repository.get_by_id.await_count == 1


async def test_redis_invalidation_failure_does_not_fail_write():
    product = make_product()
    repository = MagicMock()
    repository.get_by_id = AsyncMock(return_value=product)
    repository.update = AsyncMock(return_value=product)
    session = make_write_session()
    service = ProductService(session, RedisCache(BrokenRedis()))
    service.repository = repository

    result = await service.update_product(product.id, ProductUpdate(name="New"))

    assert result is product
    session.commit.assert_awaited_once()


async def test_product_api_uses_cache_dependency(client, curator_headers):
    fake = FakeCache()
    app.dependency_overrides[get_cache] = lambda: fake

    created = await client.post(
        "/api/v1/products/", json={"name": "Kettle"}, headers=curator_headers
    )
    assert created.status_code == 201

    first = await client.get("/api/v1/products/")
    second = await client.get("/api/v1/products/")

    assert first.status_code == 200
    assert first.json() == second.json()
    assert product_list(skip=0, limit=20) in fake.values
    assert set(second.json()[0]) == set(ProductRead.model_fields)


async def test_product_api_works_with_null_cache(client, curator_headers):
    created = await client.post(
        "/api/v1/products/", json={"name": "Kettle"}, headers=curator_headers
    )
    assert created.status_code == 201
    product = created.json()

    listed = await client.get("/api/v1/products/")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [product["id"]]

    detail = await client.get(f"/api/v1/products/{product['id']}")
    assert detail.status_code == 200
    assert detail.json()["name"] == "Kettle"

    updated = await client.patch(
        f"/api/v1/products/{product['id']}",
        json={"name": "New name"},
        headers=curator_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "New name"

    deleted = await client.delete(
        f"/api/v1/products/{product['id']}", headers=curator_headers
    )
    assert deleted.status_code == 204

    missing = await client.get(f"/api/v1/products/{product['id']}")
    assert missing.status_code == 404
