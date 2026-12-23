import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import event, func, select

from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeMeasure,
    AttributeUnit,
    AttributeValue,
    CategoricalValue,
    DisplayResolution,
    InvalidAttributeValue,
    OperatingSystem,
    Version,
)
from app.domain.normalization.attributes import (
    AttributeDefinition,
    AttributeRegistry,
    AttributeRole,
    AttributeValueKind,
    Vocabulary,
)
from app.domain.normalization.identifiers import (
    Gtin,
    GtinRole,
    IdentifierScheme,
    InvalidIdentifier,
    Mpn,
)
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit
from app.domain.normalization.values import Evidence, SourceKind, SourceRef, ValueState
from app.models import (
    Product,
    ProductAttributeEvidence,
    ProductIdentifierClaim,
    ProductIdentifierEvidence,
    ProductIdentifierObservation,
    ProductListing,
    Retailer,
)
from app.repositories.attribute_evidence import AttributeEvidenceRepository
from app.repositories.product_identifier import ProductIdentifierRepository
from app.repositories.product_normalization import ProductNormalizationRepository

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

GTIN_A = "4006381333931"
GTIN_B = "96385074"
STORAGE = AttributeKey("storage")


async def _product(session, generation: int = 1) -> Product:
    product = Product(name="Test product", attributes={})
    product.normalization_generation = generation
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


def _source(field: str = "title", listing_id=None, span=None) -> SourceRef:
    return SourceRef(SourceKind.LISTING_TITLE, field, listing_id, span)


async def _record_attribute(
    repository: AttributeEvidenceRepository,
    product: Product,
    value,
    *,
    state: ValueState = ValueState.EXPLICIT,
    generation: int | None = 1,
    listing_id=None,
    span=None,
    version: str = "v1",
) -> Evidence:
    record = Evidence(
        value=value,
        state=state,
        source=_source(listing_id=listing_id, span=span),
    )
    await repository.record(
        product.id,
        record,
        generation=generation,
        normalization_version=version,
    )
    return record


def _storage(gigabytes: int) -> AttributeValue:
    return AttributeValue(STORAGE, (Quantity(Decimal(gigabytes), Unit.GB),))


# --- Attribute evidence ---------------------------------------------------


async def test_valid_attribute_evidence_round_trips(db_session):
    product = await _product(db_session)
    listing = await _listing(db_session, product)
    repository = AttributeEvidenceRepository(db_session)

    original = AttributeValue(
        STORAGE,
        (Quantity(Decimal("256.00"), Unit.GB, "Go"),),
        raw_text=("256 Go",),
        is_complete=True,
    )
    await _record_attribute(
        repository,
        product,
        original,
        listing_id=listing.id,
        span=(0, 6),
    )
    await db_session.flush()

    attributes = await repository.load_active(product.id, SMARTPHONE_REGISTRY)
    resolution = attributes.require(STORAGE)

    assert resolution.value == original
    assert resolution.state is ValueState.EXPLICIT
    assert resolution.evidence[0].source.listing_id == listing.id
    assert resolution.evidence[0].source.text_span == (0, 6)


async def test_invalid_attribute_evidence_round_trips(db_session):
    product = await _product(db_session)
    repository = AttributeEvidenceRepository(db_session)
    original = InvalidAttributeValue(STORAGE, "256 XB", "unknown_unit")

    await _record_attribute(repository, product, original, state=ValueState.UNKNOWN)
    await db_session.flush()

    resolution = (
        await repository.load_active(product.id, SMARTPHONE_REGISTRY)
    ).require(STORAGE)

    assert resolution.state is ValueState.UNKNOWN
    assert resolution.value is None
    assert resolution.evidence[0].value == original


