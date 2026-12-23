from types import MappingProxyType
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.api.dependencies import get_cache
from app.domain.normalization.attributes import AttributeRegistry
from app.main import app
from app.models import (
    Product,
    ProductAttributeEvidence,
    ProductIdentifierClaim,
    ProductIdentifierObservation,
)
from app.repositories import UserRepository
from app.schemas.matching import ProductMatchResultRead
from app.services import registries
from app.services.matching import MatchingService
from app.services.normalization import NormalizationService
from tests.helpers import register_and_login

pytestmark = [pytest.mark.integration, pytest.mark.postgres]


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


async def _normalized_product(
    client: AsyncClient,
    db_session,
    *,
    storage_gb: int = 256,
    brand: str = "Samsung",
    model: str = "S25",
    extra_attributes: dict | None = None,
) -> dict:
    attributes = {"model": model, "storage": f"{storage_gb} GB"}
    if extra_attributes:
        attributes.update(extra_attributes)
    product = await _create_product(db_session, brand=brand, attributes=attributes)
    await NormalizationService(db_session).normalize_product(UUID(product["id"]))
    return product


async def _matching_headers(client, db_session, role: str = "user"):
    email = f"{role}-{uuid4()}@example.com"
    _, headers = await register_and_login(client, email)
    if role != "user":
        stored = await UserRepository(db_session).get_by_email(email)
        stored.role = role
        await db_session.commit()
    return headers


async def _match(client, headers, left_id, right_id):
    return await client.post(
        "/api/v1/matching/product",
        json={
            "left_product_id": str(left_id),
            "right_product_id": str(right_id),
        },
        headers=headers,
    )


# --- Authorization --------------------------------------------------------


async def test_anonymous_request_is_unauthorized(client):
    response = await client.post(
        "/api/v1/matching/product",
        json={"left_product_id": str(uuid4()), "right_product_id": str(uuid4())},
    )

    assert response.status_code == 401


@pytest.mark.parametrize("role", ["user", "curator", "admin"])
async def test_authenticated_roles_can_match(client, db_session, role):
    headers = await _matching_headers(client, db_session, role)
    left = await _normalized_product(client, db_session)
    right = await _normalized_product(client, db_session)

    response = await _match(client, headers, left["id"], right["id"])

    assert response.status_code == 200, response.text


async def test_inactive_user_is_rejected(client, db_session):
    email = "inactive-matching@example.com"
    _, headers = await register_and_login(client, email)
    user = await UserRepository(db_session).get_by_email(email)
    user.is_active = False
    await db_session.commit()

    response = await _match(client, headers, uuid4(), uuid4())

    assert response.status_code == 401


# --- Matching behavior ----------------------------------------------------


async def test_same_family_same_variant(client, db_session):
    headers = await _matching_headers(client, db_session)
    specs = {
        "ram": "8 GB",
        "color": "black",
        "sim_configuration": "nano_sim",
    }
    left = await _normalized_product(
        client, db_session, storage_gb=256, extra_attributes=specs
    )
    right = await _normalized_product(
        client, db_session, storage_gb=256, extra_attributes=specs
    )

    response = await _match(client, headers, left["id"], right["id"])

    assert response.status_code == 200, response.text
    body = ProductMatchResultRead.model_validate(response.json())
    assert body.relation.value == "same_product"
    assert body.variant is not None
    assert body.variant.outcome.value == "match"


async def test_same_family_different_variants(client, db_session):
    headers = await _matching_headers(client, db_session)
    left = await _normalized_product(client, db_session, storage_gb=256)
    right = await _normalized_product(client, db_session, storage_gb=512)

    response = await _match(client, headers, left["id"], right["id"])

    body = ProductMatchResultRead.model_validate(response.json())
    assert body.relation.value == "same_family_different_variant"


async def test_different_families(client, db_session):
    headers = await _matching_headers(client, db_session)
    left = await _normalized_product(client, db_session, brand="Samsung")
    right = await _normalized_product(client, db_session, brand="Apple")

    response = await _match(client, headers, left["id"], right["id"])

    body = ProductMatchResultRead.model_validate(response.json())
    assert body.relation.value == "different_family"
    assert body.variant is None


