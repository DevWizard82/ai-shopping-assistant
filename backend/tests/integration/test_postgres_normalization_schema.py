from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.models import (
    PriceHistory,
    Product,
    ProductAttributeEvidence,
    ProductIdentifierClaim,
    ProductIdentifierEvidence,
    ProductListing,
    Retailer,
)

pytestmark = [pytest.mark.integration, pytest.mark.postgres]


async def _product(session) -> Product:
    product = Product(name="Test product", attributes={})
    session.add(product)
    await session.flush()
    return product


async def _listing(session, product: Product) -> ProductListing:
    retailer = Retailer(name=f"retailer-{uuid4()}", is_active=True)
    session.add(retailer)
    await session.flush()

    listing = ProductListing(
        product_id=product.id,
        retailer_id=retailer.id,
        title="Offer",
        url="https://example.com/offer",
        price=Decimal("10.00"),
    )
    session.add(listing)
    await session.flush()
    return listing


_UNSET = object()


def _attribute_evidence(
    product_id,
    listing_id=None,
    *,
    evidence_hash="a" * 64,
    payload_kind="valid",
    state="explicit",
    raw_text=_UNSET,
    canonical_values=_UNSET,
    is_complete=_UNSET,
    invalid_reason=_UNSET,
    last_generation=1,
    superseded_at=None,
    text_span_start=None,
    text_span_end=None,
) -> ProductAttributeEvidence:
    if raw_text is _UNSET:
        raw_text = ["256 GB"] if payload_kind == "valid" else "256 XB"

    if payload_kind == "valid":
        if canonical_values is _UNSET:
            canonical_values = [{"kind": "boolean", "value": True}]
        if is_complete is _UNSET:
            is_complete = False
        if invalid_reason is _UNSET:
            invalid_reason = None
    else:
        canonical_values = None
        if is_complete is _UNSET:
            is_complete = None
        if invalid_reason is _UNSET:
            invalid_reason = "unknown_unit"

    return ProductAttributeEvidence(
        product_id=product_id,
        attribute_key="storage",
        listing_id=listing_id,
        payload_kind=payload_kind,
        state=state,
        source_kind="listing_title",
        source_field="title",
        text_span_start=text_span_start,
        text_span_end=text_span_end,
        raw_text=raw_text,
        canonical_values=canonical_values,
        is_complete=is_complete,
        invalid_reason=invalid_reason,
        codec_version="1",
        normalization_version="v1",
        last_generation=last_generation,
        evidence_hash=evidence_hash,
        superseded_at=superseded_at,
    )


def _identifier(
    product_id,
    *,
    scheme="gtin",
    value="4006381333931",
    role="unit",
    scope=None,
    last_generation=1,
) -> ProductIdentifierClaim:
    return ProductIdentifierClaim(
        product_id=product_id,
        scheme=scheme,
        value=value,
        original_value=value,
        role=role,
        manufacturer_scope=scope,
        is_valid=True,
        normalization_version="v1",
        last_generation=last_generation,
    )


def _identifier_evidence(
    identifier_id,
    *,
    evidence_hash="a" * 64,
    state="extracted",
    generation=1,
    superseded_at=None,
) -> ProductIdentifierEvidence:
    return ProductIdentifierEvidence(
        identifier_id=identifier_id,
        state=state,
        source_kind="listing_title",
        source_field="title",
        codec_version="1",
        evidence_hash=evidence_hash,
        generation=generation,
        superseded_at=superseded_at,
    )


async def _expect_integrity_error(session, instance) -> None:
    savepoint = await session.begin_nested()
    session.add(instance)
    with pytest.raises(IntegrityError):
        await session.flush()
    await savepoint.rollback()


# --- Schema -----------------------------------------------------------------


async def test_new_columns_and_tables_exist(engine):
    async with engine.connect() as connection:
        columns = set(
            (
                await connection.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = 'products'"
                    )
                )
            )
            .scalars()
            .all()
        )
        tables = set(
            (
                await connection.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                )
            )
            .scalars()
            .all()
        )

    assert {
        "normalized_name",
        "normalized_brand",
        "manufacturer",
        "normalization_version",
        "normalization_rules_rank",
        "normalization_generation",
        "normalized_at",
    } <= columns
    assert {
        "product_attribute_evidence",
        "product_identifiers",
        "product_identifier_evidence",
    } <= tables


async def test_existing_catalogue_models_still_persist(db_session):
    product = await _product(db_session)
    listing = await _listing(db_session, product)
    db_session.add(
        PriceHistory(
            listing_id=listing.id,
            listing_reference=listing.id,
            price=Decimal("9.99"),
            currency="MAD",
            observed_at=datetime.now(UTC),
            source_kind="manual",
            observation_key=str(uuid4()),
        )
    )
    await db_session.commit()

    assert await db_session.scalar(select(func.count()).select_from(Product)) == 1
    assert (
        await db_session.scalar(select(func.count()).select_from(ProductListing)) == 1
    )
    assert await db_session.scalar(select(func.count()).select_from(PriceHistory)) == 1


# --- Attribute evidence constraints ---------------------------------------


