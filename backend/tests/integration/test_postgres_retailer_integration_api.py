from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from app.api.dependencies import get_adapter_registry, get_session_factory
from app.domain.ingestion.extraction import RetailerExtraction
from app.domain.ingestion.fields import FieldExtraction
from app.domain.ingestion.search import SearchHit
from app.domain.money import Money
from app.integrations.retailer import AdapterRegistry
from app.main import app
from app.models import Retailer
from app.repositories import UserRepository
from app.schemas.retailer_integration import RetailerIngestResponse
from app.services.ingestion import IngestionResult, IngestionService
from tests.helpers import register_and_login

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

OBSERVED_AT = datetime(2026, 1, 1, tzinfo=UTC)


class FakeAdapter:
    slug = "fake"

    def __init__(
        self, *, hits=(), extractions=None, search_error=None, fetch_errors=None
    ):
        self.hits = tuple(hits)
        self.extractions = extractions or {}
        self.search_error = search_error
        self.fetch_errors = fetch_errors or {}

    async def search(self, criteria, *, limit):
        if self.search_error is not None:
            raise self.search_error
        return self.hits[:limit]

    async def fetch(self, hit):
        if hit.url in self.fetch_errors:
            raise self.fetch_errors[hit.url]
        return self.extractions[hit.url]


def extraction(url: str, *, title="Samsung Galaxy S25") -> RetailerExtraction:
    return RetailerExtraction(
        source_url=url,
        retailer_sku=None,
        title=FieldExtraction.present(title),
        description=FieldExtraction.missing(),
        brand=FieldExtraction.present("Samsung"),
        gtin=FieldExtraction.missing(),
        mpn=FieldExtraction.missing(),
        model_attributes={},
        price=FieldExtraction.present(Money(Decimal("100.00"), "MAD")),
        currency=FieldExtraction.present("MAD"),
        availability=FieldExtraction.present("in_stock"),
        images=FieldExtraction.missing(),
        observed_at=OBSERVED_AT,
        raw_payload={"title": title},
    )


async def _retailer(session_factory, adapter_slug="fake") -> Retailer:
    async with session_factory() as session:
        retailer = Retailer(
            name=f"retailer-{uuid4()}",
            is_active=True,
            adapter_slug=adapter_slug,
        )
        session.add(retailer)
        await session.commit()
        return retailer


async def _headers(client, db_session, role="user"):
    email = f"{role}-{uuid4()}@example.com"
    _, headers = await register_and_login(client, email)
    if role != "user":
        user = await UserRepository(db_session).get_by_email(email)
        user.role = role
        await db_session.commit()
    return headers


def _install_adapter(session_factory, adapter: FakeAdapter) -> None:
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_adapter_registry] = lambda: AdapterRegistry(
        {"fake": adapter}
    )


# --- Authorization --------------------------------------------------------


async def test_anonymous_search_is_unauthorized(client, session_factory):
    retailer = await _retailer(session_factory)
    _install_adapter(session_factory, FakeAdapter())

    response = await client.post(
        f"/api/v1/retailers/{retailer.id}/search",
        json={"query": "phone"},
    )

    assert response.status_code == 401


