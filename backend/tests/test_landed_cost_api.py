from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.customs import PRODUCTION_RULE_REGISTRY
from app.domain.landed_cost import ExchangeRate
from app.fx import ExchangeRateProviderError, ManualExchangeRateProvider
from app.models import LandedCostEstimate
from app.repositories import LandedCostEstimateRepository
from app.schemas.landed_cost import LandedCostEstimateCreate
from app.services.landed_cost import LandedCostService

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


async def _create_listing(
    client,
    headers,
    product,
    *,
    price="1999.99",
    currency="MAD",
):
    retailer = await client.post(
        "/api/v1/retailers/",
        json={"name": f"landed-retailer-{uuid4()}", "country_code": "FR"},
        headers=headers,
    )
    assert retailer.status_code == 201, retailer.text
    listing = await client.post(
        "/api/v1/listings/",
        json={
            "product_id": product["id"],
            "retailer_id": retailer.json()["id"],
            "title": "Samsung Galaxy S25 offer",
            "url": f"https://example.invalid/{uuid4()}",
            "price": price,
            "currency": currency,
        },
        headers=headers,
    )
    assert listing.status_code == 201, listing.text
    return listing.json()


async def _create_estimate(client, headers, listing_id, **overrides):
    payload = {
        "listing_id": listing_id,
        "import_regime": "personal",
        "as_of": "2026-01-01",
        **overrides,
    }
    return await client.post(
        "/api/v1/landed-cost/estimates",
        json=payload,
        headers=headers,
    )


async def test_estimate_creation_requires_authentication(client):
    response = await client.post(
        "/api/v1/landed-cost/estimates",
        json={"listing_id": str(uuid4()), "import_regime": "personal"},
    )

    assert response.status_code == 401


async def test_missing_listing_returns_404(client, user_a):
    _, headers = user_a

    response = await _create_estimate(client, headers, str(uuid4()))

    assert response.status_code == 404


