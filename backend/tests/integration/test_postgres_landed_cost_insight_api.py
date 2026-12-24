from datetime import timedelta

import pytest

from tests.test_landed_cost_insight_api import NOW, _estimate, _listing

pytestmark = [pytest.mark.integration, pytest.mark.postgres]


async def test_owner_available_insight_roundtrips_exact_decimals_in_postgres(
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
    assert body["exact_total"]["amount"] == "1234.567890123456789"
    assert body["display_total"]["amount"] == "1234.57"
    assert body["listing_price"]["amount"] == "500.00"
    assert body["fx_snapshots"][0]["rate"] == "10.8500"
    assert body["rule_references"][0]["version"] == "1"


async def test_other_user_gets_404_in_postgres(
    client, db_session, user_a, user_b, product, curator_headers
):
    user, _ = user_a
    _, other_headers = user_b
    listing = await _listing(client, curator_headers, product)
    estimate = await _estimate(db_session, user["id"], listing)

    response = await client.post(
        "/api/v1/landed-cost/insights",
        json={"estimate_id": str(estimate.id), "target_listing_id": listing["id"]},
        headers=other_headers,
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Landed-cost estimate not found"}


async def test_partial_and_stale_estimates_are_unavailable_in_postgres(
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
        created_at=NOW - timedelta(days=2),
        fx_observed_at=NOW - timedelta(days=2),
    )

    response = await client.post(
        "/api/v1/landed-cost/insights",
        json={"estimate_id": str(estimate.id), "target_listing_id": listing["id"]},
        headers=headers,
    )

    body = response.json()
    assert body["status"] == "unavailable"
    reasons = set(body["comparability"]["reasons"])
    assert {"estimate_not_complete", "unknown_line", "estimate_stale", "fx_stale"} <= reasons
