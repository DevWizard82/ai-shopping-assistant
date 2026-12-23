from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import func, select

from app.models import LandedCostEstimate
from app.services.landed_cost_insight import LandedCostInsightService

NOW = datetime.now(UTC)


def _iso(value):
    return value.isoformat()


async def _listing(client, headers, product, *, price="500.00", currency="MAD"):
    retailer = await client.post(
        "/api/v1/retailers/",
        json={"name": f"insight-retailer-{uuid4()}", "country_code": "FR"},
        headers=headers,
    )
    assert retailer.status_code == 201, retailer.text
    listing = await client.post(
        "/api/v1/listings/",
        json={
            "product_id": product["id"],
            "retailer_id": retailer.json()["id"],
            "title": "Insight target listing",
            "url": f"https://example.invalid/{uuid4()}",
            "price": price,
            "currency": currency,
        },
        headers=headers,
    )
    assert listing.status_code == 201, listing.text
    return listing.json()


async def _estimate(
    db_session,
    user_id,
    listing,
    *,
    status="complete",
    exact="1234.567890123456789",
    total="1234.57",
    customs="resolved",
    line_statuses=("known", "known"),
    created_at=None,
    fx_observed_at=None,
    destination="MA",
    hs_code="8517.13",
    origin="FR",
):
    created = created_at or NOW - timedelta(hours=1)
    fx_observed = fx_observed_at or NOW - timedelta(minutes=5)
    fx = {
        "base": "EUR",
        "quote": "MAD",
        "rate": "10.8500",
        "source": "test",
        "observed_at": _iso(fx_observed),
        "captured_at": _iso(NOW - timedelta(minutes=10)),
        "provider_id": "test-provider",
        "metadata": {},
    }
    lines = [
        {
            "component": f"component_{index}",
            "status": value,
            "amount": (
                {"amount": "10.00", "currency": "MAD"}
                if value == "known"
                else None
            ),
            "source_amount": None,
            "exchange_rate": None,
            "basis": None,
            "rate": None,
            "rule": None,
            "explanation": "fixture",
            "provenance": None,
        }
        for index, value in enumerate(line_statuses)
    ]
    input_snapshot = {
        "listing_id": listing["id"],
        "product_id": listing["product_id"],
        "retailer_id": listing["retailer_id"],
        "listing_title": listing["title"],
        "listing_url": listing["url"],
        "item_price": {"amount": listing["price"], "currency": listing["currency"]},
        "import_regime": "personal",
        "hs_code": hs_code,
        "country_of_origin": origin,
        "as_of": "2026-01-01",
        "logistics": [
            {
                "component": "international_shipping",
                "status": "known",
                "amount": {"amount": "50.00", "currency": "MAD"},
                "source": "fixture",
                "quote_reference": "Q-1",
                "observed_at": _iso(NOW - timedelta(minutes=5)),
                "shipment": (
                    {
                        "origin_country": "FR",
                        "destination_country": destination,
                        "origin_postal_code": None,
                        "destination_postal_code": "20000",
                        "shipment_date": None,
                    }
                    if destination
                    else None
                ),
                "explanation": "fixture shipping",
            }
        ],
    }
    calculation_snapshot = {
        "status": status,
        "is_complete": status == "complete",
        "display_currency": "MAD",
        "as_of": "2026-01-01",
        "item_price": {"amount": listing["price"], "currency": listing["currency"]},
        "known_subtotal": {"amount": exact, "currency": "MAD"},
        "estimated_subtotal": None,
        "exact_total": {"amount": exact, "currency": "MAD"},
        "total": {"amount": total, "currency": "MAD"},
        "calculator_version": "1",
        "rounding_scale": 2,
        "rounding_mode": "ROUND_HALF_UP",
        "lines": lines,
        "missing": [],
        "fx_snapshots": [fx],
        "fx_errors": [],
        "rule_references": [
            {
                "rule_id": "test.rule",
                "version": "1",
                "component": "customs_duty",
                "source": "https://example.invalid/rule",
            }
        ],
        "customs_resolution": {"status": customs, "reasons": []},
    }
    estimate = LandedCostEstimate(
        user_id=UUID(user_id),
        listing_id=UUID(listing["id"]),
        status=status,
        display_currency="MAD",
        item_price_amount=Decimal(listing["price"]),
        item_price_currency=listing["currency"],
        known_subtotal_amount=Decimal(exact),
        estimated_subtotal_amount=None,
        exact_total_amount=Decimal(exact),
        total_amount=Decimal(total),
        calculator_version="1",
        rounding_scale=2,
        rounding_mode="ROUND_HALF_UP",
        input_snapshot=input_snapshot,
        calculation_snapshot=calculation_snapshot,
        created_at=created,
        updated_at=created,
    )
    db_session.add(estimate)
    await db_session.commit()
    await db_session.refresh(estimate)
    return estimate


