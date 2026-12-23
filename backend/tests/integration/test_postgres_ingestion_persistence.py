import asyncio
import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.models import (
    IngestionAttempt,
    ListingIngestionDecision,
    Product,
    ProductListing,
    Retailer,
    RetailerObservation,
)
from app.repositories.ingestion_attempt import IngestionAttemptRepository
from app.repositories.listing_ingestion_decision import (
    ListingIngestionDecisionRepository,
)
from app.repositories.retailer_observation import (
    MAX_RAW_PAYLOAD_BYTES,
    PayloadTooLargeError,
    RetailerObservationRepository,
    UnsafePayloadError,
)

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

OBSERVED_AT = datetime(2026, 1, 1, tzinfo=UTC)


async def _retailer(session) -> Retailer:
    retailer = Retailer(name=f"retailer-{uuid4()}", is_active=True)
    session.add(retailer)
    await session.flush()
    return retailer


async def _product(session) -> Product:
    product = Product(name="Test product", attributes={})
    session.add(product)
    await session.flush()
    return product


async def _listing(
    session,
    product: Product,
    retailer: Retailer,
    *,
    external_id=None,
    url_key=None,
) -> ProductListing:
    listing = ProductListing(
        product_id=product.id,
        retailer_id=retailer.id,
        title="Offer",
        url=f"https://example.com/{uuid4()}",
        price=Decimal("10.00"),
        external_id=external_id,
        url_key=url_key,
    )
    session.add(listing)
    await session.flush()
    return listing


async def _observation(session, retailer: Retailer, payload=None):
    return await RetailerObservationRepository(session).record(
        retailer.id,
        source_kind="page",
        source_url="https://example.com/p",
        observed_at=OBSERVED_AT,
        status="success",
        raw_payload=payload if payload is not None else {"title": "x"},
    )


async def _expect_integrity_error(session, action) -> None:
    savepoint = await session.begin_nested()
    with pytest.raises(IntegrityError):
        await action()
    await savepoint.rollback()


# --- Observations ---------------------------------------------------------


async def test_observation_uniqueness_and_idempotent_retrieval(db_session):
    retailer = await _retailer(db_session)
    repository = RetailerObservationRepository(db_session)

    first = await repository.record(
        retailer.id,
        source_kind="page",
        source_url="https://example.com/p",
        observed_at=OBSERVED_AT,
        status="success",
        raw_payload={"a": 1},
    )
    second = await repository.record(
        retailer.id,
        source_kind="page",
        source_url="https://example.com/p",
        observed_at=OBSERVED_AT,
        status="success",
        raw_payload={"a": 1},
    )
    different = await repository.record(
        retailer.id,
        source_kind="page",
        source_url="https://example.com/p",
        observed_at=OBSERVED_AT,
        status="success",
        raw_payload={"a": 2},
    )

    assert first.id == second.id
    assert different.id != first.id
    assert (
        await db_session.scalar(select(func.count()).select_from(RetailerObservation))
        == 2
    )


async def test_same_content_at_different_retailers_is_distinct(db_session):
    first_retailer = await _retailer(db_session)
    second_retailer = await _retailer(db_session)

    first = await _observation(db_session, first_retailer, {"a": 1})
    second = await _observation(db_session, second_retailer, {"a": 1})

    assert first.id != second.id


def _canonical_identity(payload) -> tuple[str, int]:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest(), len(encoded)


async def test_payload_privacy_and_shape_guards(db_session):
    retailer = await _retailer(db_session)
    repository = RetailerObservationRepository(db_session)

    with pytest.raises(UnsafePayloadError):
        await repository.record(
            retailer.id,
            source_kind="page",
            source_url="https://example.com/p",
            observed_at=OBSERVED_AT,
            status="success",
            raw_payload={"authorization": "Bearer secret"},
        )

    with pytest.raises(ValueError, match="reason"):
        await repository.record(
            retailer.id,
            source_kind="page",
            source_url="https://example.com/p",
            observed_at=OBSERVED_AT,
            status="failed",
            raw_payload=None,
            content_hash="a" * 64,
            payload_size_bytes=10,
        )


