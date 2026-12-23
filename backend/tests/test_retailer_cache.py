import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.api.dependencies import get_cache
from app.cache.keys import (
    RETAILER_LIST_PREFIX,
    RETAILER_LIST_TTL_SECONDS,
    retailer_list,
)
from app.cache.service import RedisCache
from app.main import app
from app.models import Retailer
from app.schemas.retailer import RetailerCreate, RetailerRead, RetailerUpdate
from app.services import RetailerService
from tests.test_product_cache import BrokenRedis, FakeCache, make_write_session

RETAILER_ID = uuid.UUID("55555555-5555-5555-5555-555555555555")


def make_retailer(**overrides):
    values = {
        "id": RETAILER_ID,
        "name": "Shop",
        "website_url": "https://shop.example",
        "country_code": "MA",
        "is_active": True,
        "created_at": datetime.now(UTC),
        "updated_at": datetime.now(UTC),
    }
    values.update(overrides)
    return Retailer(**values)


def make_repository():
    repository = MagicMock()
    repository.get_by_id = AsyncMock(return_value=None)
    repository.get_all = AsyncMock(return_value=[])
    repository.count = AsyncMock(return_value=0)
    repository.create = AsyncMock()
    repository.update = AsyncMock()
    repository.delete = AsyncMock()
    return repository


def make_service(cache, repository=None, session=None):
    service = RetailerService(session or MagicMock(), cache)
    service.repository = repository or make_repository()
    return service


async def test_list_miss_then_hit_queries_repository_once():
    retailers = [make_retailer(), make_retailer(id=uuid.uuid4())]
    repository = make_repository()
    repository.get_all = AsyncMock(return_value=retailers)
    repository.count = AsyncMock(return_value=2)
    cache = FakeCache()
    service = make_service(cache, repository)

    first = await service.get_retailers(skip=0, limit=20, active_only=True)
    second = await service.get_retailers(skip=0, limit=20, active_only=True)

    assert repository.get_all.await_count == 1
    assert repository.count.await_count == 1
    assert first == second
    assert first["total"] == 2
    assert all(isinstance(item, RetailerRead) for item in first["items"])
    assert cache.sets[0][2] == RETAILER_LIST_TTL_SECONDS


async def test_pagination_is_isolated():
    repository = make_repository()
    cache = FakeCache()
    service = make_service(cache, repository)

    await service.get_retailers(skip=0, limit=20)
    await service.get_retailers(skip=20, limit=20)
    await service.get_retailers(skip=0, limit=10)

    assert repository.get_all.await_count == 3
    assert set(cache.values) == {
        retailer_list(skip=0, limit=20, active_only=True),
        retailer_list(skip=20, limit=20, active_only=True),
        retailer_list(skip=0, limit=10, active_only=True),
    }


async def test_active_only_filter_is_isolated():
    repository = make_repository()
    cache = FakeCache()
    service = make_service(cache, repository)

    await service.get_retailers(active_only=True)
    await service.get_retailers(active_only=False)

    assert repository.get_all.await_count == 2
    assert set(cache.values) == {
        retailer_list(active_only=True),
        retailer_list(active_only=False),
    }


async def test_envelope_and_serialization_are_preserved():
    retailer = make_retailer()
    repository = make_repository()
    repository.get_all = AsyncMock(return_value=[retailer])
    repository.count = AsyncMock(return_value=1)
    cache = FakeCache()
    service = make_service(cache, repository)

    result = await service.get_retailers(skip=5, limit=10, active_only=False)
    key = retailer_list(skip=5, limit=10, active_only=False)

    assert result["skip"] == 5
    assert result["limit"] == 10
    assert result["total"] == 1
    assert cache.values[key] == {
        "items": [result["items"][0].model_dump(mode="json")],
        "total": 1,
        "skip": 5,
        "limit": 10,
    }
    assert await service.get_retailers(skip=5, limit=10, active_only=False) == result


async def test_empty_result_is_cached():
    repository = make_repository()
    cache = FakeCache()
    service = make_service(cache, repository)

    first = await service.get_retailers()
    second = await service.get_retailers()

    assert first == {"items": [], "total": 0, "skip": 0, "limit": 20}
    assert second == first
    assert repository.get_all.await_count == 1
    assert repository.count.await_count == 1