async def test_owner_can_get_available_insight(
    client, db_session, user_a, product, curator_headers
):
    user, headers = user_a
    listing = await _listing(client, curator_headers, product, price="500.00")
    estimate = await _estimate(db_session, user["id"], listing)

    response = await client.post(
        "/api/v1/landed-cost/insights",
        json={"estimate_id": str(estimate.id), "target_listing_id": listing["id"]},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "available"
    assert body["absence_reason"] is None
    assert body["estimate_id"] == str(estimate.id)
    assert body["listing_id"] == listing["id"]
    assert body["product_id"] == product["id"]
    assert body["listing_price"] == {"amount": "500.00", "currency": "MAD"}
    assert body["exact_total"] == {
        "amount": "1234.567890123456789",
        "currency": "MAD",
    }
    assert body["display_total"] == {"amount": "1234.57", "currency": "MAD"}
    assert body["difference_from_listing_price"] == {
        "amount": "734.567890123456789",
        "currency": "MAD",
    }
    assert body["comparability"]["status"] == "comparable"
    assert body["comparability"]["quantity_comparable"] is None
    assert body["fx_snapshots"][0]["rate"] == "10.8500"
    assert body["rule_references"][0]["rule_id"] == "test.rule"


async def test_other_user_and_admin_get_the_same_404(
    client, db_session, user_a, user_b, admin_headers, product, curator_headers
):
    user, _ = user_a
    _, other_headers = user_b
    listing = await _listing(client, curator_headers, product)
    estimate = await _estimate(db_session, user["id"], listing)
    unknown = str(uuid4())

    for estimate_id in (str(estimate.id), unknown):
        for headers in (other_headers, admin_headers):
            response = await client.post(
                "/api/v1/landed-cost/insights",
                json={
                    "estimate_id": estimate_id,
                    "target_listing_id": listing["id"],
                },
                headers=headers,
            )
            assert response.status_code == 404
            assert response.json() == {"detail": "Landed-cost estimate not found"}


async def test_signed_out_request_is_rejected(
    client, db_session, user_a, product, curator_headers
):
    user, _ = user_a
    listing = await _listing(client, curator_headers, product)
    estimate = await _estimate(db_session, user["id"], listing)

    response = await client.post(
        "/api/v1/landed-cost/insights",
        json={"estimate_id": str(estimate.id), "target_listing_id": listing["id"]},
    )

    assert response.status_code == 401


async def test_partial_estimate_is_unavailable_with_reasons(
    client, db_session, user_a, product, curator_headers
):
    user, headers = user_a
    listing = await _listing(client, curator_headers, product)
    estimate = await _estimate(
        db_session,
        user["id"],
        listing,
        status="partial",
        line_statuses=("known", "unknown"),
    )

    response = await client.post(
        "/api/v1/landed-cost/insights",
        json={"estimate_id": str(estimate.id), "target_listing_id": listing["id"]},
        headers=headers,
    )

    body = response.json()
    assert body["status"] == "unavailable"
    assert body["absence_reason"] == "comparability_rejected"
    reasons = set(body["comparability"]["reasons"])
    assert "estimate_not_complete" in reasons
    assert "unknown_line" in reasons
    assert body["exact_total"] is None
    assert body["display_total"] is None


async def test_listing_and_product_mismatch_is_rejected(
    client, db_session, user_a, product, curator_headers
):
    user, headers = user_a
    listing = await _listing(client, curator_headers, product)
    other_product = await client.post(
        "/api/v1/products/",
        json={"name": "Other product"},
        headers=curator_headers,
    )
    other_listing = await _listing(client, curator_headers, other_product.json())
    estimate = await _estimate(db_session, user["id"], listing)

    response = await client.post(
        "/api/v1/landed-cost/insights",
        json={
            "estimate_id": str(estimate.id),
            "target_listing_id": other_listing["id"],
        },
        headers=headers,
    )

    reasons = set(response.json()["comparability"]["reasons"])
    assert "listing_mismatch" in reasons
    assert "product_mismatch" in reasons


async def test_missing_destination_hs_and_origin_remain_missing(
    client, db_session, user_a, product, curator_headers
):
    user, headers = user_a
    listing = await _listing(client, curator_headers, product)
    estimate = await _estimate(
        db_session,
        user["id"],
        listing,
        destination=None,
        hs_code=None,
        origin=None,
    )

    response = await client.post(
        "/api/v1/landed-cost/insights",
        json={"estimate_id": str(estimate.id), "target_listing_id": listing["id"]},
        headers=headers,
    )

    reasons = set(response.json()["comparability"]["reasons"])
    assert "destination_missing" in reasons
    assert "hs_missing" in reasons
    assert "origin_missing" in reasons


async def test_stale_estimate_and_fx_are_rejected(
    client, db_session, user_a, product, curator_headers
):
    user, headers = user_a
    listing = await _listing(client, curator_headers, product)
    estimate = await _estimate(
        db_session,
        user["id"],
        listing,
        created_at=NOW - timedelta(days=2),
        fx_observed_at=NOW - timedelta(days=2),
    )

    response = await client.post(
        "/api/v1/landed-cost/insights",
        json={"estimate_id": str(estimate.id), "target_listing_id": listing["id"]},
        headers=headers,
    )

    reasons = set(response.json()["comparability"]["reasons"])
    assert "estimate_stale" in reasons
    assert "fx_stale" in reasons


async def test_missing_target_listing_is_404(
    client, db_session, user_a, product, curator_headers
):
    user, headers = user_a
    listing = await _listing(client, curator_headers, product)
    estimate = await _estimate(db_session, user["id"], listing)

    response = await client.post(
        "/api/v1/landed-cost/insights",
        json={"estimate_id": str(estimate.id), "target_listing_id": str(uuid4())},
        headers=headers,
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Product listing not found"}


async def test_client_cannot_override_persisted_facts(
    client, db_session, user_a, product, curator_headers
):
    user, headers = user_a
    listing = await _listing(client, curator_headers, product)
    estimate = await _estimate(db_session, user["id"], listing)

    response = await client.post(
        "/api/v1/landed-cost/insights",
        json={
            "estimate_id": str(estimate.id),
            "target_listing_id": listing["id"],
            "listing_price": "1.00",
            "currency": "EUR",
            "owner_id": str(uuid4()),
            "fx_rates": [],
            "customs": {},
        },
        headers=headers,
    )

    assert response.status_code == 422


async def test_request_does_not_mutate_or_recalculate_estimate(
    client, db_session, user_a, product, curator_headers
):
    user, headers = user_a
    listing = await _listing(client, curator_headers, product)
    estimate = await _estimate(db_session, user["id"], listing)
    before = estimate.calculation_snapshot
    count_before = await db_session.scalar(
        select(func.count()).select_from(LandedCostEstimate)
    )

    response = await client.post(
        "/api/v1/landed-cost/insights",
        json={"estimate_id": str(estimate.id), "target_listing_id": listing["id"]},
        headers=headers,
    )
    assert response.status_code == 200

    await db_session.refresh(estimate)
    count_after = await db_session.scalar(
        select(func.count()).select_from(LandedCostEstimate)
    )
    assert estimate.calculation_snapshot == before
    assert count_after == count_before


async def test_public_catalogue_does_not_leak_estimate(
    client, db_session, user_a, product, curator_headers
):
    user, _ = user_a
    listing = await _listing(client, curator_headers, product)
    estimate = await _estimate(db_session, user["id"], listing)

    product_response = await client.get(f"/api/v1/products/{product['id']}")
    offers_response = await client.get(f"/api/v1/products/{product['id']}/offers")

    assert str(estimate.id) not in product_response.text
    assert str(estimate.id) not in offers_response.text
    assert "1234.567890123456789" not in product_response.text
    assert "1234.567890123456789" not in offers_response.text


async def test_service_is_deterministic_with_fixed_clock(
    db_session, user_a, product, curator_headers, client
):
    user, _ = user_a
    listing = await _listing(client, curator_headers, product)
    estimate = await _estimate(db_session, user["id"], listing)
    service = LandedCostInsightService(db_session, clock=lambda: NOW)

    first = await service.get_insight(
        UUID(user["id"]), estimate.id, UUID(listing["id"])
    )
    second = await service.get_insight(
        UUID(user["id"]), estimate.id, UUID(listing["id"])
    )

    assert first == second