async def test_oversized_payload_identity_is_deterministic(db_session):
    retailer = await _retailer(db_session)
    repository = RetailerObservationRepository(db_session)
    payload = {"blob": "x" * (MAX_RAW_PAYLOAD_BYTES + 10)}
    expected_hash, expected_size = _canonical_identity(payload)

    with pytest.raises(PayloadTooLargeError) as error:
        await repository.record(
            retailer.id,
            source_kind="page",
            source_url="https://example.com/p",
            observed_at=OBSERVED_AT,
            status="success",
            raw_payload=payload,
        )

    assert error.value.content_hash == expected_hash
    assert error.value.payload_size_bytes == expected_size
    assert error.value.limit_bytes == MAX_RAW_PAYLOAD_BYTES
    assert expected_size > MAX_RAW_PAYLOAD_BYTES

    # The oversized raw payload itself is never persisted.
    assert (
        await db_session.scalar(select(func.count()).select_from(RetailerObservation))
        == 0
    )


async def test_oversized_hash_is_insertion_order_independent(db_session):
    retailer = await _retailer(db_session)
    repository = RetailerObservationRepository(db_session)
    blob = "x" * (MAX_RAW_PAYLOAD_BYTES + 10)

    hashes = []
    for payload in ({"blob": blob, "a": 1}, {"a": 1, "blob": blob}):
        with pytest.raises(PayloadTooLargeError) as error:
            await repository.record(
                retailer.id,
                source_kind="page",
                source_url="https://example.com/p",
                observed_at=OBSERVED_AT,
                status="success",
                raw_payload=payload,
            )
        hashes.append(error.value.content_hash)

    assert hashes[0] == hashes[1]


async def test_unsafe_payload_is_rejected_before_oversized_handling(db_session):
    retailer = await _retailer(db_session)
    repository = RetailerObservationRepository(db_session)
    payload = {
        "authorization": "Bearer secret",
        "blob": "x" * (MAX_RAW_PAYLOAD_BYTES + 10),
    }

    with pytest.raises(UnsafePayloadError):
        await repository.record(
            retailer.id,
            source_kind="page",
            source_url="https://example.com/p",
            observed_at=OBSERVED_AT,
            status="success",
            raw_payload=payload,
        )


async def test_oversized_metadata_only_observation_is_idempotent(db_session):
    retailer = await _retailer(db_session)
    repository = RetailerObservationRepository(db_session)
    payload = {"blob": "x" * (MAX_RAW_PAYLOAD_BYTES + 10)}

    with pytest.raises(PayloadTooLargeError) as error:
        await repository.record(
            retailer.id,
            source_kind="page",
            source_url="https://example.com/p",
            observed_at=OBSERVED_AT,
            status="success",
            raw_payload=payload,
        )
    metadata = error.value
    expires_at = OBSERVED_AT + timedelta(days=90)

    def record_oversized():
        return repository.record(
            retailer.id,
            source_kind="page",
            source_url="https://example.com/p",
            observed_at=OBSERVED_AT,
            status="oversized",
            raw_payload=None,
            content_hash=metadata.content_hash,
            payload_size_bytes=metadata.payload_size_bytes,
            raw_payload_expires_at=expires_at,
        )

    first = await record_oversized()
    second = await record_oversized()

    assert first.id == second.id
    assert first.raw_payload is None
    assert first.content_hash == metadata.content_hash
    assert first.payload_size_bytes == metadata.payload_size_bytes
    assert first.raw_payload_expires_at == expires_at
    assert (
        await db_session.scalar(select(func.count()).select_from(RetailerObservation))
        == 1
    )