async def test_every_scalar_codec_type_through_repository(db_session):
    registry = AttributeRegistry(
        "test.codec",
        (
            AttributeDefinition(
                key=AttributeKey("text"),
                kind=AttributeValueKind.TEXT,
                role=AttributeRole.DESCRIPTIVE,
                allowed_scalar_types=(NormalizedText,),
            ),
            AttributeDefinition(
                key=AttributeKey("quantity"),
                kind=AttributeValueKind.MEASUREMENT,
                role=AttributeRole.DESCRIPTIVE,
                allowed_scalar_types=(Quantity,),
                allowed_units=(Unit.GB,),
                canonical_unit=Unit.GB,
            ),
            AttributeDefinition(
                key=AttributeKey("measure"),
                kind=AttributeValueKind.MEASUREMENT,
                role=AttributeRole.DESCRIPTIVE,
                allowed_scalar_types=(AttributeMeasure,),
                allowed_units=(AttributeUnit.GHZ,),
                canonical_unit=AttributeUnit.GHZ,
            ),
            AttributeDefinition(
                key=AttributeKey("flag"),
                kind=AttributeValueKind.BOOLEAN,
                role=AttributeRole.DESCRIPTIVE,
                allowed_scalar_types=(bool,),
            ),
            AttributeDefinition(
                key=AttributeKey("categorical"),
                kind=AttributeValueKind.CATEGORICAL,
                role=AttributeRole.DESCRIPTIVE,
                allowed_scalar_types=(CategoricalValue,),
                vocabulary=Vocabulary("test", is_open=True),
            ),
            AttributeDefinition(
                key=AttributeKey("resolution"),
                kind=AttributeValueKind.STRUCTURED,
                role=AttributeRole.DESCRIPTIVE,
                allowed_scalar_types=(DisplayResolution,),
            ),
            AttributeDefinition(
                key=AttributeKey("version"),
                kind=AttributeValueKind.STRUCTURED,
                role=AttributeRole.DESCRIPTIVE,
                allowed_scalar_types=(Version,),
            ),
            AttributeDefinition(
                key=AttributeKey("os"),
                kind=AttributeValueKind.STRUCTURED,
                role=AttributeRole.DESCRIPTIVE,
                allowed_scalar_types=(OperatingSystem,),
            ),
            AttributeDefinition(
                key=AttributeKey("gtin"),
                kind=AttributeValueKind.IDENTIFIER,
                role=AttributeRole.DESCRIPTIVE,
                allowed_scalar_types=(Gtin,),
            ),
            AttributeDefinition(
                key=AttributeKey("mpn"),
                kind=AttributeValueKind.IDENTIFIER,
                role=AttributeRole.DESCRIPTIVE,
                allowed_scalar_types=(Mpn,),
            ),
        ),
    )
    product = await _product(db_session)
    repository = AttributeEvidenceRepository(db_session)

    scalars = {
        "text": NormalizedText("  iPhone 15+ "),
        "quantity": Quantity(Decimal("256.00"), Unit.GB, "Go"),
        "measure": AttributeMeasure(Decimal("2.4"), AttributeUnit.GHZ, "GHz"),
        "flag": True,
        "categorical": CategoricalValue("test", "alpha", "Alpha"),
        "resolution": DisplayResolution.from_axes(2400, 1080, "2400x1080"),
        "version": Version(5, 3),
        "os": OperatingSystem("android", Version(15), "Android 15"),
        "gtin": Gtin.parse(GTIN_A),
        "mpn": Mpn("sm-s938b", "samsung"),
    }
    for key, scalar in scalars.items():
        await _record_attribute(
            repository,
            product,
            AttributeValue(AttributeKey(key), (scalar,)),
        )
    await db_session.flush()

    attributes = await repository.load_active(product.id, registry)

    for key, scalar in scalars.items():
        assert attributes.require(AttributeKey(key)).value.values == (scalar,)


async def test_multiple_and_conflicting_evidence_reconstruct(db_session):
    product = await _product(db_session)
    repository = AttributeEvidenceRepository(db_session)
    manual = _storage(256)
    extracted = _storage(512)

    await _record_attribute(
        repository, product, manual, state=ValueState.MANUAL, generation=None
    )
    await _record_attribute(repository, product, extracted, state=ValueState.EXTRACTED)
    await db_session.flush()

    resolution = (
        await repository.load_active(product.id, SMARTPHONE_REGISTRY)
    ).require(STORAGE)

    assert len(resolution.evidence) == 2
    assert resolution.value == manual
    assert resolution.state is ValueState.CONFLICTING


async def test_unknown_and_ambiguous_states_are_preserved(db_session):
    product = await _product(db_session)
    repository = AttributeEvidenceRepository(db_session)

    await _record_attribute(
        repository,
        product,
        InvalidAttributeValue(STORAGE, "??", "unknown"),
        state=ValueState.UNKNOWN,
    )
    await _record_attribute(
        repository,
        product,
        InvalidAttributeValue(AttributeKey("color"), "black or white", "ambiguous"),
        state=ValueState.AMBIGUOUS,
    )
    await db_session.flush()

    attributes = await repository.load_active(product.id, SMARTPHONE_REGISTRY)

    assert attributes.require(STORAGE).state is ValueState.UNKNOWN
    assert attributes.require(AttributeKey("color")).state is ValueState.AMBIGUOUS