async def test_empty_customs_registry_produces_partial_estimate(
    client, user_a, product, curator_headers
):
    _, headers = user_a
    listing = await _create_listing(client, curator_headers, product)

    response = await _create_estimate(
        client,
        headers,
        listing["id"],
        shipping={
            "status": "known",
            "amount": "25.50",
            "currency": "MAD",
            "source": "test carrier",
        },
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "partial"
    assert body["total"] == {"amount": "2025.49", "currency": "MAD"}
    assert body["customs_resolution"]["status"] == "unsupported"

    duty = next(line for line in body["lines"] if line["component"] == "customs_duty")
    vat = next(line for line in body["lines"] if line["component"] == "import_vat")
    for line in (duty, vat):
        assert line["status"] == "unknown"
        assert line["amount"] is None
    assert {item["component"] for item in body["missing"]} >= {
        "customs_duty",
        "import_vat",
    }


async def test_estimate_retrieval_preserves_exact_decimals(
    client, user_a, product, curator_headers
):
    _, headers = user_a
    listing = await _create_listing(
        client, curator_headers, product, price="1999.99"
    )
    created = await _create_estimate(client, headers, listing["id"])
    assert created.status_code == 201

    response = await client.get(
        f"/api/v1/landed-cost/estimates/{created.json()['id']}",
        headers=headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["item_price"] == {"amount": "1999.99", "currency": "MAD"}
    assert body["total"] == {"amount": "1999.99", "currency": "MAD"}
    assert body["exact_total"] == {"amount": "1999.99", "currency": "MAD"}
    assert body["listing_title"] == "Samsung Galaxy S25 offer"
    assert body["product_id"] == product["id"]


async def test_estimate_ownership_isolation(
    client, user_a, user_b, product, curator_headers
):
    _, headers_a = user_a
    _, headers_b = user_b
    listing = await _create_listing(client, curator_headers, product)
    created = await _create_estimate(client, headers_a, listing["id"])
    estimate_id = created.json()["id"]

    forbidden = await client.get(
        f"/api/v1/landed-cost/estimates/{estimate_id}",
        headers=headers_b,
    )
    listed = await client.get(
        "/api/v1/landed-cost/estimates",
        headers=headers_b,
    )

    assert forbidden.status_code == 404
    assert listed.status_code == 200
    assert listed.json()["items"] == []


async def test_estimate_listing_is_owner_scoped_and_paginated(
    client, user_a, product, curator_headers
):
    _, headers = user_a
    listing = await _create_listing(client, curator_headers, product)
    for _ in range(3):
        response = await _create_estimate(client, headers, listing["id"])
        assert response.status_code == 201

    first = await client.get(
        "/api/v1/landed-cost/estimates?skip=0&limit=2", headers=headers
    )
    second = await client.get(
        "/api/v1/landed-cost/estimates?skip=2&limit=2", headers=headers
    )

    assert first.status_code == 200
    assert len(first.json()["items"]) == 2
    assert first.json()["skip"] == 0
    assert first.json()["limit"] == 2
    assert len(second.json()["items"]) == 1


async def test_client_cannot_supply_trusted_rates_or_totals(
    client, user_a, product, curator_headers
):
    _, headers = user_a
    listing = await _create_listing(client, curator_headers, product)

    with_total = await _create_estimate(
        client,
        headers,
        listing["id"],
        total={"amount": "1.00", "currency": "MAD"},
    )
    with_rates = await _create_estimate(
        client,
        headers,
        listing["id"],
        fx_rates=[{"base": "EUR", "quote": "MAD", "rate": "10.85"}],
    )

    assert with_total.status_code == 422
    assert with_rates.status_code == 422


async def test_unknown_and_estimated_logistics_keep_semantics(
    client, user_a, product, curator_headers
):
    _, headers = user_a
    listing = await _create_listing(client, curator_headers, product)

    unknown = await _create_estimate(
        client,
        headers,
        listing["id"],
        insurance={"status": "unknown", "explanation": "no insurance quote"},
    )
    estimated = await _create_estimate(
        client,
        headers,
        listing["id"],
        shipping={
            "status": "estimated",
            "amount": "10.00",
            "currency": "MAD",
            "source": "estimate",
        },
    )

    unknown_line = next(
        line
        for line in unknown.json()["lines"]
        if line["component"] == "insurance"
    )
    assert unknown_line["status"] == "unknown"
    assert unknown_line["amount"] is None
    assert unknown.json()["status"] == "partial"

    estimated_body = estimated.json()
    assert estimated_body["status"] == "partial"
    assert estimated_body["estimated_subtotal"] == {
        "amount": "10.00",
        "currency": "MAD",
    }


async def test_missing_fx_makes_estimate_unavailable(
    client, user_a, product, curator_headers
):
    _, headers = user_a
    listing = await _create_listing(
        client, curator_headers, product, price="100.00", currency="EUR"
    )

    response = await _create_estimate(client, headers, listing["id"])

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["total"] is None
    assert body["lines"][0]["status"] == "unknown"
    assert body["fx_errors"][0]["base"] == "EUR"
    assert body["fx_errors"][0]["quote"] == "MAD"
    assert "no exchange rate" in body["fx_errors"][0]["reason"]


async def test_historical_estimate_survives_listing_price_change(
    client, user_a, product, curator_headers
):
    _, headers = user_a
    listing = await _create_listing(
        client, curator_headers, product, price="100.00"
    )
    created = await _create_estimate(client, headers, listing["id"])
    estimate_id = created.json()["id"]

    updated = await client.patch(
        f"/api/v1/listings/{listing['id']}",
        json={"price": "500.00"},
        headers=curator_headers,
    )
    assert updated.status_code == 200

    response = await client.get(
        f"/api/v1/landed-cost/estimates/{estimate_id}",
        headers=headers,
    )
    assert response.json()["item_price"]["amount"] == "100.00"
    assert response.json()["total"]["amount"] == "100.00"
    assert response.json()["calculator_version"] == "1"


async def test_fresh_fx_snapshot_is_persisted(
    db_session, user_a, product, curator_headers, client
):
    user, _ = user_a
    listing = await _create_listing(
        client, curator_headers, product, price="100.00", currency="EUR"
    )
    provider = ManualExchangeRateProvider(
        (
            ExchangeRate(
                "EUR",
                "MAD",
                Decimal("10.85"),
                as_of=NOW - timedelta(minutes=5),
                source="test",
            ),
        )
    )
    service = LandedCostService(
        db_session,
        provider,
        rule_registry=PRODUCTION_RULE_REGISTRY,
        fx_max_age=timedelta(hours=1),
        clock=lambda: NOW,
    )
    data = LandedCostEstimateCreate(
        listing_id=listing["id"],
        import_regime="personal",
        as_of=NOW.date(),
    )

    estimate = await service.create_estimate(UUID(user["id"]), data)

    assert estimate.status == "partial"
    assert estimate.calculation_snapshot["lines"][0]["amount"] == {
        "amount": "1085.0000",
        "currency": "MAD",
    }
    assert estimate.calculation_snapshot["fx_snapshots"][0]["rate"] == "10.85"


async def test_provider_calls_happen_outside_db_transaction(
    db_session, user_a, product, curator_headers, client
):
    user, _ = user_a
    listing = await _create_listing(
        client, curator_headers, product, price="100.00", currency="EUR"
    )
    observed: list[bool] = []

    class ObservingProvider:
        async def get_rate(self, base, quote):
            observed.append(db_session.in_transaction())
            return ExchangeRate(
                base,
                quote,
                Decimal("10.85"),
                as_of=NOW - timedelta(minutes=5),
                source="test",
            )

    service = LandedCostService(
        db_session,
        ObservingProvider(),
        rule_registry=PRODUCTION_RULE_REGISTRY,
        fx_max_age=timedelta(hours=1),
        clock=lambda: NOW,
    )

    await service.create_estimate(
        UUID(user["id"]),
        LandedCostEstimateCreate(
            listing_id=listing["id"],
            import_regime="personal",
            as_of=NOW.date(),
        ),
    )

    assert observed == [False]


async def test_stale_fx_is_rejected_and_recorded(
    db_session, user_a, product, curator_headers, client
):
    user, _ = user_a
    listing = await _create_listing(
        client, curator_headers, product, price="100.00", currency="EUR"
    )
    provider = ManualExchangeRateProvider(
        (
            ExchangeRate(
                "EUR",
                "MAD",
                Decimal("10.85"),
                as_of=NOW - timedelta(hours=3),
                source="test",
            ),
        )
    )
    service = LandedCostService(
        db_session,
        provider,
        rule_registry=PRODUCTION_RULE_REGISTRY,
        fx_max_age=timedelta(hours=1),
        clock=lambda: NOW,
    )

    estimate = await service.create_estimate(
        UUID(user["id"]),
        LandedCostEstimateCreate(
            listing_id=listing["id"],
            import_regime="personal",
            as_of=NOW.date(),
        ),
    )

    assert estimate.status == "unavailable"
    assert estimate.calculation_snapshot["fx_errors"]
    assert "age" in estimate.calculation_snapshot["fx_errors"][0]["reason"]


async def test_provider_failure_is_not_an_unavailable_pair(
    db_session, user_a, product, curator_headers, client
):
    user, _ = user_a
    listing = await _create_listing(
        client, curator_headers, product, price="100.00", currency="EUR"
    )

    class FailingProvider:
        async def get_rate(self, base, quote):
            raise RuntimeError("boom")

    service = LandedCostService(
        db_session,
        FailingProvider(),
        rule_registry=PRODUCTION_RULE_REGISTRY,
        fx_max_age=timedelta(hours=1),
        clock=lambda: NOW,
    )

    with pytest.raises(ExchangeRateProviderError):
        await service.create_estimate(
            UUID(user["id"]),
            LandedCostEstimateCreate(
                listing_id=listing["id"],
                import_regime="personal",
                as_of=NOW.date(),
            ),
        )


async def test_persistence_failure_rolls_back(
    db_session, user_a, product, curator_headers, client, monkeypatch
):
    user, _ = user_a
    listing = await _create_listing(client, curator_headers, product)

    async def fail(self, estimate):
        raise RuntimeError("persistence failed")

    monkeypatch.setattr(LandedCostEstimateRepository, "create", fail)
    service = LandedCostService(
        db_session,
        ManualExchangeRateProvider(),
        rule_registry=PRODUCTION_RULE_REGISTRY,
        clock=lambda: NOW,
    )

    with pytest.raises(RuntimeError, match="persistence failed"):
        await service.create_estimate(
            UUID(user["id"]),
            LandedCostEstimateCreate(
                listing_id=listing["id"],
                import_regime="personal",
                as_of=NOW.date(),
            ),
        )

    count = await db_session.scalar(
        select(func.count()).select_from(LandedCostEstimate)
    )
    assert count == 0


def test_fx_settings_default_is_documented():
    assert settings.fx_max_age_seconds > 0