async def test_different_oversized_content_has_different_identity(db_session):
    retailer = await _retailer(db_session)
    repository = RetailerObservationRepository(db_session)
    hashes = []

    for suffix in ("a", "b"):
        payload = {"blob": suffix * (MAX_RAW_PAYLOAD_BYTES + 10)}
        with pytest.raises(PayloadTooLargeError) as error:
            await repository.record(
                retailer.id,
                source_kind="page",
                source_url="https://example.com/p",
                observed_at=OBSERVED_AT,
                status="success",
                raw_payload=payload,
            )
        hashes.append(error.value.content_hash)

    assert hashes[0] != hashes[1]

    ids = []
    for content_hash in hashes:
        observation = await repository.record(
            retailer.id,
            source_kind="page",
            source_url="https://example.com/p",
            observed_at=OBSERVED_AT,
            status="oversized",
            raw_payload=None,
            content_hash=content_hash,
            payload_size_bytes=MAX_RAW_PAYLOAD_BYTES + 20,
        )
        ids.append(observation.id)

    assert ids[0] != ids[1]


# --- Attempts -------------------------------------------------------------


async def test_attempt_uniqueness_and_failed_retry(db_session):
    retailer = await _retailer(db_session)
    observation = await _observation(db_session, retailer)
    repository = IngestionAttemptRepository(db_session)

    first = await repository.claim(observation.id, "v1")
    second = await repository.claim(observation.id, "v1")
    assert first is not None
    assert second is None  # the first claimer owns a live lease

    failed = await repository.finish(
        first.id,
        worker_token=first.worker_token,
        claim_generation=first.claim_generation,
        status="failed",
        error="parser crashed",
    )
    assert failed.status == "failed"

    assert await repository.claim(observation.id, "v1") is None

    failed_generation = failed.claim_generation
    failed_token = failed.worker_token
    retried = await repository.claim(observation.id, "v1", retry=True)
    assert retried.id == first.id
    assert retried.status == "processing"
    assert retried.claim_generation == failed_generation + 1
    assert retried.worker_token != failed_token
    assert retried.error is None
    assert retried.finished_at is None


async def test_different_processor_versions_create_distinct_attempts(db_session):
    retailer = await _retailer(db_session)
    observation = await _observation(db_session, retailer)
    repository = IngestionAttemptRepository(db_session)

    first = await repository.claim(observation.id, "v1")
    second = await repository.claim(observation.id, "v2")

    assert first is not None and second is not None
    assert first.id != second.id


async def test_attempt_finish_validation(db_session):
    retailer = await _retailer(db_session)
    observation = await _observation(db_session, retailer)
    repository = IngestionAttemptRepository(db_session)
    attempt = await repository.claim(observation.id, "v1")

    with pytest.raises(ValueError, match="cannot finish"):
        await repository.finish(
            attempt.id,
            worker_token=attempt.worker_token,
            claim_generation=attempt.claim_generation,
            status="pending",
        )

    with pytest.raises(ValueError, match="must not carry an error"):
        await repository.finish(
            attempt.id,
            worker_token=attempt.worker_token,
            claim_generation=attempt.claim_generation,
            status="succeeded",
            error="boom",
        )

    assert (
        await repository.finish(
            uuid4(),
            worker_token=attempt.worker_token,
            claim_generation=attempt.claim_generation,
            status="failed",
        )
        is None
    )


# --- Decisions ------------------------------------------------------------


async def test_one_decision_per_attempt(db_session):
    retailer = await _retailer(db_session)
    product = await _product(db_session)
    listing = await _listing(db_session, product, retailer)
    observation = await _observation(db_session, retailer)
    attempt = await IngestionAttemptRepository(db_session).claim(observation.id, "v1")
    repository = ListingIngestionDecisionRepository(db_session)

    first = await repository.record(
        attempt.id,
        outcome="attached",
        listing_id=listing.id,
        product_id=product.id,
        signals={"gtin": "plus"},
    )
    second = await repository.record(
        attempt.id,
        outcome="attached",
        listing_id=listing.id,
        product_id=product.id,
        signals={"gtin": "minus"},
    )

    assert first.id == second.id
    assert second.signals == {"gtin": "minus"}
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ListingIngestionDecision)
        )
        == 1
    )

    with pytest.raises(ValueError, match="requires both"):
        await repository.record(attempt.id, outcome="attached")


