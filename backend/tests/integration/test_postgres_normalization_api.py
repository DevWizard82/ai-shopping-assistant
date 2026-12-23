from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.api.dependencies import get_cache
from app.cache.keys import PRODUCT_LIST_PREFIX, product_item
from app.domain.normalization.attribute_values import AttributeKey
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.main import app
from app.models import Product, ProductAttributeEvidence, ProductIdentifierClaim
from app.repositories import UserRepository
from app.repositories.attribute_evidence import AttributeEvidenceRepository
from app.schemas.normalization import NormalizationResultRead
from app.services.normalization import (
    ConcurrentNormalizationError,
    NormalizationService,
)
from tests.helpers import register_and_login

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

GTIN_A = "4006381333931"


class RecordingCache:
    def __init__(self):
        self.calls = []

    async def get(self, key):
        return None

    async def set(self, key, value, ttl=None):
        return None

    async def delete(self, *keys):
        self.calls.append(("delete", keys))

    async def delete_prefix(self, prefix):
        self.calls.append(("delete_prefix", prefix))


async def _create_product(db_session, **overrides) -> dict:
    payload = {
        "name": "Samsung Galaxy S25",
        "brand": "Samsung",
        "category": "electronics.smartphone",
        "attributes": {},
    }
    payload.update(overrides)

    product = Product(**payload)
    db_session.add(product)
    await db_session.commit()
    return {
        "id": str(product.id),
        "name": product.name,
        "brand": product.brand,
        "category": product.category,
        "attributes": product.attributes,
    }


async def _user_with_role(client, db_session, role: str, email: str | None = None):
    email = email or f"{role}-{uuid4()}@example.com"
    user, headers = await register_and_login(client, email)
    stored = await UserRepository(db_session).get_by_email(email)
    stored.role = role
    await db_session.commit()
    return user, headers


async def _non_raising_client() -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    )


# --- Authorization --------------------------------------------------------


async def test_anonymous_request_is_unauthorized(client):
    response = await client.post(f"/api/v1/products/{uuid4()}/normalize")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_ordinary_user_is_forbidden(
    client,
    db_session,
):
    _, headers = await register_and_login(client, "user@example.com")
    product = await _create_product(db_session)

    response = await client.post(
        f"/api/v1/products/{product['id']}/normalize", headers=headers
    )

    assert response.status_code == 403


async def test_curator_can_normalize(client, db_session):
    _, headers = await _user_with_role(client, db_session, "curator")
    product = await _create_product(db_session)

    response = await client.post(
        f"/api/v1/products/{product['id']}/normalize", headers=headers
    )

    assert response.status_code == 200, response.text
    body = NormalizationResultRead.model_validate(response.json())
    assert body.product_id == UUID(product["id"])
    assert body.generation == 1
    assert body.rules_rank == 1


async def test_admin_can_normalize(client, db_session):
    _, headers = await _user_with_role(client, db_session, "admin")
    product = await _create_product(db_session)

    response = await client.post(
        f"/api/v1/products/{product['id']}/normalize", headers=headers
    )

    assert response.status_code == 200, response.text


# --- Successful normalization --------------------------------------------


async def test_normalization_persists_and_invalidates_cache(client, db_session):
    cache = RecordingCache()
    app.dependency_overrides[get_cache] = lambda: cache

    _, headers = await _user_with_role(client, db_session, "curator")
    product = await _create_product(
        db_session,
        brand="Samsung",
        attributes={"identifiers": [{"scheme": "gtin", "value": GTIN_A}]},
    )
    product_id = UUID(product["id"])

    response = await client.post(
        f"/api/v1/products/{product_id}/normalize", headers=headers
    )

    assert response.status_code == 200, response.text
    body = NormalizationResultRead.model_validate(response.json())
    assert body.gtin_claim_count == 1
    assert body.attribute_keys == ["brand"]
    assert ("delete", (product_item(product_id),)) in cache.calls
    assert ("delete_prefix", PRODUCT_LIST_PREFIX) in cache.calls

    assert (
        await db_session.scalar(
            select(Product.normalization_generation).where(Product.id == product_id)
        )
        == 1
    )
    attributes = await AttributeEvidenceRepository(db_session).load_active(
        product_id, SMARTPHONE_REGISTRY
    )
    assert attributes.require(AttributeKey("brand")).value is not None
    assert (
        await db_session.scalar(
            select(func.count())
            .select_from(ProductIdentifierClaim)
            .where(ProductIdentifierClaim.product_id == product_id)
        )
        == 1
    )


