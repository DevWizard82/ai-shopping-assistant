from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import event

from app.domain.ingestion.extraction import RetailerExtraction
from app.domain.ingestion.fields import FieldExtraction
from app.domain.money import Money
from app.domain.normalization.identifiers import Gtin, GtinRole
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.domain.normalization.values import SourceKind, SourceRef, ValueState
from app.models import Product
from app.repositories.product_candidate import ProductCandidateRepository
from app.repositories.product_identifier import ProductIdentifierRepository
from app.services.candidate_matching import (
    CandidateDecision,
    CandidateMatchingService,
    EvaluationClass,
)
from app.services.extraction_candidate import build_extraction_candidate

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

GTIN_A = "4006381333931"
GTIN_B = "96385074"
OBSERVED_AT = datetime(2026, 1, 1, tzinfo=UTC)


async def _product(session, *, status: str = "active") -> Product:
    product = Product(
        name=f"Product {uuid4()}",
        category="electronics.smartphone",
        attributes={},
        status=status,
    )
    session.add(product)
    await session.flush()
    return product


async def _gtin_claim(session, product: Product, code: str = GTIN_A) -> None:
    repository = ProductIdentifierRepository(session)
    claim_id = await repository.upsert_gtin_claim(
        product.id,
        Gtin.parse(code),
        GtinRole.UNIT,
        is_valid=True,
        normalization_version="v1",
        generation=product.normalization_generation,
    )
    await repository.record_evidence(
        claim_id,
        state=ValueState.EXPLICIT,
        source=SourceRef(SourceKind.PRODUCT_FIELD, "test"),
        generation=product.normalization_generation,
    )


def _extraction(*, gtin: str | None = GTIN_A) -> RetailerExtraction:
    return RetailerExtraction(
        source_url="https://example.com/p",
        retailer_sku=None,
        title=FieldExtraction.present("Samsung Galaxy S25"),
        description=FieldExtraction.missing(),
        brand=FieldExtraction.present("Samsung"),
        gtin=(
            FieldExtraction.present(gtin)
            if gtin is not None
            else FieldExtraction.missing()
        ),
        mpn=FieldExtraction.missing(),
        model_attributes={},
        price=FieldExtraction.present(Money(Decimal("100.00"), "MAD")),
        currency=FieldExtraction.present("MAD"),
        availability=FieldExtraction.present("in_stock"),
        images=FieldExtraction.missing(),
        observed_at=OBSERVED_AT,
        raw_payload={"title": "Samsung Galaxy S25"},
    )


async def test_unique_gtin_candidate_matches(db_session):
    product = await _product(db_session)
    await _gtin_claim(db_session, product)
    candidate = build_extraction_candidate(_extraction(), SMARTPHONE_REGISTRY)
    discovery = await ProductCandidateRepository(db_session).discover(
        gtins=(Gtin.parse(GTIN_A),)
    )

    decision = await CandidateMatchingService(db_session).decide(candidate, discovery)

    assert decision.decision is CandidateDecision.MATCHED
    assert decision.matched_product_id == product.id
    assert decision.evaluations[0].classification is EvaluationClass.MATCH


async def test_no_candidates_is_provisional(db_session):
    await _product(db_session)
    candidate = build_extraction_candidate(_extraction(), SMARTPHONE_REGISTRY)
    discovery = await ProductCandidateRepository(db_session).discover(
        gtins=(Gtin.parse(GTIN_A),)
    )

    decision = await CandidateMatchingService(db_session).decide(candidate, discovery)

    assert decision.decision is CandidateDecision.PROVISIONAL
    assert decision.matched_product_id is None


async def test_six_complete_candidates_are_not_evaluated(db_session):
    for _ in range(6):
        product = await _product(db_session)
        await _gtin_claim(db_session, product)

    candidate = build_extraction_candidate(_extraction(), SMARTPHONE_REGISTRY)
    discovery = await ProductCandidateRepository(db_session).discover(
        gtins=(Gtin.parse(GTIN_A),)
    )

    decision = await CandidateMatchingService(db_session).decide(candidate, discovery)

    assert len(discovery.candidates) == 6
    assert decision.decision is CandidateDecision.NEEDS_REVIEW
    assert decision.evaluations == ()


async def test_provisional_products_are_not_evaluated(db_session):
    product = await _product(db_session, status="provisional")
    await _gtin_claim(db_session, product)
    candidate = build_extraction_candidate(_extraction(), SMARTPHONE_REGISTRY)
    discovery = await ProductCandidateRepository(db_session).discover(
        gtins=(Gtin.parse(GTIN_A),)
    )

    decision = await CandidateMatchingService(db_session).decide(candidate, discovery)

    assert discovery.is_empty is True
    assert decision.decision is CandidateDecision.PROVISIONAL


async def test_candidate_loading_query_count_is_bounded(engine, db_session):
    product = await _product(db_session)
    await _gtin_claim(db_session, product)
    candidate = build_extraction_candidate(_extraction(), SMARTPHONE_REGISTRY)
    discovery = await ProductCandidateRepository(db_session).discover(
        gtins=(Gtin.parse(GTIN_A),)
    )

    statements = []

    def before_cursor(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", before_cursor)
    try:
        await CandidateMatchingService(db_session).decide(candidate, discovery)
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", before_cursor)

    selects = [
        statement
        for statement in statements
        if statement.lstrip().upper().startswith("SELECT")
    ]
    assert len(selects) <= 8