async def test_manual_evidence_is_generation_independent(db_session):
    product = await _product(db_session)
    repository = AttributeEvidenceRepository(db_session)

    await _record_attribute(
        repository, product, _storage(256), state=ValueState.MANUAL, generation=None
    )
    product.normalization_generation = 7
    await db_session.flush()

    attributes = await repository.load_active(product.id, SMARTPHONE_REGISTRY)

    assert attributes.require(STORAGE).value == _storage(256)


async def test_superseded_manual_and_historical_evidence_are_excluded(db_session):
    product = await _product(db_session)
    repository = AttributeEvidenceRepository(db_session)
    manual = _storage(256)
    await _record_attribute(
        repository, product, manual, state=ValueState.MANUAL, generation=None
    )
    await _record_attribute(repository, product, _storage(128), generation=1)
    await db_session.flush()

    await repository.supersede_manual_evidence(
        product.id,
        await db_session.scalar(
            select(ProductAttributeEvidence.evidence_hash).where(
                ProductAttributeEvidence.state == "manual"
            )
        ),
        superseded_at=datetime.now(UTC),
    )
    product.normalization_generation = 2
    await db_session.flush()

    attributes = await repository.load_active(product.id, SMARTPHONE_REGISTRY)

    assert attributes.entries == ()


async def test_attribute_evidence_insert_is_idempotent(db_session):
    product = await _product(db_session)
    repository = AttributeEvidenceRepository(db_session)

    await _record_attribute(repository, product, _storage(256))
    await _record_attribute(repository, product, _storage(256))
    await db_session.flush()

    count = await db_session.scalar(
        select(func.count()).select_from(ProductAttributeEvidence)
    )
    assert count == 1


async def test_listing_deletion_clears_provenance_but_keeps_evidence(db_session):
    product = await _product(db_session)
    listing = await _listing(db_session, product)
    repository = AttributeEvidenceRepository(db_session)
    await _record_attribute(repository, product, _storage(256), listing_id=listing.id)
    await db_session.commit()

    await db_session.delete(listing)
    await db_session.commit()

    resolution = (
        await repository.load_active(product.id, SMARTPHONE_REGISTRY)
    ).require(STORAGE)
    assert resolution.evidence[0].source.listing_id is None


# --- Identifiers ----------------------------------------------------------


async def _claim_gtin(
    repository, product, code=GTIN_A, role=GtinRole.UNIT, generation=1
):
    return await repository.upsert_gtin_claim(
        product.id,
        Gtin.parse(code),
        role,
        is_valid=True,
        normalization_version="v1",
        generation=generation,
    )


async def _claim_mpn(
    repository, product, value="SM-S938B", scope="samsung", generation=1
):
    return await repository.upsert_mpn_claim(
        product.id,
        Mpn(value, scope),
        is_valid=True,
        normalization_version="v1",
        generation=generation,
    )


async def test_identifier_claims_round_trip(db_session):
    product = await _product(db_session)
    repository = ProductIdentifierRepository(db_session)

    unit = await _claim_gtin(repository, product, role=GtinRole.UNIT)
    multipack = await _claim_gtin(repository, product, GTIN_B, GtinRole.MULTIPACK)
    scoped = await _claim_mpn(repository, product)
    unscoped = await _claim_mpn(repository, product, "OTHER", None)
    for claim_id in (unit, multipack, scoped, unscoped):
        await repository.record_evidence(
            claim_id,
            state=ValueState.EXTRACTED,
            source=_source(),
            generation=1,
        )
    await db_session.flush()

    identifiers = await repository.load_active(product.id)

    assert {claim.role for claim in identifiers.gtin_claims} == {
        GtinRole.UNIT,
        GtinRole.MULTIPACK,
    }
    assert len(identifiers.mpn_claims) == 2


async def test_identifier_partial_uniqueness_and_forward_generation(db_session):
    product = await _product(db_session)
    repository = ProductIdentifierRepository(db_session)

    first = await _claim_gtin(repository, product, generation=2)
    second = await _claim_gtin(repository, product, generation=1)
    other_role = await _claim_gtin(repository, product, role=GtinRole.MULTIPACK)
    scoped = await _claim_mpn(repository, product, scope="samsung")
    other_scope = await _claim_mpn(repository, product, scope="sony")
    await db_session.flush()

    assert first == second
    assert first != other_role
    assert scoped != other_scope
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductIdentifierClaim)
        )
        == 4
    )

    claim = await db_session.get(ProductIdentifierClaim, first)
    assert claim.last_generation == 2


