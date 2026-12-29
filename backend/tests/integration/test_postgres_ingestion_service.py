import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import func, select, update

from app.domain.ingestion.extraction import RetailerExtraction
from app.domain.ingestion.fields import FieldExtraction
from app.domain.money import Money
from app.cache.keys import LISTING_DISCOVERY_PREFIX
from app.models import (
    IngestionAttempt,
    ListingIngestionDecision,
    PriceHistory,
    Product,
    ProductListing,
    Retailer,
)
from app.repositories.ingestion_attempt import IngestionAttemptRepository
from app.services.ingestion import IngestionService
from app.services.normalization import NormalizationService

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

OBSERVED_AT = datetime(2026, 1, 1, tzinfo=UTC)
GTIN = "4006381333931"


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


def extraction(
    *,
    url="https://example.com/p",
    sku=None,
    price="100.00",
    currency="MAD",
    title="Samsung Galaxy S25",
    brand="Samsung",
    gtin=None,
    mpn=None,
    model_attributes=None,
    availability="in_stock",
) -> RetailerExtraction:
    return RetailerExtraction(
        source_url=url,
        retailer_sku=sku,
        title=(
            FieldExtraction.present(title)
            if title is not None
            else FieldExtraction.missing()
        ),
        description=FieldExtraction.missing(),
        brand=(
            FieldExtraction.present(brand)
            if brand is not None
            else FieldExtraction.missing()
        ),
        gtin=(
            FieldExtraction.present(gtin)
            if gtin is not None
            else FieldExtraction.missing()
        ),
        mpn=(
            FieldExtraction.present(mpn)
            if mpn is not None
            else FieldExtraction.missing()
        ),
        model_attributes=model_attributes or {},
        price=(
            FieldExtraction.present(Money(Decimal(price), currency))
            if price is not None
            else FieldExtraction.missing()
        ),
        currency=(
            FieldExtraction.present(currency)
            if currency is not None
            else FieldExtraction.missing()
        ),
        availability=(
            FieldExtraction.present(availability)
            if availability is not None
            else FieldExtraction.missing()
        ),
        images=FieldExtraction.missing(),
        observed_at=OBSERVED_AT,
        raw_payload={"title": title},
    )


async def _retailer(session_factory):
    async with session_factory() as session:
        retailer = Retailer(name=f"retailer-{uuid4()}", is_active=True)
        session.add(retailer)
        await session.commit()
        return retailer.id


async def _count(session_factory, model) -> int:
    async with session_factory() as session:
        return await session.scalar(select(func.count()).select_from(model))


async def _listings(session_factory):
    async with session_factory() as session:
        return list((await session.execute(select(ProductListing))).scalars())


async def _price_history(session_factory):
    async with session_factory() as session:
        return list((await session.execute(select(PriceHistory))).scalars())


async def _ingest(
    service: IngestionService,
    retailer_id,
    value: RetailerExtraction,
    *,
    retry: bool = False,
):
    return await service.ingest(
        retailer_id,
        value,
        adapter_slug="fixture",
        processor_version="v1",
        category="electronics.smartphone",
        retry=retry,
    )


# --- Success paths --------------------------------------------------------


async def test_new_listing_ingestion(session_factory):
    retailer_id = await _retailer(session_factory)
    service = IngestionService(session_factory)

    result = await _ingest(service, retailer_id, extraction(gtin=GTIN))

    assert result.decision == "provisional"
    assert result.listing_id is not None
    assert result.product_id is None
    assert result.normalized is False
    assert result.status == "succeeded"

    listings = await _listings(session_factory)
    assert len(listings) == 1
    assert listings[0].product_id is None
    assert listings[0].price == Decimal("100.00")
    assert listings[0].currency == "MAD"

    assert await _count(session_factory, Product) == 0


async def test_existing_sku_identity_and_url_change(session_factory):
    retailer_id = await _retailer(session_factory)
    service = IngestionService(session_factory)

    first = await _ingest(
        service, retailer_id, extraction(sku="SKU-1", url="https://example.com/a")
    )
    second = await _ingest(
        service,
        retailer_id,
        extraction(sku="SKU-1", url="https://example.com/b", title="Changed"),
    )

    assert first.listing_id == second.listing_id
    listings = await _listings(session_factory)
    assert len(listings) == 1
    assert str(listings[0].url) == "https://example.com/b"


