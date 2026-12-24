from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.domain.ingestion.extraction import RetailerExtraction
from app.domain.ingestion.fields import FieldExtraction
from app.domain.money import Money
from app.domain.normalization.attribute_values import AttributeKey, AttributeValue
from app.domain.normalization.identifiers import Gtin, GtinRole, Mpn
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.values import Evidence, SourceKind, SourceRef, ValueState
from app.models import (
    IngestionAttempt,
    ListingIngestionDecision,
    Product,
    ProductListing,
    Retailer,
)
from app.repositories.attribute_evidence import AttributeEvidenceRepository
from app.repositories.product_identifier import ProductIdentifierRepository
from app.services.ingestion import IngestionService

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

OBSERVED_AT = datetime(2026, 1, 1, tzinfo=UTC)
GTIN_A = "4006381333931"
GTIN_B = "96385074"


async def _retailer(session_factory) -> UUID:
    async with session_factory() as session:
        retailer = Retailer(name=f"retailer-{uuid4()}", is_active=True)
        session.add(retailer)
        await session.commit()
        return retailer.id


async def _existing_product(
    session,
    *,
    gtin: str | None = None,
    role: GtinRole = GtinRole.UNIT,
    mpn: str | None = None,
    scope: str | None = "samsung",
) -> Product:
    product = Product(
        name=f"Existing {uuid4()}",
        category="electronics.smartphone",
        attributes={},
        status="active",
    )
    session.add(product)
    await session.flush()

    repository = ProductIdentifierRepository(session)
    generation = product.normalization_generation
    source = SourceRef(SourceKind.PRODUCT_FIELD, "test")

    if gtin is not None:
        claim_id = await repository.upsert_gtin_claim(
            product.id,
            Gtin.parse(gtin),
            role,
            is_valid=True,
            normalization_version="v1",
            generation=generation,
        )
        await repository.record_evidence(
            claim_id, state=ValueState.EXPLICIT, source=source, generation=generation
        )

    if mpn is not None:
        claim_id = await repository.upsert_mpn_claim(
            product.id,
            Mpn(mpn, scope),
            is_valid=True,
            normalization_version="v1",
            generation=generation,
        )
        await repository.record_evidence(
            claim_id, state=ValueState.EXPLICIT, source=source, generation=generation
        )

    return product


async def _brand_evidence(session, product: Product, brand: str) -> None:
    repository = AttributeEvidenceRepository(session)
    value = AttributeValue(AttributeKey("brand"), (NormalizedText(brand),))
    await repository.record(
        product.id,
        Evidence(
            value=value,
            state=ValueState.EXPLICIT,
            source=SourceRef(SourceKind.PRODUCT_FIELD, "test"),
        ),
        generation=product.normalization_generation,
        normalization_version="v1",
    )


def _extraction(
    *, gtin=None, mpn=None, price="100.00", url="https://example.com/p", sku=None
):
    return RetailerExtraction(
        source_url=url,
        retailer_sku=sku,
        title=FieldExtraction.present("Samsung Galaxy S25"),
        description=FieldExtraction.missing(),
        brand=FieldExtraction.present("Samsung"),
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
        model_attributes={},
        price=(
            FieldExtraction.present(Money(Decimal(price), "MAD"))
            if price is not None
            else FieldExtraction.missing()
        ),
        currency=FieldExtraction.present("MAD"),
        availability=FieldExtraction.present("in_stock"),
        images=FieldExtraction.missing(),
        observed_at=OBSERVED_AT,
        raw_payload={"title": "Samsung Galaxy S25", "gtin": gtin, "mpn": mpn},
    )


async def _ingest(session_factory, retailer_id, extraction):
    return await IngestionService(session_factory).ingest(
        retailer_id,
        extraction,
        adapter_slug="fixture",
        processor_version="v1",
        category="electronics.smartphone",
    )


async def _count(session_factory, model) -> int:
    async with session_factory() as session:
        return await session.scalar(select(func.count()).select_from(model))


async def _decision(session_factory, attempt_id):
    async with session_factory() as session:
        return await session.scalar(
            select(ListingIngestionDecision).where(
                ListingIngestionDecision.attempt_id == attempt_id
            )
        )


# --- Association paths ----------------------------------------------------


async def test_unique_match_attaches_to_existing_product(db_session, session_factory):
    retailer_id = await _retailer(session_factory)
    existing = await _existing_product(db_session, gtin=GTIN_A)
    await db_session.commit()

    result = await _ingest(session_factory, retailer_id, _extraction(gtin=GTIN_A))

    async with session_factory() as session:
        listings = (await session.execute(select(ProductListing))).scalars().all()
    assert result.decision == "attached"
    assert len(listings) == 1
    assert listings[0].product_id == existing.id
    assert await _count(session_factory, Product) == 1


async def test_no_candidates_creates_provisional_product(db_session, session_factory):
    retailer_id = await _retailer(session_factory)

    result = await _ingest(session_factory, retailer_id, _extraction(gtin=GTIN_A))

    assert result.decision == "provisional"
    assert result.product_id is not None

    async with session_factory() as session:
        product = await session.get(Product, result.product_id)
    assert product.status == "provisional"


