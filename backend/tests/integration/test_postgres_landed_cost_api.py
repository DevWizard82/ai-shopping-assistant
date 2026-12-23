from uuid import uuid4

import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.integration, pytest.mark.postgres]


async def _create_listing(client, headers, product, *, price="1234.56"):
    retailer = await client.post(
        "/api/v1/retailers/",
        json={"name": f"pg-landed-{uuid4()}", "country_code": "FR"},
        headers=headers,
    )
    assert retailer.status_code == 201, retailer.text
    listing = await client.post(
        "/api/v1/listings/",
        json={
            "product_id": product["id"],
            "retailer_id": retailer.json()["id"],
            "title": "PostgreSQL landed-cost listing",
            "url": f"https://example.invalid/{uuid4()}",
            "price": price,
            "currency": "MAD",
        },
        headers=headers,
    )
    assert listing.status_code == 201, listing.text
    return listing.json()


async def test_estimate_persists_exact_decimals_and_jsonb_snapshots(
    client: AsyncClient,
    user_a,
    product,
    curator_headers,
):
    _, headers = user_a
    listing = await _create_listing(client, curator_headers, product)

    created = await client.post(
        "/api/v1/landed-cost/estimates",
        json={
            "listing_id": listing["id"],
            "import_regime": "personal",
            "as_of": "2026-01-01",
            "shipping": {
                "status": "known",
                "amount": "0.123456789012345678",
                "currency": "MAD",
                "source": "exact decimal fixture",
            },
        },
        headers=headers,
    )

    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "partial"
    assert body["exact_total"] == {
        "amount": "1234.683456789012345678",
        "currency": "MAD",
    }
    assert body["total"] == {"amount": "1234.68", "currency": "MAD"}
    assert body["customs_resolution"]["status"] == "unsupported"

    fetched = await client.get(
        f"/api/v1/landed-cost/estimates/{body['id']}", headers=headers
    )
    assert fetched.status_code == 200
    assert fetched.json()["exact_total"] == body["exact_total"]
    assert fetched.json()["lines"] == body["lines"]


async def test_estimate_ownership_isolation_in_postgres(
    client: AsyncClient,
    user_a,
    user_b,
    product,
    curator_headers,
):
    _, headers_a = user_a
    _, headers_b = user_b
    listing = await _create_listing(client, curator_headers, product)
    created = await client.post(
        "/api/v1/landed-cost/estimates",
        json={
            "listing_id": listing["id"],
            "import_regime": "personal",
            "as_of": "2026-01-01",
        },
        headers=headers_a,
    )

    other = await client.get(
        f"/api/v1/landed-cost/estimates/{created.json()['id']}",
        headers=headers_b,
    )
    own_list = await client.get(
        "/api/v1/landed-cost/estimates", headers=headers_a
    )

    assert other.status_code == 404
    assert len(own_list.json()["items"]) == 1


async def test_historical_estimate_survives_listing_price_change_in_postgres(
    client: AsyncClient,
    user_a,
    product,
    curator_headers,
):
    _, headers = user_a
    listing = await _create_listing(client, curator_headers, product, price="100.00")
    created = await client.post(
        "/api/v1/landed-cost/estimates",
        json={
            "listing_id": listing["id"],
            "import_regime": "personal",
            "as_of": "2026-01-01",
        },
        headers=headers,
    )

    updated = await client.patch(
        f"/api/v1/listings/{listing['id']}",
        json={"price": "900.00"},
        headers=curator_headers,
    )
    assert updated.status_code == 200

    fetched = await client.get(
        f"/api/v1/landed-cost/estimates/{created.json()['id']}",
        headers=headers,
    )
    assert fetched.json()["item_price"]["amount"] == "100.00"
    assert fetched.json()["total"]["amount"] == "100.00"
