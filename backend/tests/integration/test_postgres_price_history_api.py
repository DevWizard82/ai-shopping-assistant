from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.domain.pricing import PriceSource, build_observation_key
from app.models import PriceHistory, ProductListing
from app.repositories import PriceHistoryRepository

pytestmark = [pytest.mark.integration, pytest.mark.postgres]


async def _listing(client, headers, product, *, price="10.00", currency="MAD"):
    retailer = await client.post(
        "/api/v1/retailers/",
        json={"name": f"price-history-{uuid4()}", "country_code": "MA"},
        headers=headers,
    )
    assert retailer.status_code == 201, retailer.text
    listing = await client.post(
        "/api/v1/listings/",
        json={
            "product_id": product["id"],
            "retailer_id": retailer.json()["id"],
            "title": "Price history test listing",
            "url": f"https://example.invalid/{uuid4()}",
            "price": price,
            "currency": currency,
        },
        headers=headers,
    )
    assert listing.status_code == 201, listing.text
    return listing.json()


async def _history(client, listing_id):
    return await client.get(f"/api/v1/price-history/listing/{listing_id}")


async def test_listing_patch_records_only_real_price_or_currency_changes(
    client, product, curator_headers
):
    listing = await _listing(client, curator_headers, product)
    listing_id = listing["id"]

    assert (await _history(client, listing_id)).json() == []

    await client.patch(
        f"/api/v1/listings/{listing_id}",
        json={"title": "Renamed only"},
        headers=curator_headers,
    )
    assert (await _history(client, listing_id)).json() == []

    changed = await client.patch(
        f"/api/v1/listings/{listing_id}",
        json={"price": "12.00"},
        headers=curator_headers,
    )
    assert changed.status_code == 200
    rows = (await _history(client, listing_id)).json()
    assert len(rows) == 1
    row = rows[0]
    assert row["price"] == "12.00"
    assert row["currency"] == "MAD"
    assert row["source_kind"] == "listing_update"
    assert row["observed_at"]
    assert row["recorded_at"]
    assert row["listing_reference"] == listing_id
    assert row["product_id"] == product["id"]
    assert row["retailer_id"] == listing["retailer_id"]
    assert row["listing_title"] == "Renamed only"
    assert row["product_name"]
    assert row["retailer_name"]

    await client.patch(
        f"/api/v1/listings/{listing_id}",
        json={"price": "12.00"},
        headers=curator_headers,
    )
    assert len((await _history(client, listing_id)).json()) == 1

    await client.patch(
        f"/api/v1/listings/{listing_id}",
        json={"currency": "EUR"},
        headers=curator_headers,
    )
    rows = (await _history(client, listing_id)).json()
    assert len(rows) == 2
    assert rows[0]["currency"] == "EUR"


async def test_listing_deletion_retains_queryable_history(
    client, product, curator_headers
):
    listing = await _listing(client, curator_headers, product)
    listing_id = listing["id"]
    await client.patch(
        f"/api/v1/listings/{listing_id}",
        json={"price": "11.00"},
        headers=curator_headers,
    )
    history_id = (await _history(client, listing_id)).json()[0]["id"]

    deleted = await client.delete(
        f"/api/v1/listings/{listing_id}", headers=curator_headers
    )
    assert deleted.status_code == 204

    retained = await _history(client, listing_id)
    assert retained.status_code == 200
    rows = retained.json()
    assert len(rows) == 1
    assert rows[0]["listing_id"] is None
    assert rows[0]["listing_reference"] == listing_id
    assert rows[0]["listing_title"] == "Price history test listing"
    assert rows[0]["product_id"] == product["id"]
    assert rows[0]["retailer_id"] == listing["retailer_id"]

    single = await client.get(f"/api/v1/price-history/{history_id}")
    assert single.status_code == 200
    assert single.json()["listing_reference"] == listing_id


async def test_missing_listing_without_history_is_404(client):
    response = await client.get(f"/api/v1/price-history/listing/{uuid4()}")
    assert response.status_code == 404