async def test_existing_url_identity(session_factory):
    retailer_id = await _retailer(session_factory)
    service = IngestionService(session_factory)

    first = await _ingest(service, retailer_id, extraction(url="https://example.com/a"))
    second = await _ingest(
        service, retailer_id, extraction(url="https://example.com/a", title="Changed")
    )

    assert first.listing_id == second.listing_id
    assert len(await _listings(session_factory)) == 1


async def test_url_identity_gains_sku(session_factory):
    retailer_id = await _retailer(session_factory)
    service = IngestionService(session_factory)

    first = await _ingest(service, retailer_id, extraction(url="https://example.com/a"))
    second = await _ingest(
        service,
        retailer_id,
        extraction(url="https://example.com/a", sku="SKU-X", title="Changed"),
    )

    listings = await _listings(session_factory)
    assert first.listing_id == second.listing_id
    assert len(listings) == 1
    assert listings[0].external_id == "SKU-X"


async def test_sku_and_url_disagreement_is_needs_review(session_factory):
    retailer_id = await _retailer(session_factory)
    service = IngestionService(session_factory)

    await _ingest(
        service,
        retailer_id,
        extraction(sku="SKU-A", url="https://example.com/a", title="First"),
    )
    await _ingest(
        service,
        retailer_id,
        extraction(sku="SKU-B", url="https://example.com/b", title="Second"),
    )

    result = await _ingest(
        service,
        retailer_id,
        extraction(sku="SKU-A", url="https://example.com/b", title="Conflict"),
    )

    assert result.decision == "needs_review"
    assert len(await _listings(session_factory)) == 2

    async with session_factory() as session:
        decision = await session.scalar(
            select(ListingIngestionDecision).where(
                ListingIngestionDecision.attempt_id == result.attempt_id
            )
        )
    assert decision.outcome == "needs_review"


# --- Price behavior -------------------------------------------------------


async def test_missing_price_for_new_listing_is_skipped(session_factory):
    retailer_id = await _retailer(session_factory)
    service = IngestionService(session_factory)

    result = await _ingest(service, retailer_id, extraction(price=None))

    assert result.decision == "skipped"
    assert result.listing_id is None
    assert result.status == "succeeded"
    assert result.normalized is False
    assert await _listings(session_factory) == []


async def test_missing_price_preserves_existing_listing_price(session_factory):
    retailer_id = await _retailer(session_factory)
    service = IngestionService(session_factory)

    await _ingest(
        service, retailer_id, extraction(url="https://example.com/a", price="100.00")
    )
    await _ingest(
        service,
        retailer_id,
        extraction(url="https://example.com/a", price=None, title="Changed"),
    )

    listings = await _listings(session_factory)
    assert listings[0].price == Decimal("100.00")
    assert listings[0].currency == "MAD"


async def test_price_history_only_on_change_and_currency_preserved(session_factory):
    retailer_id = await _retailer(session_factory)
    service = IngestionService(session_factory)

    await _ingest(
        service, retailer_id, extraction(url="https://example.com/a", price="100.00")
    )
    await _ingest(
        service,
        retailer_id,
        extraction(url="https://example.com/a", price="120.00", title="Changed"),
    )
    await _ingest(
        service,
        retailer_id,
        extraction(url="https://example.com/a", price="120.00", title="Changed again"),
    )
    await _ingest(
        service,
        retailer_id,
        extraction(
            url="https://example.com/a",
            price="120.00",
            currency="EUR",
            title="Currency changed",
        ),
    )

    assert await _count(session_factory, PriceHistory) == 3
    listings = await _listings(session_factory)
    assert listings[0].currency == "EUR"

    rows = await _price_history(session_factory)
    assert len({row.observation_key for row in rows}) == 3
    assert all(row.observed_at == OBSERVED_AT for row in rows)
    assert all(row.source_kind == "retailer_ingestion" for row in rows)
    assert all(row.retailer_observation_id is not None for row in rows)
    assert all(row.listing_reference == row.listing_id for row in rows)
    assert all(row.product_id is None for row in rows)
    assert all(row.retailer_id is not None for row in rows)
    assert all(row.listing_title for row in rows)
    assert all(row.retailer_name for row in rows)


async def test_ingestion_invalidates_discovery_cache(session_factory):
    retailer_id = await _retailer(session_factory)
    cache = RecordingCache()
    service = IngestionService(session_factory, cache)

    await _ingest(service, retailer_id, extraction())

    assert ("delete_prefix", LISTING_DISCOVERY_PREFIX) in cache.calls


# --- Idempotency and concurrency -----------------------------------------


