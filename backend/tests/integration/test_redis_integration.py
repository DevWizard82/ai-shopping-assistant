"""Live Redis + PostgreSQL integration tests.

Requires both ``TEST_DATABASE_URL`` (the dedicated PostgreSQL test database, via
the integration fixtures) and ``TEST_REDIS_URL``. Tests clean only their own
randomized Redis namespace; the PostgreSQL fixtures truncate the test database
between tests.
"""

import asyncio
import os
import uuid

import pytest
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import delete

from app.api.dependencies import get_cache
from app.cache.keys import (
    LISTING_ITEM_TTL_SECONDS,
    LISTING_LIST_TTL_SECONDS,
    LISTING_PRODUCT_TTL_SECONDS,
    LISTING_SEARCH_TTL_SECONDS,
    PRODUCT_ITEM_TTL_SECONDS,
    PRODUCT_LIST_TTL_SECONDS,
    RETAILER_LIST_TTL_SECONDS,
    listing_item,
    listing_list,
    listing_product,
    listing_search,
    product_item,
    product_list,
    retailer_list,
)
from app.cache.service import RedisCache
from app.main import app
from app.models import Product, ProductListing, Retailer

TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not TEST_REDIS_URL, reason="TEST_REDIS_URL is not set"),
]


@pytest.fixture
async def redis_client():
    client = Redis.from_url(TEST_REDIS_URL, decode_responses=True)
    try:
        await client.ping()
    except (RedisError, OSError):
        await client.aclose()
        pytest.skip("Redis is not reachable")
    yield client
    await client.aclose()


@pytest.fixture
async def live_cache(redis_client):
    prefix = f"aisa-it-{uuid.uuid4().hex}"
    cache = RedisCache(redis_client, prefix=prefix, default_ttl=60)
    yield cache
    keys = [key async for key in redis_client.scan_iter(match=f"{prefix}:*")]
    if keys:
        await redis_client.unlink(*keys)


@pytest.fixture
async def live_client(client, live_cache):
    app.dependency_overrides[get_cache] = lambda: live_cache
    yield client