async def test_multiple_matches_need_review_and_never_attach_candidate(
    db_session, session_factory
):
    retailer_id = await _retailer(session_factory)
    first = await _existing_product(db_session, gtin=GTIN_A)
    second = await _existing_product(db_session, gtin=GTIN_A)
    await db_session.commit()

    result = await _ingest(session_factory, retailer_id, _extraction(gtin=GTIN_A))

    assert result.decision == "needs_review"
    async with session_factory() as session:
        listing = await session.scalar(select(ProductListing))
        product = await session.get(Product, listing.product_id)
    assert product.status == "provisional"
    assert listing.product_id not in {first.id, second.id}


async def test_match_plus_possible_needs_review(db_session, session_factory):
    retailer_id = await _retailer(session_factory)
    await _existing_product(db_session, gtin=GTIN_A)
    await _existing_product(db_session, mpn="SM-S938B")
    await db_session.commit()

    result = await _ingest(
        session_factory,
        retailer_id,
        _extraction(gtin=GTIN_A, mpn="SM-S938B"),
    )

    assert result.decision == "needs_review"


async def test_overflow_needs_review(db_session, session_factory):
    retailer_id = await _retailer(session_factory)
    for _ in range(21):
        await _existing_product(db_session, gtin=GTIN_A)
    await db_session.commit()

    result = await _ingest(session_factory, retailer_id, _extraction(gtin=GTIN_A))

    assert result.decision == "needs_review"
    decision = await _decision(session_factory, result.attempt_id)
    assert decision.signals["candidate"]["overflowed"] is True
    assert decision.signals["candidate"]["evaluations"] == []


async def test_more_than_five_candidates_needs_review_without_evaluation(
    db_session, session_factory
):
    retailer_id = await _retailer(session_factory)
    for _ in range(6):
        await _existing_product(db_session, gtin=GTIN_A)
    await db_session.commit()

    result = await _ingest(session_factory, retailer_id, _extraction(gtin=GTIN_A))
    decision = await _decision(session_factory, result.attempt_id)

    assert result.decision == "needs_review"
    assert decision.signals["candidate"]["evaluations"] == []


async def test_exactly_five_candidates_are_evaluated(db_session, session_factory):
    retailer_id = await _retailer(session_factory)
    for _ in range(5):
        await _existing_product(db_session, gtin=GTIN_A)
    await db_session.commit()

    result = await _ingest(session_factory, retailer_id, _extraction(gtin=GTIN_A))
    decision = await _decision(session_factory, result.attempt_id)

    assert result.decision == "needs_review"
    assert len(decision.signals["candidate"]["evaluations"]) == 5


# --- Identity precedence --------------------------------------------------


async def test_sku_identity_skips_candidate_matching(
    session_factory, db_session, monkeypatch
):
    retailer_id = await _retailer(session_factory)
    product = await _existing_product(db_session)
    listing = ProductListing(
        product_id=product.id,
        retailer_id=retailer_id,
        external_id="SKU-1",
        title="Offer",
        url="https://example.com/p",
        price=Decimal("10.00"),
    )
    db_session.add(listing)
    await db_session.commit()

    async def forbidden(*args, **kwargs):
        raise AssertionError("candidate matching must not run")

    monkeypatch.setattr(IngestionService, "_candidate_association", forbidden)

    result = await _ingest(
        session_factory,
        retailer_id,
        _extraction(gtin=GTIN_A, sku="SKU-1", url="https://example.com/other"),
    )

    assert result.decision == "attached"


async def test_url_identity_skips_candidate_matching(
    session_factory, db_session, monkeypatch
):
    from app.domain.ingestion.urls import url_identity_key

    retailer_id = await _retailer(session_factory)
    product = await _existing_product(db_session)
    listing = ProductListing(
        product_id=product.id,
        retailer_id=retailer_id,
        title="Offer",
        url="https://example.com/p",
        url_key=url_identity_key("https://example.com/p"),
        price=Decimal("10.00"),
    )
    db_session.add(listing)
    await db_session.commit()

    async def forbidden(*args, **kwargs):
        raise AssertionError("candidate matching must not run")

    monkeypatch.setattr(IngestionService, "_candidate_association", forbidden)

    result = await _ingest(session_factory, retailer_id, _extraction())

    assert result.decision == "attached"


# --- Idempotency and summary safety ---------------------------------------


async def test_repeated_ingestion_does_not_duplicate(session_factory):
    retailer_id = await _retailer(session_factory)
    value = _extraction(gtin=GTIN_A)

    first = await _ingest(session_factory, retailer_id, value)
    second = await _ingest(session_factory, retailer_id, value)

    assert first.attempt_id == second.attempt_id
    assert await _count(session_factory, ProductListing) == 1
    assert await _count(session_factory, ListingIngestionDecision) == 1
    assert await _count(session_factory, IngestionAttempt) == 1


