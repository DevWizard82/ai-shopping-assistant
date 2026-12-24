from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from app.api.dependencies import get_session_factory
from app.main import app
from app.models import PriceHistory, Product, ProductListing, Retailer
from app.repositories import UserRepository
from tests.helpers import TEST_PASSWORD, register_and_login

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

ROLES = [
    pytest.param(None, 401, id="anonymous"),
    pytest.param("user", 403, id="user"),
    pytest.param("curator", None, id="curator"),
    pytest.param("admin", None, id="admin"),
]


async def _headers(client, db_session, role: str | None) -> dict[str, str]:
    if role is None:
        return {}
    email = f"{role}-{uuid4()}@example.com"
    _, headers = await register_and_login(client, email)
    if role != "user":
        user = await UserRepository(db_session).get_by_email(email)
        user.role = role
        await db_session.commit()
    return headers


def _expected(role: str | None, success: int, denied: int = 403) -> int:
    if role is None:
        return 401
    if role == "user":
        return denied
    return success


@pytest.mark.parametrize(("role", "expected"), ROLES)
async def test_product_write_authorization(client, db_session, role, expected):
    headers = await _headers(client, db_session, role)
    expected_status = _expected(role, 201)

    created = await client.post(
        "/api/v1/products/",
        json={"name": f"Product {uuid4()}"},
        headers=headers,
    )
    assert created.status_code == expected_status, created.text

    product = Product(name=f"Existing {uuid4()}", attributes={})
    db_session.add(product)
    await db_session.commit()

    updated = await client.patch(
        f"/api/v1/products/{product.id}",
        json={"name": "Updated"},
        headers=headers,
    )
    deleted = await client.delete(f"/api/v1/products/{product.id}", headers=headers)
    assert updated.status_code == _expected(role, 200), updated.text
    assert deleted.status_code == _expected(role, 204), deleted.text


@pytest.mark.parametrize(("role", "expected"), ROLES)
async def test_retailer_write_authorization(client, db_session, role, expected):
    headers = await _headers(client, db_session, role)
    expected_status = _expected(role, 201)

    created = await client.post(
        "/api/v1/retailers/",
        json={"name": f"Retailer {uuid4()}"},
        headers=headers,
    )
    assert created.status_code == expected_status, created.text

    retailer = Retailer(name=f"Existing {uuid4()}", is_active=True)
    db_session.add(retailer)
    await db_session.commit()

    updated = await client.patch(
        f"/api/v1/retailers/{retailer.id}",
        json={"name": f"Updated {uuid4()}"},
        headers=headers,
    )
    deleted = await client.delete(f"/api/v1/retailers/{retailer.id}", headers=headers)
    assert updated.status_code == _expected(role, 200), updated.text
    assert deleted.status_code == _expected(role, 204), deleted.text


@pytest.mark.parametrize(("role", "expected"), ROLES)
async def test_listing_write_authorization(client, db_session, role, expected):
    headers = await _headers(client, db_session, role)

    product = Product(name=f"Product {uuid4()}", attributes={})
    retailer = Retailer(name=f"Retailer {uuid4()}", is_active=True)
    db_session.add_all([product, retailer])
    await db_session.commit()

    created = await client.post(
        "/api/v1/listings/",
        json={
            "product_id": str(product.id),
            "retailer_id": str(retailer.id),
            "title": f"Offer {uuid4()}",
            "url": f"https://example.com/{uuid4()}",
            "price": "10.00",
            "currency": "MAD",
        },
        headers=headers,
    )
    assert created.status_code == _expected(role, 201), created.text

    listing = ProductListing(
        product_id=product.id,
        retailer_id=retailer.id,
        title="Existing offer",
        url=f"https://example.com/{uuid4()}",
        price=Decimal("10.00"),
    )
    db_session.add(listing)
    await db_session.commit()

    updated = await client.patch(
        f"/api/v1/listings/{listing.id}",
        json={"title": "Updated"},
        headers=headers,
    )
    deleted = await client.delete(f"/api/v1/listings/{listing.id}", headers=headers)
    assert updated.status_code == _expected(role, 200), updated.text
    assert deleted.status_code == _expected(role, 204), deleted.text