async def create_product(client, headers, name="Kettle"):
    response = await client.post(
        "/api/v1/products/",
        json={"name": name},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_retailer(client, headers):
    response = await client.post(
        "/api/v1/retailers/",
        json={"name": f"Shop {uuid.uuid4().hex[:8]}"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_listing(
    client,
    headers,
    product_id,
    retailer_id,
    *,
    external_id=None,
    title="Kettle offer",
):
    response = await client.post(
        "/api/v1/listings/",
        json={
            "product_id": product_id,
            "retailer_id": retailer_id,
            "external_id": external_id or uuid.uuid4().hex,
            "title": title,
            "url": "https://shop.example/kettle",
            "price": "99.90",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_product_reads_are_cached_in_redis(
    live_client, live_cache, redis_client, session_factory, curator_headers
):
    product = await create_product(live_client, curator_headers, "Cached kettle")
    product_id = uuid.UUID(product["id"])

    first_list = await live_client.get("/api/v1/products/")
    assert first_list.status_code == 200
    list_key = f"{live_cache.prefix}:{product_list(skip=0, limit=20)}"
    assert await redis_client.exists(list_key) == 1
    assert 0 < await redis_client.ttl(list_key) <= PRODUCT_LIST_TTL_SECONDS

    first_item = await live_client.get(f"/api/v1/products/{product_id}")
    assert first_item.status_code == 200
    item_key = f"{live_cache.prefix}:{product_item(product_id)}"
    assert await redis_client.exists(item_key) == 1
    assert 0 < await redis_client.ttl(item_key) <= PRODUCT_ITEM_TTL_SECONDS

    # Remove the rows behind the cache: hits must still answer.
    async with session_factory() as session:
        await session.execute(delete(Product).where(Product.id == product_id))
        await session.commit()

    assert (await live_client.get("/api/v1/products/")).json() == first_list.json()
    assert (
        await live_client.get(f"/api/v1/products/{product_id}")
    ).json() == first_item.json()

    # A different page is a separate key and falls through to the empty DB.
    other_page = await live_client.get("/api/v1/products/?skip=20&limit=20")
    assert other_page.status_code == 200
    assert other_page.json() == []
    assert (
        await redis_client.exists(
            f"{live_cache.prefix}:{product_list(skip=20, limit=20)}"
        )
        == 1
    )


async def test_product_writes_invalidate_redis_cache(
    live_client, live_cache, redis_client, curator_headers
):
    product = await create_product(live_client, curator_headers)
    product_id = uuid.UUID(product["id"])
    list_key = f"{live_cache.prefix}:{product_list(skip=0, limit=20)}"
    item_key = f"{live_cache.prefix}:{product_item(product_id)}"

    await live_client.get("/api/v1/products/")
    await live_client.get(f"/api/v1/products/{product_id}")
    assert await redis_client.exists(list_key, item_key) == 2

    updated = await live_client.patch(
        f"/api/v1/products/{product_id}",
        json={"name": "Updated"},
        headers=curator_headers,
    )
    assert updated.status_code == 200
    assert await redis_client.exists(list_key, item_key) == 0

    # A failed write (404) must not invalidate the list cache.
    await live_client.get("/api/v1/products/")
    failed = await live_client.patch(
        f"/api/v1/products/{uuid.uuid4()}",
        json={"name": "Nope"},
        headers=curator_headers,
    )
    assert failed.status_code == 404
    assert await redis_client.exists(list_key) == 1

    await live_client.get(f"/api/v1/products/{product_id}")
    deleted = await live_client.delete(
        f"/api/v1/products/{product_id}",
        headers=curator_headers,
    )
    assert deleted.status_code == 204
    assert await redis_client.exists(list_key, item_key) == 0


async def test_listing_reads_are_cached_and_isolated(
    live_client, live_cache, redis_client, session_factory, curator_headers
):
    product = await create_product(live_client, curator_headers)
    retailer = await create_retailer(live_client, curator_headers)
    listing = await create_listing(
        live_client,
        curator_headers,
        product["id"],
        retailer["id"],
        title="Kettle offer",
    )
    product_id = uuid.UUID(product["id"])
    listing_id = uuid.UUID(listing["id"])

    list_response = await live_client.get("/api/v1/listings/")
    assert list_response.status_code == 200
    list_key = f"{live_cache.prefix}:{listing_list(skip=0, limit=20)}"
    assert await redis_client.exists(list_key) == 1
    assert 0 < await redis_client.ttl(list_key) <= LISTING_LIST_TTL_SECONDS

    search_a = await live_client.get("/api/v1/listings/search", params={"q": "Kettle"})
    search_b = await live_client.get(
        "/api/v1/listings/search", params={"q": "  kettle  "}
    )
    assert search_a.status_code == 200
    assert search_a.json() == search_b.json()
    search_key = f"{live_cache.prefix}:{listing_search('kettle', limit=20)}"
    assert await redis_client.exists(search_key) == 1
    assert 0 < await redis_client.ttl(search_key) <= LISTING_SEARCH_TTL_SECONDS

    await live_client.get("/api/v1/listings/search", params={"q": "kettle", "limit": 5})
    assert (
        await redis_client.exists(
            f"{live_cache.prefix}:{listing_search('kettle', limit=5)}"
        )
        == 1
    )

    by_product = await live_client.get(f"/api/v1/listings/product/{product_id}")
    assert by_product.status_code == 200
    product_key = f"{live_cache.prefix}:{listing_product(product_id)}"
    assert await redis_client.exists(product_key) == 1
    assert 0 < await redis_client.ttl(product_key) <= LISTING_PRODUCT_TTL_SECONDS

    item = await live_client.get(f"/api/v1/listings/{listing_id}")
    assert item.status_code == 200
    item_key = f"{live_cache.prefix}:{listing_item(listing_id)}"
    assert await redis_client.exists(item_key) == 1
    assert 0 < await redis_client.ttl(item_key) <= LISTING_ITEM_TTL_SECONDS

    # Remove the listing row: cached reads must still answer.
    async with session_factory() as session:
        await session.execute(
            delete(ProductListing).where(ProductListing.id == listing_id)
        )
        await session.commit()

    assert (await live_client.get("/api/v1/listings/")).json() == (list_response.json())
    assert (
        await live_client.get(f"/api/v1/listings/{listing_id}")
    ).json() == item.json()
    assert (
        await live_client.get(f"/api/v1/listings/product/{product_id}")
    ).json() == by_product.json()
    assert (
        await live_client.get("/api/v1/listings/search", params={"q": "kettle"})
    ).json() == search_a.json()


async def test_listing_writes_invalidate_redis_cache(
    live_client, live_cache, redis_client, curator_headers
):
    product = await create_product(live_client, curator_headers)
    retailer = await create_retailer(live_client, curator_headers)
    listing = await create_listing(
        live_client,
        curator_headers,
        product["id"],
        retailer["id"],
        external_id="dup-1",
    )
    product_id = uuid.UUID(product["id"])
    listing_id = uuid.UUID(listing["id"])

    list_key = f"{live_cache.prefix}:{listing_list(skip=0, limit=20)}"
    search_key = f"{live_cache.prefix}:{listing_search('kettle', limit=20)}"
    product_key = f"{live_cache.prefix}:{listing_product(product_id)}"
    item_key = f"{live_cache.prefix}:{listing_item(listing_id)}"

    async def populate() -> None:
        await live_client.get("/api/v1/listings/")
        await live_client.get("/api/v1/listings/search", params={"q": "kettle"})
        await live_client.get(f"/api/v1/listings/product/{product_id}")
        await live_client.get(f"/api/v1/listings/{listing_id}")

    await populate()
    assert await redis_client.exists(list_key, search_key, product_key, item_key) == 4

    updated = await live_client.patch(
        f"/api/v1/listings/{listing_id}",
        json={"price": "80.00"},
        headers=curator_headers,
    )
    assert updated.status_code == 200
    assert await redis_client.exists(list_key, search_key, product_key, item_key) == 0

    # A duplicate listing raises IntegrityError; nothing may be invalidated.
    await populate()
    duplicate = await live_client.post(
        "/api/v1/listings/",
        json={
            "product_id": product["id"],
            "retailer_id": retailer["id"],
            "external_id": "dup-1",
            "title": "Duplicate",
            "url": "https://shop.example/dup",
            "price": "10.00",
        },
        headers=curator_headers,
    )
    assert duplicate.status_code == 409
    assert await redis_client.exists(list_key, search_key, product_key) == 3

    # Creating another listing invalidates list, search and product-specific keys.
    created = await live_client.post(
        "/api/v1/listings/",
        json={
            "product_id": product["id"],
            "retailer_id": retailer["id"],
            "external_id": "dup-2",
            "title": "Second offer",
            "url": "https://shop.example/second",
            "price": "20.00",
        },
        headers=curator_headers,
    )
    assert created.status_code == 201
    assert await redis_client.exists(list_key, search_key, product_key) == 0


async def test_retailer_caching_and_invalidation(
    live_client, live_cache, redis_client, session_factory, curator_headers
):
    retailer = await create_retailer(live_client, curator_headers)
    retailer_id = uuid.UUID(retailer["id"])
    list_key = (
        f"{live_cache.prefix}:{retailer_list(skip=0, limit=20, active_only=True)}"
    )

    first = await live_client.get("/api/v1/retailers/")
    assert first.status_code == 200
    assert await redis_client.exists(list_key) == 1
    assert 0 < await redis_client.ttl(list_key) <= RETAILER_LIST_TTL_SECONDS

    # Change the row directly: the cached response must keep the old name.
    async with session_factory() as session:
        row = await session.get(Retailer, retailer_id)
        row.name = "Direct change"
        await session.commit()
    assert (await live_client.get("/api/v1/retailers/")).json() == first.json()

    updated = await live_client.patch(
        f"/api/v1/retailers/{retailer_id}",
        json={"name": "Api change"},
        headers=curator_headers,
    )
    assert updated.status_code == 200
    assert await redis_client.exists(list_key) == 0

    await live_client.get("/api/v1/retailers/?active_only=false")
    await live_client.get("/api/v1/retailers/?skip=20&limit=20")
    assert (
        await redis_client.exists(
            f"{live_cache.prefix}:{retailer_list(active_only=False)}",
            f"{live_cache.prefix}:{retailer_list(skip=20, limit=20)}",
        )
        == 2
    )

    # A failed write (404) must not invalidate the list cache.
    await live_client.get("/api/v1/retailers/")
    failed = await live_client.patch(
        f"/api/v1/retailers/{uuid.uuid4()}",
        json={"name": "Nope"},
        headers=curator_headers,
    )
    assert failed.status_code == 404
    assert await redis_client.exists(list_key) == 1

    deleted = await live_client.delete(
        f"/api/v1/retailers/{retailer_id}",
        headers=curator_headers,
    )
    assert deleted.status_code == 204
    assert await redis_client.exists(list_key) == 0


async def test_ttl_expiry_namespace_isolation_and_prefix_invalidation(redis_client):
    prefix_a = f"aisa-ttl-{uuid.uuid4().hex}"
    prefix_b = f"aisa-ttl-{uuid.uuid4().hex}"
    cache_a = RedisCache(redis_client, prefix=prefix_a, default_ttl=60)
    cache_b = RedisCache(redis_client, prefix=prefix_b, default_ttl=60)

    try:
        await cache_a.set("short", {"v": 1}, ttl=1)
        await cache_b.set("short", {"v": 2})
        assert await cache_a.get("short") == {"v": 1}
        assert await cache_b.get("short") == {"v": 2}

        await asyncio.sleep(1.1)
        assert await cache_a.get("short") is None
        assert await cache_b.get("short") == {"v": 2}

        await cache_b.set("group:a", 1)
        await cache_b.set("group:b", 2)
        assert await cache_b.delete_prefix("group") == 2
        assert await cache_b.get("group:a") is None
    finally:
        for prefix in (prefix_a, prefix_b):
            keys = [key async for key in redis_client.scan_iter(match=f"{prefix}:*")]
            if keys:
                await redis_client.unlink(*keys)


async def test_redis_failure_after_startup_degrades_gracefully(client, curator_headers):
    # A real redis-py client pointed at a closed port models Redis dying after
    # startup: reads miss, writes/invalidation are swallowed, the API keeps working.
    broken_client = Redis.from_url(
        "redis://127.0.0.1:6390/0",
        decode_responses=True,
        socket_timeout=0.2,
        socket_connect_timeout=0.2,
    )
    broken_cache = RedisCache(
        broken_client,
        prefix=f"aisa-down-{uuid.uuid4().hex}",
        default_ttl=30,
    )
    app.dependency_overrides[get_cache] = lambda: broken_cache

    try:
        product = await create_product(client, curator_headers, "Survives Redis outage")

        listed = await client.get("/api/v1/products/")
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()] == [product["id"]]

        updated = await client.patch(
            f"/api/v1/products/{product['id']}",
            json={"name": "Still works"},
            headers=curator_headers,
        )
        assert updated.status_code == 200

        registered = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"down-{uuid.uuid4().hex[:8]}@example.com",
                "password": "correct-horse-battery-staple",
            },
        )
        assert registered.status_code == 201
        assert (await client.get("/api/v1/health")).status_code == 200
    finally:
        await broken_client.aclose()


async def test_redis_client_recovers_after_pool_disconnect(redis_client):
    assert await redis_client.ping() is True

    await redis_client.connection_pool.disconnect()

    assert await redis_client.ping() is True


async def test_redis_rate_limit_enforces_and_expires(live_cache):
    key = "v1:rate_limit:auth_google:test-ip-hash"

    first_count, first_ttl = await live_cache.increment_rate_limit(
        key,
        window_seconds=2,
    )
    second_count, second_ttl = await live_cache.increment_rate_limit(
        key,
        window_seconds=2,
    )

    assert first_count == 1
    assert second_count == 2
    assert 1 <= first_ttl <= 2
    assert 1 <= second_ttl <= 2

    await asyncio.sleep(2.1)

    after_expiry, _ = await live_cache.increment_rate_limit(
        key,
        window_seconds=2,
    )
    assert after_expiry == 1