async def test_identifier_evidence_is_idempotent_and_manual(db_session):
    product = await _product(db_session)
    repository = ProductIdentifierRepository(db_session)
    claim_id = await _claim_gtin(repository, product)
    source = _source()

    first = await repository.record_evidence(
        claim_id, state=ValueState.EXTRACTED, source=source, generation=1
    )
    second = await repository.record_evidence(
        claim_id, state=ValueState.EXTRACTED, source=source, generation=1
    )
    manual = await repository.record_evidence(
        claim_id, state=ValueState.MANUAL, source=_source("manual"), generation=None
    )
    await db_session.flush()

    assert first == second
    assert manual != first
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductIdentifierEvidence)
        )
        == 2
    )


async def test_identifier_evidence_concurrent_inserts_are_safe(
    session_factory, db_session
):
    product = await _product(db_session)
    repository = ProductIdentifierRepository(db_session)
    claim_id = await _claim_gtin(repository, product)
    await db_session.commit()

    async def insert_once():
        async with session_factory() as session:
            local = ProductIdentifierRepository(session)
            await local.record_evidence(
                claim_id,
                state=ValueState.EXTRACTED,
                source=_source(),
                generation=1,
            )
            await session.commit()

    await asyncio.gather(insert_once(), insert_once())

    async with session_factory() as session:
        count = await session.scalar(
            select(func.count()).select_from(ProductIdentifierEvidence)
        )
    assert count == 1


async def test_manual_correction_and_withdrawal(db_session):
    product = await _product(db_session)
    repository = ProductIdentifierRepository(db_session)
    claim_id = await _claim_gtin(repository, product)
    await repository.record_evidence(
        claim_id,
        state=ValueState.EXTRACTED,
        source=_source(),
        generation=1,
    )

    first = await repository.record_evidence(
        claim_id,
        state=ValueState.MANUAL,
        source=_source("manual"),
        raw_text="A",
        generation=None,
    )
    await repository.supersede_manual_evidence(
        claim_id, first, superseded_at=datetime.now(UTC)
    )
    second = await repository.record_evidence(
        claim_id,
        state=ValueState.MANUAL,
        source=_source("manual"),
        raw_text="B",
        generation=None,
    )
    await db_session.flush()

    identifiers = await repository.load_active(product.id)
    states = {
        evidence.state
        for claim in identifiers.gtin_claims
        for evidence in claim.evidence
    }
    assert ValueState.MANUAL in states

    assert (
        await repository.supersede_manual_evidence(
            claim_id, second, superseded_at=datetime.now(UTC)
        )
        == 1
    )
    await db_session.flush()

    identifiers = await repository.load_active(product.id)
    states = {
        evidence.state
        for claim in identifiers.gtin_claims
        for evidence in claim.evidence
    }
    assert ValueState.MANUAL not in states
    assert ValueState.EXTRACTED in states


async def test_claim_disappearance_and_reappearance(db_session):
    product = await _product(db_session)
    repository = ProductIdentifierRepository(db_session)
    claim_id = await _claim_gtin(repository, product, generation=1)
    await repository.record_evidence(
        claim_id, state=ValueState.EXTRACTED, source=_source(), generation=1
    )
    await db_session.flush()

    product.normalization_generation = 2
    await db_session.flush()
    assert (await repository.load_active(product.id)).gtin_claims == ()

    await _claim_gtin(repository, product, generation=2)
    await repository.record_evidence(
        claim_id, state=ValueState.EXTRACTED, source=_source(), generation=2
    )
    await db_session.flush()

    assert len((await repository.load_active(product.id)).gtin_claims) == 1


# --- Transactions ---------------------------------------------------------


async def test_repository_does_not_commit(db_session):
    product = await _product(db_session)
    repository = AttributeEvidenceRepository(db_session)
    await _record_attribute(repository, product, _storage(256))
    await db_session.flush()

    await db_session.rollback()

    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductAttributeEvidence)
        )
        == 0
    )