async def test_duplicate_observation_is_idempotent(session_factory):
    retailer_id = await _retailer(session_factory)
    service = IngestionService(session_factory)
    value = extraction(gtin=GTIN)

    first = await _ingest(service, retailer_id, value)
    second = await _ingest(service, retailer_id, value)

    assert first.observation_id == second.observation_id
    assert first.attempt_id == second.attempt_id
    assert second.status == "succeeded"
    assert second.normalized is True
    assert await _count(session_factory, IngestionAttempt) == 1
    assert await _count(session_factory, ListingIngestionDecision) == 1
    assert len(await _listings(session_factory)) == 1


async def test_concurrent_ingestion_has_one_listing_and_decision(session_factory):
    retailer_id = await _retailer(session_factory)
    service = IngestionService(session_factory)
    value = extraction(gtin=GTIN)

    results = await asyncio.gather(
        _ingest(service, retailer_id, value),
        _ingest(service, retailer_id, value),
    )

    assert any(result.status == "succeeded" for result in results)
    assert len(await _listings(session_factory)) == 1
    assert await _count(session_factory, ListingIngestionDecision) == 1


# --- Lease and recovery ---------------------------------------------------


async def test_lost_lease_before_t2_stops_without_side_effects(
    session_factory, monkeypatch
):
    retailer_id = await _retailer(session_factory)
    cache = RecordingCache()
    service = IngestionService(session_factory, cache)

    async def no_lock(*args, **kwargs):
        return None

    monkeypatch.setattr(IngestionAttemptRepository, "lock_owned", no_lock)

    result = await _ingest(service, retailer_id, extraction())

    assert result.status == "in_progress"
    assert await _listings(session_factory) == []
    assert await _count(session_factory, ListingIngestionDecision) == 0
    assert cache.calls == []


async def test_retry_after_t3_failure_resumes_and_finalizes(
    session_factory, monkeypatch
):
    retailer_id = await _retailer(session_factory)
    service = IngestionService(session_factory)
    original = NormalizationService.normalize_product
    calls = {"count": 0}

    async def flaky(self, product_id, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise ValueError("transient normalization failure")
        return await original(self, product_id, **kwargs)

    monkeypatch.setattr(NormalizationService, "normalize_product", flaky)

    first = await _ingest(service, retailer_id, extraction(gtin=GTIN))
    assert first.status == "failed"
    assert first.normalized is False
    assert calls["count"] == 1

    second = await _ingest(service, retailer_id, extraction(gtin=GTIN), retry=True)

    assert second.status == "succeeded"
    assert second.normalized is True
    assert calls["count"] == 2
    assert await _count(session_factory, ListingIngestionDecision) == 1
    assert len(await _listings(session_factory)) == 1


async def test_cache_invalidation_only_after_success(session_factory):
    retailer_id = await _retailer(session_factory)
    cache = RecordingCache()
    service = IngestionService(session_factory, cache)

    result = await _ingest(service, retailer_id, extraction())

    assert result.status == "succeeded"
    assert any(call[0] == "delete" for call in cache.calls)
    assert any(call[0] == "delete_prefix" for call in cache.calls)


async def test_retry_from_finalization_does_not_renormalize(
    session_factory, monkeypatch
):
    retailer_id = await _retailer(session_factory)
    service = IngestionService(session_factory)
    calls = {"count": 0}
    original_normalize = NormalizationService.normalize_product

    async def counting(self, product_id, **kwargs):
        calls["count"] += 1
        return await original_normalize(self, product_id, **kwargs)

    monkeypatch.setattr(NormalizationService, "normalize_product", counting)

    original_finalize = IngestionService._t5_finalize
    stopped = {"done": False}

    async def stop_once(self, attempt, *, success, error=None):
        if success and not stopped["done"]:
            stopped["done"] = True
            return self._lost_lease_result(attempt)
        return await original_finalize(self, attempt, success=success, error=error)

    monkeypatch.setattr(IngestionService, "_t5_finalize", stop_once)

    first = await _ingest(service, retailer_id, extraction(gtin=GTIN))
    assert first.status == "in_progress"
    assert calls["count"] == 1

    async with session_factory() as session:
        await session.execute(
            update(IngestionAttempt).values(
                lease_expires_at=func.clock_timestamp() - timedelta(seconds=1)
            )
        )
        await session.commit()

    second = await _ingest(service, retailer_id, extraction(gtin=GTIN))

    assert second.status == "succeeded"
    assert second.normalized is True
    assert calls["count"] == 1