async def test_create_invalidates_list_cache_after_commit():
    retailer = make_retailer()
    repository = make_repository()
    repository.create = AsyncMock(return_value=retailer)
    cache = FakeCache()
    session = make_write_session()
    service = make_service(cache, repository, session)

    result = await service.create_retailer(RetailerCreate(name="Shop"))

    assert result is retailer
    session.commit.assert_awaited_once()
    assert cache.deleted_prefixes == [RETAILER_LIST_PREFIX]


async def test_update_invalidates_list_cache_after_commit():
    retailer = make_retailer()
    repository = make_repository()
    repository.get_by_id = AsyncMock(return_value=retailer)
    repository.update = AsyncMock(return_value=retailer)
    cache = FakeCache()
    session = make_write_session()
    service = make_service(cache, repository, session)

    result = await service.update_retailer(retailer.id, RetailerUpdate(name="New name"))

    assert result is retailer
    assert cache.deleted_prefixes == [RETAILER_LIST_PREFIX]


async def test_delete_invalidates_list_cache_after_commit():
    retailer = make_retailer()
    repository = make_repository()
    repository.get_by_id = AsyncMock(return_value=retailer)
    cache = FakeCache()
    session = make_write_session()
    service = make_service(cache, repository, session)

    await service.delete_retailer(retailer.id)

    assert cache.deleted_prefixes == [RETAILER_LIST_PREFIX]


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("create_retailer", (RetailerCreate(name="Shop"),)),
        ("update_retailer", (RETAILER_ID, RetailerUpdate(name="New"))),
        ("delete_retailer", (RETAILER_ID,)),
    ],
)
async def test_failed_commit_does_not_invalidate(method, args):
    retailer = make_retailer()
    repository = make_repository()
    repository.get_by_id = AsyncMock(return_value=retailer)
    repository.create = AsyncMock(return_value=retailer)
    repository.update = AsyncMock(return_value=retailer)
    cache = FakeCache()
    session = make_write_session()
    session.commit = AsyncMock(side_effect=RuntimeError("db down"))
    service = make_service(cache, repository, session)

    with pytest.raises(RuntimeError, match="db down"):
        await getattr(service, method)(*args)

    session.rollback.assert_awaited_once()
    assert cache.deleted_prefixes == []


async def test_redis_read_write_failures_fall_back_to_database():
    retailer = make_retailer()
    repository = make_repository()
    repository.get_all = AsyncMock(return_value=[retailer])
    repository.count = AsyncMock(return_value=1)
    service = RetailerService(MagicMock(), RedisCache(BrokenRedis()))
    service.repository = repository

    result = await service.get_retailers()

    assert result["total"] == 1
    assert result["items"][0].id == retailer.id
    assert repository.get_all.await_count == 1


async def test_redis_invalidation_failure_does_not_fail_write():
    retailer = make_retailer()
    repository = make_repository()
    repository.get_by_id = AsyncMock(return_value=retailer)
    repository.update = AsyncMock(return_value=retailer)
    session = make_write_session()
    service = RetailerService(session, RedisCache(BrokenRedis()))
    service.repository = repository

    result = await service.update_retailer(retailer.id, RetailerUpdate(name="New name"))

    assert result is retailer
    session.commit.assert_awaited_once()


async def test_retailer_api_uses_cache_dependency(client, curator_headers):
    fake = FakeCache()
    app.dependency_overrides[get_cache] = lambda: fake

    created = await client.post(
        "/api/v1/retailers/", json={"name": "Shop"}, headers=curator_headers
    )
    assert created.status_code == 201

    first = await client.get("/api/v1/retailers/")
    second = await client.get("/api/v1/retailers/")

    assert first.status_code == 200
    assert first.json() == second.json()
    assert retailer_list(skip=0, limit=20, active_only=True) in fake.values


async def test_retailer_api_works_with_null_cache(client, curator_headers):
    created = await client.post(
        "/api/v1/retailers/", json={"name": "Shop"}, headers=curator_headers
    )
    assert created.status_code == 201
    retailer = created.json()

    listed = await client.get("/api/v1/retailers/")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [retailer["id"]]

    detail = await client.get(f"/api/v1/retailers/{retailer['id']}")
    assert detail.status_code == 200
    assert detail.json()["name"] == "Shop"

    updated = await client.patch(
        f"/api/v1/retailers/{retailer['id']}",
        json={"name": "New name"},
        headers=curator_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "New name"

    deleted = await client.delete(
        f"/api/v1/retailers/{retailer['id']}", headers=curator_headers
    )
    assert deleted.status_code == 204

    missing = await client.get(f"/api/v1/retailers/{retailer['id']}")
    assert missing.status_code == 404