async def test_multiple_repositories_share_one_transaction(db_session):
    product = await _product(db_session)
    attributes = AttributeEvidenceRepository(db_session)
    identifiers = ProductIdentifierRepository(db_session)

    await _record_attribute(attributes, product, _storage(256))
    await _claim_gtin(identifiers, product)
    await db_session.commit()

    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductAttributeEvidence)
        )
        == 1
    )
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductIdentifierClaim)
        )
        == 1
    )


async def test_failed_dependent_insert_rolls_back_the_transaction(db_session):
    product = await _product(db_session)
    attributes = AttributeEvidenceRepository(db_session)
    identifiers = ProductIdentifierRepository(db_session)

    await _record_attribute(attributes, product, _storage(256))
    with pytest.raises(LookupError):
        await identifiers.record_evidence(
            uuid4(),
            state=ValueState.EXTRACTED,
            source=_source(),
            generation=1,
        )
    await db_session.rollback()

    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductAttributeEvidence)
        )
        == 0
    )


async def test_product_normalization_metadata_update(db_session):
    product = await _product(db_session)
    repository = ProductNormalizationRepository(db_session)

    updated = await repository.update_metadata(
        product.id,
        normalization_version="v2",
        rules_rank=3,
        normalized_name="samsung galaxy s25",
        normalized_brand="samsung",
        manufacturer="Samsung",
        normalized_at=datetime.now(UTC),
    )
    await db_session.flush()

    assert updated.normalization_version == "v2"
    assert updated.normalization_rules_rank == 3
    assert await repository.get_generation(product.id) == 1

    with pytest.raises(LookupError):
        await repository.update_metadata(
            uuid4(), normalization_version="v2", rules_rank=3
        )


# --- Rejected identifier observations -------------------------------------


async def test_invalid_gtin_observation_round_trips(db_session):
    product = await _product(db_session)
    listing = await _listing(db_session, product)
    repository = ProductIdentifierRepository(db_session)
    invalid = InvalidIdentifier(
        IdentifierScheme.GTIN, "not-a-gtin", "invalid check digit"
    )
    source = _source(listing_id=listing.id, span=(0, 9))

    digest = await repository.record_observation(
        product.id,
        invalid,
        source=source,
        generation=1,
        normalization_version="v1",
    )
    await db_session.flush()

    identifiers = await repository.load_active(product.id)
    assert identifiers.gtin_claims == ()
    assert identifiers.mpn_claims == ()
    assert len(identifiers.rejected) == 1

    rebuilt = identifiers.rejected[0]
    assert rebuilt.value == invalid
    assert rebuilt.state is ValueState.UNKNOWN
    assert rebuilt.source.listing_id == listing.id
    assert rebuilt.source.text_span == (0, 9)

    product.normalization_generation = 2
    await db_session.flush()
    assert (
        await repository.record_observation(
            product.id,
            invalid,
            source=source,
            generation=2,
            normalization_version="v1",
        )
        == digest
    )
    await db_session.flush()

    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductIdentifierObservation)
        )
        == 1
    )
    assert len((await repository.load_active(product.id)).rejected) == 1


async def test_invalid_mpn_observation_round_trips(db_session):
    product = await _product(db_session)
    repository = ProductIdentifierRepository(db_session)
    invalid = InvalidIdentifier(IdentifierScheme.MPN, "bad-mpn", "invalid MPN")

    await repository.record_observation(
        product.id,
        invalid,
        source=_source(),
        generation=1,
        normalization_version="v1",
    )
    await db_session.flush()

    rejected = (await repository.load_active(product.id)).rejected
    assert len(rejected) == 1
    assert rejected[0].value == invalid


async def test_invalid_observations_are_distinguishable(db_session):
    product = await _product(db_session)
    repository = ProductIdentifierRepository(db_session)

    for value, reason in (("bad-1", "reason one"), ("bad-2", "reason two")):
        await repository.record_observation(
            product.id,
            InvalidIdentifier(IdentifierScheme.GTIN, value, reason),
            source=_source(),
            generation=1,
            normalization_version="v1",
        )
    await db_session.flush()

    rejected = (await repository.load_active(product.id)).rejected
    assert {item.value.original for item in rejected} == {"bad-1", "bad-2"}