async def test_regular_user_can_search(client, db_session, session_factory):
    retailer = await _retailer(session_factory)
    _install_adapter(
        session_factory,
        FakeAdapter(hits=(SearchHit("https://example.com/p"),)),
    )
    headers = await _headers(client, db_session)

    response = await client.post(
        f"/api/v1/retailers/{retailer.id}/search",
        json={"query": "phone", "limit": 5},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["hits"][0]["url"] == "https://example.com/p"


async def test_regular_user_cannot_ingest(client, db_session, session_factory):
    retailer = await _retailer(session_factory)
    _install_adapter(session_factory, FakeAdapter())
    headers = await _headers(client, db_session)

    response = await client.post(
        f"/api/v1/retailers/{retailer.id}/ingest",
        json={
            "hits": [{"url": "https://example.com/p"}],
            "category": "electronics.smartphone",
        },
        headers=headers,
    )

    assert response.status_code == 403


@pytest.mark.parametrize("role", ["curator", "admin"])
async def test_curator_and_admin_can_ingest(client, db_session, session_factory, role):
    retailer = await _retailer(session_factory)
    url = "https://example.com/p"
    _install_adapter(
        session_factory,
        FakeAdapter(extractions={url: extraction(url)}),
    )
    headers = await _headers(client, db_session, role)

    response = await client.post(
        f"/api/v1/retailers/{retailer.id}/ingest",
        json={"hits": [{"url": url}], "category": "electronics.smartphone"},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    RetailerIngestResponse.model_validate(body)
    assert body["items"][0]["status"] == "succeeded"
    assert body["summary"] == {
        "total": 1,
        "succeeded": 1,
        "failed": 0,
        "in_progress": 0,
    }


# --- Validation and errors ------------------------------------------------


async def test_unknown_retailer_returns_404(client, db_session, session_factory):
    _install_adapter(session_factory, FakeAdapter())
    headers = await _headers(client, db_session)

    response = await client.post(
        f"/api/v1/retailers/{uuid4()}/search",
        json={"query": "phone"},
        headers=headers,
    )

    assert response.status_code == 404


async def test_retailer_without_adapter_returns_422(
    client, db_session, session_factory
):
    retailer = await _retailer(session_factory, adapter_slug=None)
    _install_adapter(session_factory, FakeAdapter())
    headers = await _headers(client, db_session)

    response = await client.post(
        f"/api/v1/retailers/{retailer.id}/search",
        json={"query": "phone"},
        headers=headers,
    )

    assert response.status_code == 422


async def test_unsupported_adapter_returns_422(client, db_session, session_factory):
    retailer = await _retailer(session_factory, adapter_slug="missing")
    _install_adapter(session_factory, FakeAdapter())
    headers = await _headers(client, db_session)

    response = await client.post(
        f"/api/v1/retailers/{retailer.id}/search",
        json={"query": "phone"},
        headers=headers,
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"query": "   "},
        {"query": "phone", "limit": 0},
        {"query": "phone", "limit": 101},
    ],
)
async def test_invalid_search_payloads(client, db_session, session_factory, payload):
    retailer = await _retailer(session_factory)
    _install_adapter(session_factory, FakeAdapter())
    headers = await _headers(client, db_session)

    response = await client.post(
        f"/api/v1/retailers/{retailer.id}/search",
        json=payload,
        headers=headers,
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"hits": [{"url": "not-a-url"}], "category": "electronics.smartphone"},
        {"hits": [{"url": "https://example.com/p"}], "category": "unknown.category"},
        {"hits": [], "category": "electronics.smartphone"},
        {
            "hits": [{"url": f"https://example.com/p{i}"} for i in range(11)],
            "category": "electronics.smartphone",
        },
    ],
)
async def test_invalid_ingest_payloads(client, db_session, session_factory, payload):
    retailer = await _retailer(session_factory)
    _install_adapter(session_factory, FakeAdapter())
    headers = await _headers(client, db_session, "curator")

    response = await client.post(
        f"/api/v1/retailers/{retailer.id}/ingest",
        json=payload,
        headers=headers,
    )

    assert response.status_code == 422


async def test_adapter_search_failure_returns_502(client, db_session, session_factory):
    retailer = await _retailer(session_factory)
    _install_adapter(session_factory, FakeAdapter(search_error=RuntimeError("network")))
    headers = await _headers(client, db_session)

    response = await client.post(
        f"/api/v1/retailers/{retailer.id}/search",
        json={"query": "phone"},
        headers=headers,
    )

    assert response.status_code == 502
    assert "network" not in response.text


# --- Partial success and sensitive fields ---------------------------------


async def test_ingest_partial_failure_and_safe_response(
    client, db_session, session_factory
):
    retailer = await _retailer(session_factory)
    good = "https://example.com/good"
    bad = "https://example.com/bad"
    _install_adapter(
        session_factory,
        FakeAdapter(
            extractions={good: extraction(good)},
            fetch_errors={bad: RuntimeError("secret adapter detail")},
        ),
    )
    headers = await _headers(client, db_session, "curator")

    response = await client.post(
        f"/api/v1/retailers/{retailer.id}/ingest",
        json={
            "hits": [{"url": bad}, {"url": good}],
            "category": "electronics.smartphone",
        },
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    statuses = {item["url"]: item["status"] for item in body["items"]}
    assert statuses[bad] == "failed"
    assert statuses[good] == "succeeded"
    assert body["summary"]["failed"] == 1
    assert body["summary"]["succeeded"] == 1
    assert "secret adapter detail" not in response.text

    for item in body["items"]:
        assert set(item) == {
            "url",
            "status",
            "listing_id",
            "product_id",
            "decision",
            "normalized",
            "matched",
            "error",
        }
        assert "worker_token" not in item
        assert "lease_expires_at" not in item
        assert "raw_payload" not in item


async def test_in_progress_result_is_preserved(
    client, db_session, session_factory, monkeypatch
):
    retailer = await _retailer(session_factory)
    url = "https://example.com/p"
    _install_adapter(
        session_factory,
        FakeAdapter(extractions={url: extraction(url)}),
    )
    headers = await _headers(client, db_session, "curator")

    async def in_progress(self, *args, **kwargs):
        return IngestionResult(
            uuid4(),
            uuid4(),
            None,
            None,
            "in_progress",
            False,
            False,
            "in_progress",
        )

    monkeypatch.setattr(IngestionService, "ingest", in_progress)

    response = await client.post(
        f"/api/v1/retailers/{retailer.id}/ingest",
        json={"hits": [{"url": url}], "category": "electronics.smartphone"},
        headers=headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["items"][0]["status"] == "in_progress"
    assert body["summary"]["in_progress"] == 1


async def test_openapi_documents_retailer_integration_routes(client):
    response = await client.get("/openapi.json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    search = paths["/api/v1/retailers/{retailer_id}/search"]["post"]
    ingest = paths["/api/v1/retailers/{retailer_id}/ingest"]["post"]

    assert search["security"]
    assert ingest["security"]
    assert search["responses"]["200"]["content"]["application/json"]["schema"]
    assert "502" in search["responses"]
    assert "403" in ingest["responses"]
    assert "requestBody" in ingest