# --- Product and listing identity -----------------------------------------


async def test_product_status_defaults_and_check(db_session):
    product = Product(name="Status product", attributes={})
    db_session.add(product)
    await db_session.flush()
    await db_session.refresh(product)

    assert product.status == "active"

    product.status = "provisional"
    await db_session.flush()
    assert product.status == "provisional"

    await _expect_integrity_error(
        db_session,
        lambda: _flush_new(
            db_session, Product(name="Bad", attributes={}, status="bogus")
        ),
    )


async def _flush_new(session, instance):
    session.add(instance)
    await session.flush()


async def test_listing_url_key_partial_uniqueness(db_session):
    retailer = await _retailer(db_session)
    product = await _product(db_session)
    url_key = "a" * 64

    await _listing(db_session, product, retailer, url_key=url_key)

    await _expect_integrity_error(
        db_session,
        lambda: _listing(db_session, product, retailer, url_key=url_key),
    )

    await _listing(db_session, product, retailer, external_id="SKU-1", url_key=url_key)
    await _listing(db_session, product, retailer, url_key="b" * 64)
    await _listing(db_session, product, retailer)

    await _expect_integrity_error(
        db_session,
        lambda: _listing(db_session, product, retailer, external_id="SKU-1"),
    )


# --- Foreign keys ---------------------------------------------------------


async def test_observation_cascade_and_retailer_restrict(db_session):
    retailer = await _retailer(db_session)
    observation = await _observation(db_session, retailer)
    attempt = await IngestionAttemptRepository(db_session).claim(observation.id, "v1")
    product = await _product(db_session)
    listing = await _listing(db_session, product, retailer)
    await ListingIngestionDecisionRepository(db_session).record(
        attempt.id,
        outcome="attached",
        listing_id=listing.id,
        product_id=product.id,
    )
    await db_session.commit()

    async def delete_retailer():
        await db_session.delete(retailer)
        await db_session.flush()

    await _expect_integrity_error(db_session, delete_retailer)

    await db_session.delete(observation)
    await db_session.commit()

    assert (
        await db_session.scalar(select(func.count()).select_from(IngestionAttempt)) == 0
    )
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ListingIngestionDecision)
        )
        == 0
    )


async def test_listing_deletion_nulls_decision_reference(db_session):
    retailer = await _retailer(db_session)
    product = await _product(db_session)
    listing = await _listing(db_session, product, retailer)
    observation = await _observation(db_session, retailer)
    attempt = await IngestionAttemptRepository(db_session).claim(observation.id, "v1")
    decision = await ListingIngestionDecisionRepository(db_session).record(
        attempt.id,
        outcome="attached",
        listing_id=listing.id,
        product_id=product.id,
    )
    await db_session.commit()

    await db_session.delete(listing)
    await db_session.commit()
    await db_session.refresh(decision)

    assert decision.listing_id is None


# --- Concurrency ----------------------------------------------------------


async def test_concurrent_observation_and_attempt_creation(session_factory):
    async with session_factory() as setup:
        retailer = await _retailer(setup)
        await setup.commit()
        retailer_id = retailer.id

    async def record_observation():
        async with session_factory() as session:
            observation = await RetailerObservationRepository(session).record(
                retailer_id,
                source_kind="page",
                source_url="https://example.com/p",
                observed_at=OBSERVED_AT,
                status="success",
                raw_payload={"a": 1},
            )
            await session.commit()
            return observation.id

    observation_ids = await asyncio.gather(record_observation(), record_observation())
    assert len(set(observation_ids)) == 1
    observation_id = observation_ids[0]

    async def start_attempt():
        async with session_factory() as session:
            attempt = await IngestionAttemptRepository(session).claim(
                observation_id, "v1"
            )
            await session.commit()
            return attempt.id if attempt is not None else None

    attempt_ids = await asyncio.gather(start_attempt(), start_attempt())
    assert len([attempt_id for attempt_id in attempt_ids if attempt_id]) == 1