async def test_listing_deletion_clears_observation_provenance(db_session):
    product = await _product(db_session)
    listing = await _listing(db_session, product)
    repository = ProductIdentifierRepository(db_session)
    await repository.record_observation(
        product.id,
        InvalidIdentifier(IdentifierScheme.GTIN, "bad", "reason"),
        source=_source(listing_id=listing.id),
        generation=1,
        normalization_version="v1",
    )
    await db_session.commit()

    await db_session.delete(listing)
    await db_session.commit()

    row = await db_session.scalar(select(ProductIdentifierObservation))
    assert row is not None
    assert row.listing_id is None


async def test_observation_history_and_reappearance(db_session):
    product = await _product(db_session)
    repository = ProductIdentifierRepository(db_session)
    invalid = InvalidIdentifier(IdentifierScheme.GTIN, "bad", "reason")
    source = _source()

    await repository.record_observation(
        product.id, invalid, source=source, generation=1, normalization_version="v1"
    )
    await db_session.flush()
    assert len((await repository.load_active(product.id)).rejected) == 1

    product.normalization_generation = 2
    await db_session.flush()
    assert (await repository.load_active(product.id)).rejected == ()
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductIdentifierObservation)
        )
        == 1
    )

    product.normalization_generation = 3
    await db_session.flush()
    await repository.record_observation(
        product.id, invalid, source=source, generation=3, normalization_version="v1"
    )
    assert len((await repository.load_active(product.id)).rejected) == 1


async def test_observation_rollback(db_session):
    product = await _product(db_session)
    repository = ProductIdentifierRepository(db_session)
    await repository.record_observation(
        product.id,
        InvalidIdentifier(IdentifierScheme.GTIN, "bad", "reason"),
        source=_source(),
        generation=1,
        normalization_version="v1",
    )
    await db_session.flush()

    await db_session.rollback()

    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductIdentifierObservation)
        )
        == 0
    )


# --- Batched identifier loading -------------------------------------------


async def test_load_active_many_reconstructs_and_is_bounded(engine, db_session):
    first = await _product(db_session)
    second = await _product(db_session)
    repository = ProductIdentifierRepository(db_session)

    first_gtin = await repository.upsert_gtin_claim(
        first.id,
        Gtin.parse("4006381333931"),
        GtinRole.UNIT,
        is_valid=True,
        normalization_version="v1",
        generation=1,
    )
    first_mpn = await repository.upsert_mpn_claim(
        first.id,
        Mpn("SM-S938B", "samsung"),
        is_valid=True,
        normalization_version="v1",
        generation=1,
    )
    second_gtin = await repository.upsert_gtin_claim(
        second.id,
        Gtin.parse("96385074"),
        GtinRole.MULTIPACK,
        is_valid=True,
        normalization_version="v1",
        generation=1,
    )

    for claim_id in (first_gtin, first_mpn, second_gtin):
        await repository.record_evidence(
            claim_id,
            state=ValueState.EXTRACTED,
            source=_source(),
            generation=1,
        )

    manual = await repository.record_evidence(
        first_gtin,
        state=ValueState.MANUAL,
        source=_source("manual"),
        generation=None,
    )
    await repository.supersede_manual_evidence(
        first_gtin, manual, superseded_at=datetime.now(UTC)
    )
    await repository.record_observation(
        first.id,
        InvalidIdentifier(IdentifierScheme.GTIN, "bad", "reason"),
        source=_source(),
        generation=1,
        normalization_version="v1",
    )
    await db_session.flush()

    statements = []

    def before_cursor(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", before_cursor)
    try:
        results = await repository.load_active_many((first.id, second.id))
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", before_cursor)

    selects = [
        statement
        for statement in statements
        if statement.lstrip().upper().startswith("SELECT")
    ]
    assert len(selects) <= 4

    assert set(results) == {first.id, second.id}
    assert len(results[first.id].gtin_claims) == 1
    assert len(results[first.id].mpn_claims) == 1
    assert len(results[first.id].rejected) == 1
    assert len(results[second.id].gtin_claims) == 1
    assert results[second.id].gtin_claims[0].role is GtinRole.MULTIPACK

    assert await repository.load_active(first.id) == results[first.id]


async def test_load_active_many_empty_and_missing(engine, db_session):
    repository = ProductIdentifierRepository(db_session)

    statements = []

    def before_cursor(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", before_cursor)
    try:
        assert await repository.load_active_many(()) == {}
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", before_cursor)

    selects = [
        statement
        for statement in statements
        if statement.lstrip().upper().startswith("SELECT")
    ]
    assert selects == []

    product = await _product(db_session)
    result = await repository.load_active_many((product.id, uuid4()))
    assert set(result) == {product.id}