async def test_different_supported_categories_are_different_family(
    client, db_session, monkeypatch
):
    expanded = dict(registries.CATEGORY_REGISTRIES)
    expanded["apparel.clothing"] = AttributeRegistry("apparel.clothing", ())
    monkeypatch.setattr(registries, "CATEGORY_REGISTRIES", MappingProxyType(expanded))

    headers = await _matching_headers(client, db_session)
    left = await _create_product(db_session)
    right = await _create_product(
        db_session,
        name="Cotton shirt",
        brand=None,
        category="apparel.clothing",
        attributes={},
    )

    response = await _match(client, headers, left["id"], right["id"])

    body = ProductMatchResultRead.model_validate(response.json())
    assert body.relation.value == "different_family"


async def test_insufficient_evidence_is_uncertain(client, db_session):
    headers = await _matching_headers(client, db_session)
    left = await _create_product(db_session, brand=None, attributes={})
    right = await _create_product(db_session, brand=None, attributes={})

    response = await _match(client, headers, left["id"], right["id"])

    body = ProductMatchResultRead.model_validate(response.json())
    assert body.relation.value == "uncertain"


async def test_missing_product_returns_404(client, db_session):
    headers = await _matching_headers(client, db_session)
    product = await _normalized_product(client, db_session)

    response = await _match(client, headers, product["id"], uuid4())

    assert response.status_code == 404


async def test_unsupported_category_returns_422(client, db_session):
    headers = await _matching_headers(client, db_session)
    left = await _normalized_product(client, db_session)
    right = await _create_product(db_session, category="apparel.clothing")

    response = await _match(client, headers, left["id"], right["id"])

    assert response.status_code == 422


async def test_internal_error_is_safe(client, db_session, monkeypatch):
    headers = await _matching_headers(client, db_session)
    left = await _normalized_product(client, db_session)
    right = await _normalized_product(client, db_session)

    async def failing(*args, **kwargs):
        raise RuntimeError("secret sql detail")

    monkeypatch.setattr(MatchingService, "match_products", failing)

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as local:
        response = await _match(local, headers, left["id"], right["id"])

    assert response.status_code == 500
    assert "secret sql detail" not in response.text


# --- Read-only guarantees -------------------------------------------------


async def test_matching_is_read_only(client, db_session, session_factory):
    headers = await _matching_headers(client, db_session)
    left = await _normalized_product(client, db_session)
    right = await _normalized_product(client, db_session)
    left_id = UUID(left["id"])

    product_before = await db_session.get(Product, left_id)
    generation_before = product_before.normalization_generation
    rank_before = product_before.normalization_rules_rank
    name_before = product_before.name

    async def counts():
        return (
            await db_session.scalar(
                select(func.count()).select_from(ProductAttributeEvidence)
            ),
            await db_session.scalar(
                select(func.count()).select_from(ProductIdentifierClaim)
            ),
            await db_session.scalar(
                select(func.count()).select_from(ProductIdentifierObservation)
            ),
        )

    counts_before = await counts()

    cache = RecordingCache()
    app.dependency_overrides[get_cache] = lambda: cache

    unrelated = Product(name="Unrelated pending", attributes={})
    db_session.add(unrelated)
    await db_session.flush()

    response = await _match(client, headers, left["id"], right["id"])
    assert response.status_code == 200

    counts_after = await counts()
    product_after = await db_session.get(Product, left_id)

    assert counts_after == counts_before
    assert product_after.normalization_generation == generation_before
    assert product_after.normalization_rules_rank == rank_before
    assert product_after.name == name_before
    assert cache.calls == []

    # The matching request used another session and did not commit this one.
    await db_session.rollback()
    async with session_factory() as checker:
        assert (
            await checker.scalar(
                select(func.count())
                .select_from(Product)
                .where(Product.name == "Unrelated pending")
            )
            == 0
        )
