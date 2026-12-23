from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.domain.ingestion.extraction import RetailerExtraction
from app.domain.ingestion.fields import FieldExtraction
from app.domain.ingestion.search import SearchCriteria, SearchHit
from app.domain.money import Money
from app.domain.normalization.text import NormalizedText
from app.integrations.retailer import AdapterRegistry, UnsupportedRetailerError
from app.models import (
    IngestionAttempt,
    ListingIngestionDecision,
    ProductListing,
    Retailer,
    RetailerObservation,
)
from app.services.ingestion import IngestionResult
from app.services.registries import UnsupportedCategoryError
from app.services.retailer_integration import (
    MAX_INGESTION_BATCH,
    RetailerAdapterNotConfiguredError,
    RetailerIntegrationService,
    RetailerNotFoundError,
    RetailerSearchError,
)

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


def extraction(
    url: str, *, title="Samsung Galaxy S25", price="100.00"
) -> RetailerExtraction:
    return RetailerExtraction(
        source_url=url,
        retailer_sku=None,
        title=FieldExtraction.present(title),
        description=FieldExtraction.missing(),
        brand=FieldExtraction.present("Samsung"),
        gtin=FieldExtraction.missing(),
        mpn=FieldExtraction.missing(),
        model_attributes={},
        price=FieldExtraction.present(Money(Decimal(price), "MAD")),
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


def _service(session_factory, adapter: FakeAdapter | None = None):
    registry = AdapterRegistry({"fake": adapter or FakeAdapter()})
    return RetailerIntegrationService(session_factory, registry)


async def _count(session_factory, model) -> int:
    async with session_factory() as session:
        return await session.scalar(select(func.count()).select_from(model))


# --- Resolution -----------------------------------------------------------


async def test_successful_retailer_resolution_and_search(session_factory):
    retailer = await _retailer(session_factory)
    hit = SearchHit("https://example.com/p?a=1")
    adapter = FakeAdapter(
        hits=(hit, SearchHit("HTTPS://Example.com/p?utm_source=x&a=1"))
    )
    service = _service(session_factory, adapter)

    results = await service.search(
        retailer.id,
        SearchCriteria(query=NormalizedText("phone")),
        limit=10,
    )

    assert results == (hit,)


async def test_missing_retailer(session_factory):
    service = _service(session_factory)

    with pytest.raises(RetailerNotFoundError):
        await service.search(uuid4(), _criteria())


async def test_retailer_without_adapter(session_factory):
    retailer = await _retailer(session_factory, adapter_slug=None)
    service = _service(session_factory)

    with pytest.raises(RetailerAdapterNotConfiguredError):
        await service.search(retailer.id, _criteria())


async def test_unsupported_adapter_slug(session_factory):
    retailer = await _retailer(session_factory, adapter_slug="missing")
    service = _service(session_factory)

    with pytest.raises(UnsupportedRetailerError):
        await service.search(retailer.id, _criteria())


async def test_search_failure_is_wrapped(session_factory):
    retailer = await _retailer(session_factory)
    service = _service(session_factory, FakeAdapter(search_error=RuntimeError("boom")))

    with pytest.raises(RetailerSearchError):
        await service.search(retailer.id, _criteria())


async def test_search_does_not_persist(session_factory):
    retailer = await _retailer(session_factory)
    hit = SearchHit("https://example.com/p")
    service = _service(session_factory, FakeAdapter(hits=(hit,)))

    await service.search(retailer.id, _criteria())

    assert await _count(session_factory, RetailerObservation) == 0
    assert await _count(session_factory, IngestionAttempt) == 0


# --- Ingestion ------------------------------------------------------------


async def test_fetch_and_ingestion_handoff(session_factory):
    retailer = await _retailer(session_factory)
    url = "https://example.com/p"
    service = _service(
        session_factory,
        FakeAdapter(extractions={url: extraction(url)}),
    )

    batch = await service.ingest_hits(
        retailer.id,
        (SearchHit(url),),
        category="electronics.smartphone",
    )

    assert batch.adapter_slug == "fake"
    assert len(batch.items) == 1
    assert batch.items[0].status == "succeeded"
    assert batch.items[0].result is not None
    assert await _count(session_factory, ProductListing) == 1
    assert await _count(session_factory, ListingIngestionDecision) == 1


async def test_fetch_failure_does_not_abort_the_batch(session_factory):
    retailer = await _retailer(session_factory)
    good = "https://example.com/good"
    bad = "https://example.com/bad"
    service = _service(
        session_factory,
        FakeAdapter(
            extractions={good: extraction(good)},
            fetch_errors={bad: RuntimeError("network")},
        ),
    )

    batch = await service.ingest_hits(
        retailer.id,
        (SearchHit(bad), SearchHit(good)),
        category="electronics.smartphone",
    )

    statuses = {item.url: item.status for item in batch.items}
    assert statuses[bad] == "failed"
    assert statuses[good] == "succeeded"
    assert batch.failed == 1
    assert batch.succeeded == 1
    assert await _count(session_factory, ProductListing) == 1


async def test_duplicate_urls_are_deduplicated(session_factory):
    retailer = await _retailer(session_factory)
    first = "https://example.com/p?a=1"
    second = "HTTPS://Example.com/p?a=1&utm_source=x"
    service = _service(
        session_factory,
        FakeAdapter(extractions={first: extraction(first)}),
    )

    batch = await service.ingest_hits(
        retailer.id,
        (SearchHit(first), SearchHit(second)),
        category="electronics.smartphone",
    )

    assert len(batch.items) == 1


async def test_batch_size_is_enforced_after_deduplication(session_factory):
    retailer = await _retailer(session_factory)
    hits = tuple(
        SearchHit(f"https://example.com/p{i}") for i in range(MAX_INGESTION_BATCH + 1)
    )
    service = _service(session_factory)

    with pytest.raises(ValueError, match="at most"):
        await service.ingest_hits(
            retailer.id,
            hits,
            category="electronics.smartphone",
        )


async def test_invalid_category_is_rejected(session_factory):
    retailer = await _retailer(session_factory)
    service = _service(session_factory)

    with pytest.raises(UnsupportedCategoryError):
        await service.ingest_hits(
            retailer.id,
            (SearchHit("https://example.com/p"),),
            category="unknown.category",
        )


async def test_correct_metadata_is_passed_to_ingestion(session_factory, monkeypatch):
    retailer = await _retailer(session_factory)
    url = "https://example.com/p"
    value = extraction(url)
    captured = {}

    async def fake_ingest(
        self,
        retailer_id,
        extraction_value,
        *,
        adapter_slug,
        processor_version,
        category,
        retry=False,
    ):
        captured.update(
            retailer_id=retailer_id,
            extraction=extraction_value,
            adapter_slug=adapter_slug,
            processor_version=processor_version,
            category=category,
        )
        return IngestionResult(
            uuid4(),
            uuid4(),
            uuid4(),
            uuid4(),
            "provisional",
            True,
            False,
            "succeeded",
        )

    monkeypatch.setattr(
        "app.services.retailer_integration.IngestionService.ingest",
        fake_ingest,
    )
    service = _service(session_factory, FakeAdapter(extractions={url: value}))

    await service.ingest_hits(
        retailer.id,
        (SearchHit(url),),
        category="electronics.smartphone",
    )

    assert captured["retailer_id"] == retailer.id
    assert captured["extraction"] is value
    assert captured["adapter_slug"] == "fake"
    assert captured["processor_version"] == "1"
    assert captured["category"] == "electronics.smartphone"


async def test_repeated_ingestion_is_idempotent(session_factory):
    retailer = await _retailer(session_factory)
    url = "https://example.com/p"
    service = _service(
        session_factory,
        FakeAdapter(extractions={url: extraction(url)}),
    )

    first = await service.ingest_hits(
        retailer.id, (SearchHit(url),), category="electronics.smartphone"
    )
    second = await service.ingest_hits(
        retailer.id, (SearchHit(url),), category="electronics.smartphone"
    )

    assert first.items[0].result is not None
    assert second.items[0].status == "succeeded"
    assert await _count(session_factory, ProductListing) == 1
    assert await _count(session_factory, ListingIngestionDecision) == 1


def _criteria():
    return SearchCriteria(query=NormalizedText("phone"))
