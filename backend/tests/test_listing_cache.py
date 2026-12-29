import uuid
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.api.dependencies import get_cache
from app.cache.keys import (
    LISTING_DISCOVERY_PREFIX,
    LISTING_ITEM_TTL_SECONDS,
    LISTING_LIST_PREFIX,
    LISTING_LIST_TTL_SECONDS,
    LISTING_PRODUCT_TTL_SECONDS,
    LISTING_SEARCH_PREFIX,
    LISTING_SEARCH_TTL_SECONDS,
    listing_item,
    listing_list,
    listing_product,
    listing_search,
)
from app.cache.service import RedisCache
from app.core.exceptions import NotFoundError
from app.main import app
from app.models import ProductListing
from app.schemas.listing import ListingCreate, ListingRead, ListingUpdate
from app.services import ListingService
from tests.test_product_cache import BrokenRedis, FakeCache, make_write_session

PRODUCT_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
OTHER_PRODUCT_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
RETAILER_ID = uuid.UUID("33333333-3333-3333-3333-333333333333")
LISTING_ID = uuid.UUID("44444444-4444-4444-4444-444444444444")


def make_listing(**overrides):
    values = {
        "id": LISTING_ID,
        "product_id": PRODUCT_ID,
        "retailer_id": RETAILER_ID,
        "external_id": "ext-1",
        "title": "Kettle offer",
        "url": "https://shop.example/kettle",
        "price": Decimal("99.90"),
        "currency": "MAD",
        "seller_name": "Shop",
        "availability": "in_stock",
        "condition": "new",
        "last_checked_at": None,
        "created_at": datetime.now(UTC),
        "updated_at": datetime.now(UTC),
    }
    values.update(overrides)
    return ProductListing(**values)


def make_service(cache, repository=None, session=None):
    service = ListingService(session or MagicMock(), cache)
    service.repository = repository or MagicMock()
    service.products = MagicMock()
    service.products.get_by_id = AsyncMock(return_value=object())
    service.retailers = MagicMock()
    service.retailers.get_by_id = AsyncMock(return_value=object())
    return service


def make_repository(listing=None):
    repository = MagicMock()
    repository.get_by_id = AsyncMock(return_value=listing)
    repository.get_all = AsyncMock(return_value=[])
    repository.count = AsyncMock(return_value=0)
    repository.get_by_product = AsyncMock(return_value=[])
    repository.search = AsyncMock(return_value=[])
    repository.create = AsyncMock(return_value=listing)
    repository.update = AsyncMock(return_value=listing)
    repository.delete = AsyncMock()
    return repository


async def test_item_miss_then_hit_queries_repository_once():
    listing = make_listing()
    repository = make_repository(listing)
    cache = FakeCache()
    service = make_service(cache, repository)

    first = await service.get_listing(listing.id)
    second = await service.get_listing(listing.id)

    assert repository.get_by_id.await_count == 1
    assert isinstance(first, ListingRead)
    assert first == second
    assert cache.sets[0][0] == listing_item(listing.id)
    assert cache.sets[0][2] == LISTING_ITEM_TTL_SECONDS
    assert cache.values[listing_item(listing.id)] == first.model_dump(mode="json")


async def test_item_ids_are_isolated():
    listings = [make_listing(), make_listing(id=uuid.uuid4())]
    repository = MagicMock()
    repository.get_by_id = AsyncMock(side_effect=listings)
    cache = FakeCache()
    service = make_service(cache, repository)

    first = await service.get_listing(listings[0].id)
    second = await service.get_listing(listings[1].id)

    assert repository.get_by_id.await_count == 2
    assert first.id != second.id
    assert set(cache.values) == {
        listing_item(listings[0].id),
        listing_item(listings[1].id),
    }


async def test_missing_listing_is_not_cached():
    repository = make_repository(listing=None)
    cache = FakeCache()
    service = make_service(cache, repository)

    with pytest.raises(NotFoundError):
        await service.get_listing(LISTING_ID)
    with pytest.raises(NotFoundError):
        await service.get_listing(LISTING_ID)

    assert repository.get_by_id.await_count == 2
    assert cache.values == {}


async def test_list_miss_then_hit_queries_repository_once():
    listings = [make_listing(), make_listing(id=uuid.uuid4())]
    repository = make_repository()
    repository.get_all = AsyncMock(return_value=listings)
    repository.count = AsyncMock(return_value=2)
    cache = FakeCache()
    service = make_service(cache, repository)

    first = await service.get_listings(skip=0, limit=20)
    second = await service.get_listings(skip=0, limit=20)

    assert repository.get_all.await_count == 1
    assert repository.count.await_count == 1
    assert first == second
    assert first["total"] == 2
    assert all(isinstance(item, ListingRead) for item in first["items"])
    assert cache.sets[0][2] == LISTING_LIST_TTL_SECONDS


async def test_list_pagination_is_isolated():
    repository = make_repository()
    cache = FakeCache()
    service = make_service(cache, repository)

    await service.get_listings(skip=0, limit=20)
    await service.get_listings(skip=20, limit=20)
    await service.get_listings(skip=0, limit=10)

    assert repository.get_all.await_count == 3
    assert set(cache.values) == {
        listing_list(skip=0, limit=20),
        listing_list(skip=20, limit=20),
        listing_list(skip=0, limit=10),
    }