# --- Error handling -------------------------------------------------------


async def test_unknown_product_returns_404(client, db_session):
    _, headers = await _user_with_role(client, db_session, "curator")

    response = await client.post(
        f"/api/v1/products/{uuid4()}/normalize", headers=headers
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Product not found"}


async def test_unsupported_category_returns_422(client, db_session):
    _, headers = await _user_with_role(client, db_session, "curator")
    product = await _create_product(db_session, category="apparel.clothing")

    response = await client.post(
        f"/api/v1/products/{product['id']}/normalize", headers=headers
    )

    assert response.status_code == 422


async def test_cas_conflict_returns_409(client, db_session, monkeypatch):
    _, headers = await _user_with_role(client, db_session, "curator")
    product = await _create_product(db_session)

    async def conflicting(
        self, product_id, observed_generation, rules_rank, normalization_version
    ):
        raise ConcurrentNormalizationError(product_id, 0, 1)

    monkeypatch.setattr(NormalizationService, "_activate", conflicting)

    response = await client.post(
        f"/api/v1/products/{product['id']}/normalize", headers=headers
    )

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["observed_generation"] == 0
    assert detail["current_generation"] == 1


async def test_rank_downgrade_returns_403(client, db_session):
    _, headers = await _user_with_role(client, db_session, "curator")
    product = await _create_product(db_session)
    stored = await db_session.get(Product, UUID(product["id"]))
    stored.normalization_generation = 1
    stored.normalization_rules_rank = 2
    await db_session.commit()

    response = await client.post(
        f"/api/v1/products/{product['id']}/normalize", headers=headers
    )

    assert response.status_code == 403


async def test_internal_error_does_not_leak_details(client, db_session, monkeypatch):
    _, headers = await _user_with_role(client, db_session, "curator")
    product = await _create_product(db_session)

    async def failing(
        self, product_id, observed_generation, rules_rank, normalization_version
    ):
        raise RuntimeError("secret sql detail")

    monkeypatch.setattr(NormalizationService, "_activate", failing)

    async with await _non_raising_client() as local:
        response = await local.post(
            f"/api/v1/products/{product['id']}/normalize", headers=headers
        )

    assert response.status_code == 500
    assert "secret sql detail" not in response.text


async def test_failed_normalization_rolls_back(client, db_session, monkeypatch):
    _, headers = await _user_with_role(client, db_session, "curator")
    product = await _create_product(db_session)
    product_id = UUID(product["id"])

    async def failing_record(*args, **kwargs):
        raise RuntimeError("attribute failure")

    monkeypatch.setattr(AttributeEvidenceRepository, "record", failing_record)

    async with await _non_raising_client() as local:
        response = await local.post(
            f"/api/v1/products/{product_id}/normalize", headers=headers
        )

    assert response.status_code == 500
    assert (
        await db_session.scalar(
            select(Product.normalization_generation).where(Product.id == product_id)
        )
        == 0
    )
    assert (
        await db_session.scalar(
            select(func.count())
            .select_from(ProductAttributeEvidence)
            .where(ProductAttributeEvidence.product_id == product_id)
        )
        == 0
    )


# --- Compatibility --------------------------------------------------------


async def test_existing_product_routes_and_public_writes_remain(
    client,
    db_session,
):
    product = await _create_product(db_session)

    response = await client.get(f"/api/v1/products/{product['id']}")

    assert response.status_code == 200


async def test_client_cannot_control_version_rank_or_recovery(client, db_session):
    _, headers = await _user_with_role(client, db_session, "curator")
    product = await _create_product(db_session)

    response = await client.post(
        f"/api/v1/products/{product['id']}/normalize",
        json={
            "normalization_version": "999",
            "rules_rank": 99,
            "allow_downgrade": True,
            "recovery_reason": "client request",
        },
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = NormalizationResultRead.model_validate(response.json())
    assert body.normalization_version == "1"
    assert body.rules_rank == 1
    assert body.generation == 1