async def test_pagination_date_filtering_and_deterministic_order(
    client, db_session, product, curator_headers
):
    listing_data = await _listing(client, curator_headers, product)
    listing = await db_session.get(ProductListing, UUID(listing_data["id"]))
    base = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    rows = []
    for index, minutes in enumerate((30, 10, 20, 20)):
        observed = base + timedelta(minutes=minutes)
        recorded = base + timedelta(minutes=minutes, seconds=index)
        key = build_observation_key(
            listing_id=listing.id,
            observed_at=observed,
            price=Decimal("10.00"),
            currency="MAD",
            source_kind=PriceSource.MANUAL,
            source_reference=str(index),
        )
        rows.append(
            PriceHistory(
                listing_id=listing.id,
                listing_reference=listing.id,
                price=Decimal("10.00"),
                currency="MAD",
                observed_at=observed,
                recorded_at=recorded,
                source_kind="manual",
                observation_key=key,
                product_id=listing.product_id,
                retailer_id=listing.retailer_id,
            )
        )
    db_session.add_all(rows)
    await db_session.commit()

    page1 = await client.get(
        f"/api/v1/price-history/listing/{listing.id}?skip=0&limit=2"
    )
    page2 = await client.get(
        f"/api/v1/price-history/listing/{listing.id}?skip=2&limit=2"
    )
    filtered = await client.get(
        f"/api/v1/price-history/listing/{listing.id}"
        f"?from=2026-01-01T12:10:00Z&to=2026-01-01T12:20:00Z"
    )

    assert page1.status_code == 200
    assert len(page1.json()) == 2
    assert page1.json()[0]["observed_at"].startswith("2026-01-01T12:30")
    # Equal observed timestamps are ordered by recorded_at descending.
    assert page1.json()[1]["observed_at"].startswith("2026-01-01T12:20")
    assert page2.status_code == 200
    assert len(page2.json()) == 2
    assert len(filtered.json()) == 3
    assert all(
        "12:10" <= row["observed_at"][11:16] <= "12:20"
        for row in filtered.json()
    )


async def test_invalid_pagination_and_date_ranges_are_rejected(client):
    listing_id = uuid4()
    assert (
        await client.get(f"/api/v1/price-history/listing/{listing_id}?limit=0")
    ).status_code == 422
    assert (
        await client.get(f"/api/v1/price-history/listing/{listing_id}?skip=-1")
    ).status_code == 422
    naive = await client.get(
        f"/api/v1/price-history/listing/{listing_id}?from=2026-01-01T00:00:00"
    )
    assert naive.status_code == 422
    reversed_range = await client.get(
        f"/api/v1/price-history/listing/{listing_id}"
        "?from=2026-01-02T00:00:00Z&to=2026-01-01T00:00:00Z"
    )
    assert reversed_range.status_code == 422


async def test_manual_creation_uses_explicit_provenance_and_exact_decimal(
    client, product, curator_headers
):
    listing = await _listing(client, curator_headers, product)
    response = await client.post(
        "/api/v1/price-history/",
        json={
            "listing_id": listing["id"],
            "price": "10.10",
            "currency": "mad",
        },
        headers=curator_headers,
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["price"] == "10.10"
    assert body["currency"] == "MAD"
    assert body["source_kind"] == "manual"
    assert body["observed_at"]
    assert body["listing_reference"] == listing["id"]
    assert body["observation_key"]


async def test_duplicate_observation_is_idempotent(
    client, db_session, product, curator_headers
):
    listing_data = await _listing(client, curator_headers, product)
    listing = await db_session.get(ProductListing, UUID(listing_data["id"]))
    repository = PriceHistoryRepository(db_session)
    observed = datetime(2026, 1, 1, tzinfo=UTC)

    first = await repository.create_observation(
        listing,
        price=Decimal("10.00"),
        currency="MAD",
        observed_at=observed,
        source_kind=PriceSource.RETAILER_INGESTION,
        source_reference="observation-1",
    )
    second = await repository.create_observation(
        listing,
        price=Decimal("10.00"),
        currency="MAD",
        observed_at=observed,
        source_kind=PriceSource.RETAILER_INGESTION,
        source_reference="observation-1",
    )
    await db_session.commit()

    count = await db_session.scalar(
        select(func.count()).select_from(PriceHistory)
    )
    assert first.id == second.id
    assert count == 1


async def test_authorization_is_unchanged(client, user_a, product, curator_headers):
    listing = await _listing(client, curator_headers, product)
    _, user_headers = user_a

    assert (await _history(client, listing["id"])).status_code == 200
    anonymous = await client.post(
        "/api/v1/price-history/",
        json={"listing_id": listing["id"], "price": "1.00", "currency": "MAD"},
    )
    ordinary = await client.post(
        "/api/v1/price-history/",
        json={"listing_id": listing["id"], "price": "1.00", "currency": "MAD"},
        headers=user_headers,
    )
    assert anonymous.status_code == 401
    assert ordinary.status_code == 403