async def test_search_miss_then_hit_queries_repository_once():
    listings = [make_listing()]
    repository = make_repository()
    repository.search = AsyncMock(return_value=listings)
    cache = FakeCache()
    service = make_service(cache, repository)

    first = await service.search_listings("kettle", limit=10)
    second = await service.search_listings("kettle", limit=10)

    assert repository.search.await_count == 1
    assert first == second
    assert isinstance(first[0], ListingRead)
    assert cache.sets[0][2] == LISTING_SEARCH_TTL_SECONDS


async def test_normalized_search_queries_share_a_key():
    repository = make_repository()
    cache = FakeCache()
    service = make_service(cache, repository)

    await service.search_listings("  Kettle   Offer ")
    await service.search_listings("kettle offer")

    assert repository.search.await_count == 1
    assert listing_search("kettle offer", limit=20) in cache.values


async def test_search_queries_and_limits_are_isolated():
    repository = make_repository()
    cache = FakeCache()
    service = make_service(cache, repository)

    await service.search_listings("kettle", limit=10)
    await service.search_listings("kettle", limit=20)
    await service.search_listings("toaster", limit=20)

    assert repository.search.await_count == 3
    assert len(cache.values) == 3


async def test_product_listings_miss_then_hit():
    listings = [make_listing()]
    repository = make_repository()
    repository.get_by_product = AsyncMock(return_value=listings)
    cache = FakeCache()
    service = make_service(cache, repository)

    first = await service.get_product_listings(PRODUCT_ID)
    second = await service.get_product_listings(PRODUCT_ID)

    assert repository.get_by_product.await_count == 1
    assert service.products.get_by_id.await_count == 1
    assert first == second
    assert cache.sets[0][2] == LISTING_PRODUCT_TTL_SECONDS


async def test_product_listing_ids_are_isolated():
    repository = make_repository()
    cache = FakeCache()
    service = make_service(cache, repository)

    await service.get_product_listings(PRODUCT_ID)
    await service.get_product_listings(OTHER_PRODUCT_ID)

    assert repository.get_by_product.await_count == 2
    assert set(cache.values) == {
        listing_product(PRODUCT_ID),
        listing_product(OTHER_PRODUCT_ID),
    }


async def test_missing_product_listings_are_not_cached():
    repository = make_repository()
    cache = FakeCache()
    service = make_service(cache, repository)
    service.products.get_by_id = AsyncMock(return_value=None)

    with pytest.raises(NotFoundError):
        await service.get_product_listings(PRODUCT_ID)

    assert cache.values == {}


async def test_create_invalidates_list_search_and_product_cache():
    listing = make_listing()
    repository = make_repository(listing)
    cache = FakeCache()
    session = make_write_session()
    service = make_service(cache, repository, session)

    result = await service.create_listing(
        ListingCreate(
            product_id=PRODUCT_ID,
            retailer_id=RETAILER_ID,
            title="Kettle offer",
            url="https://shop.example/kettle",
            price=Decimal("99.90"),
        )
    )

    assert result is listing
    session.commit.assert_awaited_once()
    assert cache.deleted == [listing_product(PRODUCT_ID)]
    assert cache.deleted_prefixes == [
        LISTING_LIST_PREFIX,
        LISTING_SEARCH_PREFIX,
        LISTING_DISCOVERY_PREFIX,
    ]


async def test_update_invalidates_item_list_search_and_product_cache():
    listing = make_listing()
    repository = make_repository(listing)
    cache = FakeCache()
    session = make_write_session()
    service = make_service(cache, repository, session)

    result = await service.update_listing(listing.id, ListingUpdate(price=Decimal(80)))

    assert result is listing
    assert cache.deleted == [
        listing_item(listing.id),
        listing_product(PRODUCT_ID),
    ]
    assert cache.deleted_prefixes == [
        LISTING_LIST_PREFIX,
        LISTING_SEARCH_PREFIX,
        LISTING_DISCOVERY_PREFIX,
    ]


async def test_update_changing_product_id_invalidates_both_product_caches():
    listing = make_listing()

    async def change_product(target, data):
        target.product_id = OTHER_PRODUCT_ID
        return target

    repository = make_repository(listing)
    repository.update = AsyncMock(side_effect=change_product)
    cache = FakeCache()
    session = make_write_session()
    service = make_service(cache, repository, session)

    await service.update_listing(listing.id, ListingUpdate(price=Decimal(80)))

    assert cache.deleted == [
        listing_item(listing.id),
        listing_product(PRODUCT_ID),
        listing_product(OTHER_PRODUCT_ID),
    ]


async def test_delete_invalidates_item_list_search_and_product_cache():
    listing = make_listing()
    repository = make_repository(listing)
    cache = FakeCache()
    session = make_write_session()
    service = make_service(cache, repository, session)

    await service.delete_listing(listing.id)

    assert cache.deleted == [
        listing_item(listing.id),
        listing_product(PRODUCT_ID),
    ]
    assert cache.deleted_prefixes == [
        LISTING_LIST_PREFIX,
        LISTING_SEARCH_PREFIX,
        LISTING_DISCOVERY_PREFIX,
    ]