# --- Decision outcomes and deletion behavior ------------------------------


async def _attempt(session, retailer: Retailer) -> IngestionAttempt:
    observation = await _observation(session, retailer)
    attempt = await IngestionAttemptRepository(session).claim(
        observation.id, f"v-{uuid4()}"
    )
    assert attempt is not None
    return attempt


@pytest.mark.parametrize(
    ("outcome", "references"),
    [
        ("attached", "both"),
        ("provisional", "both"),
        ("needs_review", "listing"),
        ("skipped", "none"),
        ("failed", "none"),
    ],
)
async def test_decision_outcomes(db_session, outcome, references):
    retailer = await _retailer(db_session)
    product = await _product(db_session)
    listing = await _listing(db_session, product, retailer)
    attempt = await _attempt(db_session, retailer)
    repository = ListingIngestionDecisionRepository(db_session)

    decision = await repository.record(
        attempt.id,
        outcome=outcome,
        listing_id=listing.id if references in {"both", "listing"} else None,
        product_id=product.id if references == "both" else None,
    )

    assert decision.outcome == outcome
    assert (decision.listing_id is not None) == (references in {"both", "listing"})
    assert (decision.product_id is not None) == (references == "both")


async def test_product_deletion_nulls_decision_reference(db_session):
    retailer = await _retailer(db_session)
    listing_owner = await _product(db_session)
    listing = await _listing(db_session, listing_owner, retailer)
    # A separate product reference: products with listings are protected by
    # the catalogue FK, so the decision points at an otherwise unused product.
    decision_product = await _product(db_session)
    attempt = await _attempt(db_session, retailer)
    decision = await ListingIngestionDecisionRepository(db_session).record(
        attempt.id,
        outcome="needs_review",
        listing_id=listing.id,
        product_id=decision_product.id,
    )
    await db_session.commit()

    await db_session.delete(decision_product)
    await db_session.commit()
    await db_session.refresh(decision)

    assert decision.product_id is None
    assert decision.listing_id == listing.id
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ListingIngestionDecision)
        )
        == 1
    )


async def test_decision_upsert_replaces_references(db_session):
    retailer = await _retailer(db_session)
    product = await _product(db_session)
    listing = await _listing(db_session, product, retailer)
    attempt = await _attempt(db_session, retailer)
    repository = ListingIngestionDecisionRepository(db_session)

    await repository.record(
        attempt.id,
        outcome="attached",
        listing_id=listing.id,
        product_id=product.id,
    )
    reviewed = await repository.record(
        attempt.id,
        outcome="needs_review",
        listing_id=listing.id,
    )
    assert reviewed.product_id is None
    assert reviewed.listing_id == listing.id

    skipped = await repository.record(attempt.id, outcome="skipped")
    assert skipped.product_id is None
    assert skipped.listing_id is None
    assert skipped.outcome == "skipped"
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ListingIngestionDecision)
        )
        == 1
    )


async def test_savepoint_keeps_t2_transaction_usable_after_sku_conflict(
    db_session,
):
    retailer = await _retailer(db_session)
    product = await _product(db_session)
    url_listing = await _listing(db_session, product, retailer, url_key="a" * 64)
    await _listing(db_session, product, retailer, external_id="SKU-X")
    attempt = await _attempt(db_session, retailer)

    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            await db_session.execute(
                update(ProductListing)
                .where(ProductListing.id == url_listing.id)
                .values(external_id="SKU-X")
            )

    # The savepoint rolled back and the outer T2 transaction is usable.
    decision = await ListingIngestionDecisionRepository(db_session).record(
        attempt.id,
        outcome="needs_review",
        listing_id=url_listing.id,
    )
    await db_session.commit()

    assert decision.outcome == "needs_review"
