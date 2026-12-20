from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeValue,
    CategoricalValue,
    InvalidAttributeValue,
)
from app.domain.normalization.identifiers import Gtin, GtinRole, Mpn
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit
from app.domain.normalization.values import Evidence, SourceKind, SourceRef, ValueState
from app.models import (
    Product,
    ProductAttributeEvidence,
    ProductIdentifierClaim,
    ProductListing,
    Retailer,
)
from app.repositories.attribute_evidence import AttributeEvidenceRepository
from app.repositories.product_identifier import ProductIdentifierRepository

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

GTIN_A = "4006381333931"


def _source() -> SourceRef:
    return SourceRef(SourceKind.PRODUCT_FIELD, "test")


async def _product(
    session, *, name="Samsung Galaxy S25", brand="Samsung", status="active"
):
    product = Product(
        name=name,
        brand=brand,
        category="electronics.smartphone",
        attributes={},
        status=status,
        normalization_version="1",
        normalized_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    session.add(product)
    await session.flush()
    return product


async def _attribute(session, product, key, value, state=ValueState.EXPLICIT):
    generation = (
        None if state is ValueState.MANUAL else product.normalization_generation
    )
    await AttributeEvidenceRepository(session).record(
        product.id,
        Evidence(value=value, state=state, source=_source()),
        generation=generation,
        normalization_version="1",
    )


async def _gtin(session, product, code=GTIN_A, role=GtinRole.UNIT):
    repository = ProductIdentifierRepository(session)
    claim_id = await repository.upsert_gtin_claim(
        product.id,
        Gtin.parse(code),
        role,
        is_valid=True,
        normalization_version="1",
        generation=product.normalization_generation,
    )
    await repository.record_evidence(
        claim_id,
        state=ValueState.EXPLICIT,
        source=_source(),
        generation=product.normalization_generation,
    )


async def _mpn(session, product, value="SM-S938B", scope="samsung"):
    repository = ProductIdentifierRepository(session)
    claim_id = await repository.upsert_mpn_claim(
        product.id,
        Mpn(value, scope),
        is_valid=True,
        normalization_version="1",
        generation=product.normalization_generation,
    )
    await repository.record_evidence(
        claim_id,
        state=ValueState.EXPLICIT,
        source=_source(),
        generation=product.normalization_generation,
    )


async def _retailer(session, name="Atlas Electro", country="MA"):
    retailer = Retailer(name=f"{name}-{uuid4()}", country_code=country, is_active=True)
    session.add(retailer)
    await session.flush()
    return retailer


async def _listing(session, product, retailer, price="100.00", currency="MAD"):
    listing = ProductListing(
        product_id=product.id,
        retailer_id=retailer.id,
        title="Offer",
        url=f"https://example.com/{uuid4()}",
        price=Decimal(price),
        currency=currency,
        external_id=f"SKU-{uuid4()}",
    )
    session.add(listing)
    await session.flush()
    return listing


def _attribute_by_key(body, key):
    return next(item for item in body["attributes"] if item["key"] == key)


async def test_normalized_detail_and_value_states(client, db_session):
    product = await _product(db_session)
    await _attribute(
        db_session,
        product,
        "brand",
        AttributeValue(AttributeKey("brand"), (NormalizedText("Samsung"),)),
    )
    await _attribute(
        db_session,
        product,
        "storage",
        AttributeValue(AttributeKey("storage"), (Quantity(Decimal(256), Unit.GB),)),
        ValueState.EXTRACTED,
    )
    await _attribute(
        db_session,
        product,
        "color",
        AttributeValue(
            AttributeKey("color"), (CategoricalValue("color", "black", "Noir"),)
        ),
        ValueState.MANUAL,
    )
    await _attribute(
        db_session,
        product,
        "wifi",
        InvalidAttributeValue(AttributeKey("wifi"), "??", "unknown"),
        ValueState.UNKNOWN,
    )
    await _attribute(
        db_session,
        product,
        "sim_configuration",
        InvalidAttributeValue(AttributeKey("sim_configuration"), "a or b", "ambiguous"),
        ValueState.AMBIGUOUS,
    )
    await _attribute(
        db_session,
        product,
        "ram",
        AttributeValue(AttributeKey("ram"), (Quantity(Decimal(8), Unit.GB),)),
    )
    await _attribute(
        db_session,
        product,
        "ram",
        AttributeValue(AttributeKey("ram"), (Quantity(Decimal(12), Unit.GB),)),
    )
    await _gtin(db_session, product)
    await _mpn(db_session, product)
    await db_session.commit()

    response = await client.get(f"/api/v1/products/{product.id}/normalized")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == str(product.id)
    assert body["status"] == "active"
    assert body["normalization"]["version"] == "1"
    assert body["normalization"]["generation"] == product.normalization_generation

    assert _attribute_by_key(body, "brand")["state"] == "explicit"
    assert _attribute_by_key(body, "storage")["state"] == "extracted"
    assert _attribute_by_key(body, "color")["state"] == "manual"
    assert _attribute_by_key(body, "wifi")["state"] == "unknown"
    assert _attribute_by_key(body, "sim_configuration")["state"] == "ambiguous"
    conflicting = _attribute_by_key(body, "ram")
    assert conflicting["state"] == "conflicting"
    assert conflicting["values"] == []
    assert len(conflicting["candidates"]) == 2
    assert _attribute_by_key(body, "model")["state"] == "missing"

    identifiers = {(item["scheme"], item["value"]) for item in body["identifiers"]}
    assert ("gtin", Gtin.parse(GTIN_A).canonical) in identifiers
    assert ("mpn", "SM-S938B") in identifiers
    mpn = next(item for item in body["identifiers"] if item["scheme"] == "mpn")
    assert mpn["manufacturer_scope"] == "samsung"

    for key in ("evidence", "worker_token", "lease_expires_at", "raw_payload"):
        assert key not in response.text


async def test_provisional_status_is_exposed(client, db_session):
    product = await _product(db_session, status="provisional")
    await db_session.commit()

    response = await client.get(f"/api/v1/products/{product.id}/normalized")

    assert response.status_code == 200
    assert response.json()["status"] == "provisional"


async def test_unknown_product_is_404(client):
    response = await client.get(f"/api/v1/products/{uuid4()}/normalized")

    assert response.status_code == 404


async def test_offers_response_and_pagination(client, db_session):
    product = await _product(db_session)
    retailer = await _retailer(db_session)
    await _listing(db_session, product, retailer, price="20.50")
    await _listing(db_session, product, retailer, price="10.00")
    await db_session.commit()

    response = await client.get(
        f"/api/v1/products/{product.id}/offers", params={"skip": 0, "limit": 1}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 2
    assert body["skip"] == 0
    assert body["limit"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["price"] == "10.00"
    assert body["items"][0]["currency"] == "MAD"
    assert body["items"][0]["retailer"]["country_code"] == "MA"
    assert "external_id" not in body["items"][0]


async def test_product_without_listings_has_empty_offers(client, db_session):
    product = await _product(db_session)
    await db_session.commit()

    response = await client.get(f"/api/v1/products/{product.id}/offers")

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "skip": 0, "limit": 20}


async def test_catalogue_filters_and_deterministic_paging(client, db_session):
    samsung_phone = await _product(db_session, name="Samsung Phone", brand="Samsung")
    apple_phone = await _product(db_session, name="Apple Phone", brand="Apple")
    provisional = await _product(
        db_session, name="Samsung Draft", brand="Samsung", status="provisional"
    )
    retailer = await _retailer(db_session)
    await _listing(db_session, samsung_phone, retailer)
    await db_session.commit()

    category = await client.get(
        "/api/v1/products/", params={"category": "ELECTRONICS.SMARTPHONE"}
    )
    brand = await client.get("/api/v1/products/", params={"brand": "Samsung"})
    status = await client.get("/api/v1/products/", params={"status": "provisional"})
    by_retailer = await client.get(
        "/api/v1/products/", params={"retailer_id": str(retailer.id)}
    )
    search = await client.get("/api/v1/products/", params={"q": "Apple"})
    page = await client.get("/api/v1/products/", params={"skip": 0, "limit": 2})

    assert {item["id"] for item in category.json()} == {
        str(samsung_phone.id),
        str(apple_phone.id),
        str(provisional.id),
    }
    assert {item["id"] for item in brand.json()} == {
        str(samsung_phone.id),
        str(provisional.id),
    }
    assert [item["id"] for item in status.json()] == [str(provisional.id)]
    assert [item["id"] for item in by_retailer.json()] == [str(samsung_phone.id)]
    assert [item["id"] for item in search.json()] == [str(apple_phone.id)]
    assert len(page.json()) == 2


async def test_reads_are_public_and_do_not_write(client, db_session, session_factory):
    product = await _product(db_session)
    await _attribute(
        db_session,
        product,
        "brand",
        AttributeValue(AttributeKey("brand"), (NormalizedText("Samsung"),)),
    )
    await db_session.commit()
    generation = product.normalization_generation

    detail = await client.get(f"/api/v1/products/{product.id}/normalized")
    offers = await client.get(f"/api/v1/products/{product.id}/offers")

    assert detail.status_code == 200
    assert offers.status_code == 200

    async with session_factory() as check:
        stored_generation = await check.scalar(
            select(Product.normalization_generation).where(Product.id == product.id)
        )
        evidence_count = await check.scalar(
            select(func.count()).select_from(ProductAttributeEvidence)
        )
        identifier_count = await check.scalar(
            select(func.count()).select_from(ProductIdentifierClaim)
        )
    assert stored_generation == generation
    assert evidence_count == 1
    assert identifier_count == 0