async def test_decision_summary_is_bounded_and_safe(db_session, session_factory):
    retailer_id = await _retailer(session_factory)
    await _existing_product(db_session, gtin=GTIN_A)
    await db_session.commit()

    result = await _ingest(session_factory, retailer_id, _extraction(gtin=GTIN_A))
    decision = await _decision(session_factory, result.attempt_id)
    summary = decision.signals["candidate"]

    assert set(summary) == {
        "candidate_decision",
        "matched_product_id",
        "overflowed",
        "evaluations",
    }
    assert len(summary["evaluations"]) <= 5
    forbidden = {"raw_payload", "worker_token", "lease_expires_at", "extraction"}
    assert not (set(summary) & forbidden)


async def test_listing_identity_race_uses_actual_owner(
    db_session, session_factory, monkeypatch
):
    retailer_id = await _retailer(session_factory)
    candidate_product = await _existing_product(db_session, gtin=GTIN_A)
    other_product = await _existing_product(db_session)
    concurrent_listing = ProductListing(
        product_id=other_product.id,
        retailer_id=retailer_id,
        title="Concurrent listing",
        url="https://example.com/concurrent",
        price=Decimal("10.00"),
    )
    db_session.add(concurrent_listing)
    await db_session.commit()

    async def fake_create(
        self, session, retailer_id, product, extraction, sku, url_key, observation_id
    ):
        return concurrent_listing

    monkeypatch.setattr(IngestionService, "_create_listing", fake_create)

    result = await _ingest(session_factory, retailer_id, _extraction(gtin=GTIN_A))

    assert result.decision == "needs_review"
    async with session_factory() as session:
        decision = await session.scalar(
            select(ListingIngestionDecision).where(
                ListingIngestionDecision.attempt_id == result.attempt_id
            )
        )
        stored_listing = await session.get(ProductListing, concurrent_listing.id)

    assert decision.product_id == other_product.id
    assert decision.listing_id == concurrent_listing.id
    assert decision.product_id != candidate_product.id
    assert stored_listing.product_id == other_product.id
    assert decision.signals["candidate"]["candidate_decision"] == "needs_review"
    assert decision.signals["candidate"]["matched_product_id"] is None


async def test_listing_identity_race_with_unresolvable_owner_rolls_back(
    db_session, session_factory, monkeypatch
):
    retailer_id = await _retailer(session_factory)
    await _existing_product(db_session, gtin=GTIN_A)
    await db_session.commit()

    ghost_product_id = uuid4()

    async def fake_create(
        self, session, retailer_id, product, extraction, sku, url_key, observation_id
    ):
        return ProductListing(
            product_id=ghost_product_id,
            retailer_id=retailer_id,
            title="Ghost listing",
            url="https://example.com/ghost",
            price=Decimal("10.00"),
        )

    monkeypatch.setattr(IngestionService, "_create_listing", fake_create)

    with pytest.raises(RuntimeError, match="unresolvable"):
        await _ingest(session_factory, retailer_id, _extraction(gtin=GTIN_A))

    assert await _count(session_factory, ListingIngestionDecision) == 0


async def test_all_candidates_no_match_is_provisional(db_session, session_factory):
    retailer_id = await _retailer(session_factory)
    candidate_product = await _existing_product(
        db_session, gtin=GTIN_A, role=GtinRole.MULTIPACK
    )
    await _brand_evidence(db_session, candidate_product, "Apple")
    await db_session.commit()

    result = await _ingest(session_factory, retailer_id, _extraction(gtin=GTIN_A))

    assert result.decision == "provisional"
    async with session_factory() as session:
        listing = await session.scalar(select(ProductListing))
        product = await session.get(Product, listing.product_id)
    assert listing.product_id != candidate_product.id
    assert product.status == "provisional"


async def test_conflict_is_needs_review(db_session, session_factory):
    retailer_id = await _retailer(session_factory)
    candidate_product = await _existing_product(db_session, mpn="SM-S938B")
    await _brand_evidence(db_session, candidate_product, "Apple")
    await db_session.commit()

    result = await _ingest(session_factory, retailer_id, _extraction(mpn="SM-S938B"))

    assert result.decision == "needs_review"
    async with session_factory() as session:
        listing = await session.scalar(select(ProductListing))
        product = await session.get(Product, listing.product_id)
        decision = await session.scalar(select(ListingIngestionDecision))
    assert listing.product_id != candidate_product.id
    assert product.status == "provisional"
    assert (
        decision.signals["candidate"]["evaluations"][0]["classification"] == "conflict"
    )


async def test_insufficient_information_is_needs_review(db_session, session_factory):
    retailer_id = await _retailer(session_factory)
    candidate_product = await _existing_product(
        db_session, gtin=GTIN_A, role=GtinRole.MULTIPACK
    )
    await db_session.commit()

    result = await _ingest(session_factory, retailer_id, _extraction(gtin=GTIN_A))

    assert result.decision == "needs_review"
    async with session_factory() as session:
        listing = await session.scalar(select(ProductListing))
        product = await session.get(Product, listing.product_id)
        decision = await session.scalar(select(ListingIngestionDecision))
    assert listing.product_id != candidate_product.id
    assert product.status == "provisional"
    assert (
        decision.signals["candidate"]["evaluations"][0]["classification"]
        == "insufficient"
    )