@pytest.mark.parametrize(("role", "expected"), ROLES)
async def test_price_history_write_authorization(client, db_session, role, expected):
    headers = await _headers(client, db_session, role)

    product = Product(name=f"Product {uuid4()}", attributes={})
    retailer = Retailer(name=f"Retailer {uuid4()}", is_active=True)
    db_session.add_all([product, retailer])
    await db_session.flush()
    listing = ProductListing(
        product_id=product.id,
        retailer_id=retailer.id,
        title="Offer",
        url=f"https://example.com/{uuid4()}",
        price=Decimal("10.00"),
    )
    db_session.add(listing)
    await db_session.flush()
    history = PriceHistory(
        listing_id=listing.id,
        listing_reference=listing.id,
        price=Decimal("9.00"),
        currency="MAD",
        observed_at=datetime.now(UTC),
        source_kind="manual",
        observation_key=str(uuid4()),
    )
    db_session.add(history)
    await db_session.commit()

    created = await client.post(
        "/api/v1/price-history/",
        json={
            "listing_id": str(listing.id),
            "price": "11.00",
            "currency": "MAD",
        },
        headers=headers,
    )
    assert created.status_code == _expected(role, 201), created.text

    deleted = await client.delete(
        f"/api/v1/price-history/{history.id}", headers=headers
    )
    assert deleted.status_code == _expected(role, 204), deleted.text


async def test_catalogue_reads_remain_public(client):
    for path in (
        "/api/v1/products/",
        "/api/v1/retailers/",
        "/api/v1/listings/",
    ):
        response = await client.get(path)
        assert response.status_code == 200, (path, response.text)


async def test_user_read_exposes_role(client):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"role-{uuid4()}@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 201, response.text
    assert response.json()["role"] == "user"


async def test_matching_requires_authentication_but_not_a_role(client, db_session):
    anonymous = await client.post(
        "/api/v1/matching/product",
        json={"left_product_id": str(uuid4()), "right_product_id": str(uuid4())},
    )
    assert anonymous.status_code == 401

    left = Product(name="Left", category="electronics.smartphone", attributes={})
    right = Product(name="Right", category="electronics.smartphone", attributes={})
    db_session.add_all([left, right])
    await db_session.commit()

    headers = await _headers(client, db_session, "user")
    response = await client.post(
        "/api/v1/matching/product",
        json={"left_product_id": str(left.id), "right_product_id": str(right.id)},
        headers=headers,
    )
    assert response.status_code == 200, response.text


async def test_normalization_requires_curator(client, db_session):
    anonymous = await client.post(f"/api/v1/products/{uuid4()}/normalize")
    assert anonymous.status_code == 401

    user_headers = await _headers(client, db_session, "user")
    forbidden = await client.post(
        f"/api/v1/products/{uuid4()}/normalize", headers=user_headers
    )
    assert forbidden.status_code == 403

    curator_headers = await _headers(client, db_session, "curator")
    missing = await client.post(
        f"/api/v1/products/{uuid4()}/normalize", headers=curator_headers
    )
    assert missing.status_code == 404


async def test_retailer_search_and_ingest_authorization(
    client, db_session, session_factory
):
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    anonymous_search = await client.post(
        f"/api/v1/retailers/{uuid4()}/search", json={"query": "phone"}
    )
    assert anonymous_search.status_code == 401

    user_headers = await _headers(client, db_session, "user")
    user_search = await client.post(
        f"/api/v1/retailers/{uuid4()}/search",
        json={"query": "phone"},
        headers=user_headers,
    )
    assert user_search.status_code == 404

    user_ingest = await client.post(
        f"/api/v1/retailers/{uuid4()}/ingest",
        json={
            "hits": [{"url": "https://example.com/p"}],
            "category": "electronics.smartphone",
        },
        headers=user_headers,
    )
    assert user_ingest.status_code == 403

    curator_headers = await _headers(client, db_session, "curator")
    curator_ingest = await client.post(
        f"/api/v1/retailers/{uuid4()}/ingest",
        json={
            "hits": [{"url": "https://example.com/p"}],
            "category": "electronics.smartphone",
        },
        headers=curator_headers,
    )
    assert curator_ingest.status_code == 404