async def test_attribute_evidence_payload_checks(db_session):
    product = await _product(db_session)

    await _expect_integrity_error(
        db_session,
        _attribute_evidence(
            product.id,
            raw_text="not-an-array",
            payload_kind="valid",
        ),
    )
    await _expect_integrity_error(
        db_session,
        _attribute_evidence(
            product.id,
            raw_text=["not-a-string"],
            payload_kind="invalid",
        ),
    )
    await _expect_integrity_error(
        db_session,
        _attribute_evidence(product.id, canonical_values=None),
    )
    await _expect_integrity_error(
        db_session,
        _attribute_evidence(
            product.id,
            payload_kind="invalid",
            raw_text="256 XB",
            invalid_reason="unknown_unit",
            is_complete=False,
        ),
    )


async def test_attribute_evidence_span_check(db_session):
    product = await _product(db_session)
    row = _attribute_evidence(product.id, text_span_start=5, text_span_end=3)

    await _expect_integrity_error(db_session, row)


async def test_attribute_evidence_manual_generation_and_supersession(db_session):
    product = await _product(db_session)

    await _expect_integrity_error(
        db_session,
        _attribute_evidence(product.id, state="manual", last_generation=1),
    )
    await _expect_integrity_error(
        db_session,
        _attribute_evidence(
            product.id,
            state="extracted",
            superseded_at=datetime.now(UTC),
        ),
    )


async def test_attribute_evidence_uniqueness_is_product_scoped(db_session):
    first = await _product(db_session)
    second = await _product(db_session)
    row = _attribute_evidence(first.id, evidence_hash="b" * 64)
    db_session.add(row)
    await db_session.flush()

    await _expect_integrity_error(
        db_session,
        _attribute_evidence(first.id, evidence_hash="b" * 64),
    )

    db_session.add(_attribute_evidence(second.id, evidence_hash="b" * 64))
    await db_session.flush()


# --- Identifier constraints -----------------------------------------------


async def test_gtin_partial_uniqueness(db_session):
    first = await _product(db_session)
    second = await _product(db_session)
    claim = _identifier(first.id)
    db_session.add(claim)
    await db_session.flush()

    await _expect_integrity_error(db_session, _identifier(first.id))

    db_session.add(_identifier(first.id, role="multipack"))
    db_session.add(_identifier(second.id))
    await db_session.flush()


async def test_mpn_partial_uniqueness(db_session):
    product = await _product(db_session)
    db_session.add(
        _identifier(
            product.id,
            scheme="mpn",
            value="SM-S938B",
            role=None,
            scope="samsung",
        )
    )
    await db_session.flush()

    await _expect_integrity_error(
        db_session,
        _identifier(
            product.id,
            scheme="mpn",
            value="SM-S938B",
            role=None,
            scope="samsung",
        ),
    )

    db_session.add(
        _identifier(
            product.id,
            scheme="mpn",
            value="SM-S938B",
            role=None,
            scope="sony",
        )
    )
    await db_session.flush()

    db_session.add(
        _identifier(
            product.id,
            scheme="mpn",
            value="UNSCOPED",
            role=None,
            scope=None,
        )
    )
    await db_session.flush()

    await _expect_integrity_error(
        db_session,
        _identifier(
            product.id,
            scheme="mpn",
            value="UNSCOPED",
            role=None,
            scope=None,
        ),
    )


async def test_identifier_shape_checks(db_session):
    product = await _product(db_session)

    await _expect_integrity_error(
        db_session,
        _identifier(product.id, role=None),
    )
    await _expect_integrity_error(
        db_session,
        _identifier(product.id, scheme="mpn", role="unit", scope="samsung"),
    )


async def test_identifier_evidence_uniqueness_and_manual_generation(db_session):
    product = await _product(db_session)
    claim = _identifier(product.id)
    db_session.add(claim)
    await db_session.flush()

    db_session.add(_identifier_evidence(claim.id))
    await db_session.flush()

    await _expect_integrity_error(db_session, _identifier_evidence(claim.id))

    await _expect_integrity_error(
        db_session,
        _identifier_evidence(
            claim.id,
            evidence_hash="c" * 64,
            state="manual",
            generation=1,
        ),
    )


# --- Foreign keys ---------------------------------------------------------


async def test_attribute_evidence_foreign_keys(db_session):
    product = await _product(db_session)
    listing = await _listing(db_session, product)
    row = _attribute_evidence(product.id, listing.id)
    db_session.add(row)
    await db_session.commit()

    await db_session.delete(listing)
    await db_session.commit()
    await db_session.refresh(row)
    assert row.listing_id is None

    await db_session.delete(product)
    await db_session.commit()
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductAttributeEvidence)
        )
        == 0
    )


async def test_identifier_evidence_cascades(db_session):
    product = await _product(db_session)
    claim = _identifier(product.id)
    db_session.add(claim)
    await db_session.flush()
    db_session.add(_identifier_evidence(claim.id))
    await db_session.commit()

    await db_session.delete(claim)
    await db_session.commit()

    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductIdentifierEvidence)
        )
        == 0
    )