@pytest.mark.parametrize(
    ("method", "args"),
    [
        (
            "create_listing",
            (
                ListingCreate(
                    product_id=PRODUCT_ID,
                    retailer_id=RETAILER_ID,
                    title="Kettle offer",
                    url="https://shop.example/kettle",
                    price=Decimal("99.90"),
                ),
            ),
        ),
        ("update_listing", (LISTING_ID, ListingUpdate(price=Decimal(80)))),
        ("delete_listing", (LISTING_ID,)),
    ],
)
async def test_failed_commit_does_not_invalidate(method, args):
    listing = make_listing()
    repository = make_repository(listing)
    cache = FakeCache()
    session = make_write_session()
    session.commit = AsyncMock(side_effect=RuntimeError("db down"))
    service = make_service(cache, repository, session)

    with pytest.raises(RuntimeError, match="db down"):
        await getattr(service, method)(*args)

    session.rollback.assert_awaited_once()
    assert cache.deleted == []
    assert cache.deleted_prefixes == []


async def test_redis_read_write_failures_fall_back_to_database():
    listing = make_listing()
    repository = make_repository(listing)
    service = ListingService(MagicMock(), RedisCache(BrokenRedis()))
    service.repository = repository

    result = await service.get_listing(listing.id)

    assert result.id == listing.id
    assert repository.get_by_id.await_count == 1


async def test_redis_invalidation_failure_does_not_fail_write():
    listing = make_listing()
    repository = make_repository(listing)
    session = make_write_session()
    service = ListingService(session, RedisCache(BrokenRedis()))
    service.repository = repository

    result = await service.update_listing(listing.id, ListingUpdate(price=Decimal(80)))

    assert result is listing
    session.commit.assert_awaited_once()


async def test_listing_api_uses_cache_dependency(client, product, curator_headers):
    fake = FakeCache()
    app.dependency_overrides[get_cache] = lambda: fake

    retailer = await client.post(
        "/api/v1/retailers/", json={"name": "Shop"}, headers=curator_headers
    )
    assert retailer.status_code == 201

    created = await client.post(
        "/api/v1/listings/",
        json={
            "product_id": product["id"],
            "retailer_id": retailer.json()["id"],
            "title": "Kettle offer",
            "url": "https://shop.example/kettle",
            "price": "99.90",
        },
        headers=curator_headers,
    )
    assert created.status_code == 201
    listing_id = uuid.UUID(created.json()["id"])
    product_id = uuid.UUID(product["id"])

    first = await client.get("/api/v1/listings/")
    second = await client.get("/api/v1/listings/")
    assert first.json() == second.json()
    assert listing_list(skip=0, limit=20) in fake.values

    search_a = await client.get("/api/v1/listings/search", params={"q": "Kettle"})
    search_b = await client.get("/api/v1/listings/search", params={"q": "kettle"})
    assert search_a.json() == search_b.json()
    assert listing_search("kettle", limit=20) in fake.values

    by_product_a = await client.get(f"/api/v1/listings/product/{product_id}")
    by_product_b = await client.get(f"/api/v1/listings/product/{product_id}")
    assert by_product_a.json() == by_product_b.json()
    assert listing_product(product_id) in fake.values

    item_a = await client.get(f"/api/v1/listings/{listing_id}")
    item_b = await client.get(f"/api/v1/listings/{listing_id}")
    assert item_a.json() == item_b.json()
    assert listing_item(listing_id) in fake.values


async def test_listing_api_works_with_null_cache(client, product, curator_headers):
    retailer = await client.post(
        "/api/v1/retailers/", json={"name": "Shop"}, headers=curator_headers
    )
    assert retailer.status_code == 201

    created = await client.post(
        "/api/v1/listings/",
        json={
            "product_id": product["id"],
            "retailer_id": retailer.json()["id"],
            "title": "Kettle offer",
            "url": "https://shop.example/kettle",
            "price": "99.90",
        },
        headers=curator_headers,
    )
    assert created.status_code == 201
    listing = created.json()

    assert (await client.get("/api/v1/listings/")).status_code == 200
    assert (
        await client.get("/api/v1/listings/search", params={"q": "Kettle"})
    ).status_code == 200
    assert (
        await client.get(f"/api/v1/listings/product/{product['id']}")
    ).status_code == 200

    detail = await client.get(f"/api/v1/listings/{listing['id']}")
    assert detail.status_code == 200
    assert detail.json()["title"] == "Kettle offer"

    updated = await client.patch(
        f"/api/v1/listings/{listing['id']}",
        json={"price": "80.00"},
        headers=curator_headers,
    )
    assert updated.status_code == 200

    deleted = await client.delete(
        f"/api/v1/listings/{listing['id']}", headers=curator_headers
    )
    assert deleted.status_code == 204

    missing = await client.get(f"/api/v1/listings/{listing['id']}")
    assert missing.status_code == 404
