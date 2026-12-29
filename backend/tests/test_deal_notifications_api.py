from decimal import Decimal
from uuid import uuid4


async def _create_listing(client, headers, product, price: str = "100.00"):
    retailer = await client.post(
        "/api/v1/retailers/",
        json={"name": f"deal-retailer-{uuid4()}", "country_code": "MA"},
        headers=headers,
    )
    assert retailer.status_code == 201, retailer.text

    listing = await client.post(
        "/api/v1/listings/",
        json={
            "product_id": product["id"],
            "retailer_id": retailer.json()["id"],
            "title": "Catalogue offer",
            "url": f"https://example.invalid/{uuid4()}",
            "price": price,
            "currency": "MAD",
        },
        headers=headers,
    )
    assert listing.status_code == 201, listing.text
    return listing.json()


async def test_price_drop_notifies_all_active_users(
    client, user_a, user_b, product, curator_headers
):
    _, headers_a = user_a
    _, headers_b = user_b
    listing = await _create_listing(client, curator_headers, product)

    price_update = await client.patch(
        f"/api/v1/listings/{listing['id']}",
        json={"price": "79.99"},
        headers=curator_headers,
    )
    assert price_update.status_code == 200, price_update.text

    response_a = await client.get("/api/v1/notifications/deals", headers=headers_a)
    assert response_a.status_code == 200, response_a.text
    body_a = response_a.json()
    assert body_a["total"] == 1
    assert body_a["unread_count"] == 1
    notification = body_a["items"][0]
    assert notification["product_id"] == product["id"]
    assert notification["product_name"] == product["name"]
    assert Decimal(notification["previous_price"]) == Decimal("100.00")
    assert Decimal(notification["current_price"]) == Decimal("79.99")
    assert notification["currency"] == "MAD"
    assert notification["is_read"] is False

    response_b = await client.get("/api/v1/notifications/deals", headers=headers_b)
    assert response_b.status_code == 200, response_b.text
    assert response_b.json()["total"] == 1
    assert response_b.json()["items"][0]["product_id"] == product["id"]
    assert response_b.json()["unread_count"] == 1


async def test_reading_deal_inbox_clears_only_current_users_badge(
    client, user_a, user_b, product, curator_headers
):
    _, headers_a = user_a
    _, headers_b = user_b
    listing = await _create_listing(client, curator_headers, product)
    await client.patch(
        f"/api/v1/listings/{listing['id']}",
        json={"price": "85.00"},
        headers=curator_headers,
    )

    marked = await client.patch(
        "/api/v1/notifications/deals/read", headers=headers_a
    )
    assert marked.status_code == 200, marked.text
    assert marked.json() == {"updated_count": 1}

    count = await client.get(
        "/api/v1/notifications/deals/unread-count", headers=headers_a
    )
    assert count.status_code == 200, count.text
    assert count.json() == {"unread_count": 0}

    listing_after = await client.get(
        "/api/v1/notifications/deals", headers=headers_a
    )
    assert listing_after.json()["items"][0]["is_read"] is True
    other_user_count = await client.get(
        "/api/v1/notifications/deals/unread-count", headers=headers_b
    )
    assert other_user_count.status_code == 200, other_user_count.text
    assert other_user_count.json() == {"unread_count": 1}


async def test_deal_notifications_require_authentication(client):
    response = await client.get("/api/v1/notifications/deals")
    assert response.status_code == 401


async def test_only_lower_prices_create_deal_notifications(
    client, user_a, product, curator_headers
):
    _, headers = user_a
    listing = await _create_listing(client, curator_headers, product)
    increase = await client.patch(
        f"/api/v1/listings/{listing['id']}",
        json={"price": "120.00"},
        headers=curator_headers,
    )
    assert increase.status_code == 200, increase.text
    empty = await client.get("/api/v1/notifications/deals", headers=headers)
    assert empty.json()["items"] == []

    drop = await client.patch(
        f"/api/v1/listings/{listing['id']}",
        json={"price": "90.00"},
        headers=curator_headers,
    )
    assert drop.status_code == 200, drop.text
    repeated = await client.patch(
        f"/api/v1/listings/{listing['id']}",
        json={"price": "90.00"},
        headers=curator_headers,
    )
    assert repeated.status_code == 200, repeated.text

    alerts = await client.get("/api/v1/notifications/deals", headers=headers)
    assert alerts.json()["total"] == 1
    assert Decimal(alerts.json()["items"][0]["previous_price"]) == Decimal("120.00")


async def test_mark_single_deal_notification_read_and_owner_scoped(
    client, user_a, user_b, product, curator_headers
):
    _, headers_a = user_a
    _, headers_b = user_b
    listing = await _create_listing(client, curator_headers, product)
    await client.patch(
        f"/api/v1/listings/{listing['id']}",
        json={"price": "90.00"},
        headers=curator_headers,
    )

    alerts = await client.get("/api/v1/notifications/deals", headers=headers_a)
    notif_id = alerts.json()["items"][0]["id"]

    # User B cannot mark User A's notification as read.
    forbidden = await client.patch(
        f"/api/v1/notifications/deals/{notif_id}/read",
        headers=headers_b,
    )
    assert forbidden.status_code == 404

    # User A marks their own notification as read.
    marked = await client.patch(
        f"/api/v1/notifications/deals/{notif_id}/read",
        headers=headers_a,
    )
    assert marked.status_code == 200
    assert marked.json()["updated_count"] == 1

    unread = await client.get(
        "/api/v1/notifications/deals/unread-count", headers=headers_a
    )
    assert unread.json()["unread_count"] == 0
