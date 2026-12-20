from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.cache.keys import PRODUCT_LIST_PREFIX, product_item
from app.domain.normalization.attribute_values import AttributeKey, AttributeValue
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.domain.normalization.units import Quantity, Unit
from app.domain.normalization.values import Evidence, SourceKind, SourceRef, ValueState
from app.models import (
    Product,
    ProductAttributeEvidence,
    ProductIdentifierClaim,
    ProductIdentifierEvidence,
    ProductIdentifierObservation,
)
from app.repositories.attribute_evidence import AttributeEvidenceRepository
from app.repositories.product_identifier import ProductIdentifierRepository
from app.repositories.product_normalization import ProductNormalizationRepository
from app.services import normalization
from app.services.normalization import (
    ConcurrentNormalizationError,
    NormalizationService,
    RankDowngradeDenied,
    UnsupportedCategoryError,
    resolve_attribute_registry,
    rules_rank_for,
)

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

GTIN_A = "4006381333931"
STORAGE = AttributeKey("storage")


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


class AllowDowngrade:
    def authorize(self, *, product_id, current_rank, requested_rank):
        return True


async def _product(
    session,
    *,
    category="electronics.smartphone",
    attributes=None,
    brand="Samsung",
    name="Samsung Galaxy S25",
) -> Product:
    product = Product(
        name=name,
        brand=brand,
        category=category,
        attributes=attributes if attributes is not None else {},
    )
    session.add(product)
    await session.flush()
    return product


def _service(session, cache=None) -> NormalizationService:
    return NormalizationService(session, cache)


# --- Registry resolution --------------------------------------------------


def test_registry_resolution_is_explicit():
    assert resolve_attribute_registry("electronics.smartphone") is SMARTPHONE_REGISTRY
    assert (
        resolve_attribute_registry("  ELECTRONICS.SMARTPHONE ") is SMARTPHONE_REGISTRY
    )


@pytest.mark.parametrize("category", [None, "", "apparel.clothing", "unknown"])
def test_registry_resolution_fails_without_fallback(category):
    with pytest.raises(UnsupportedCategoryError):
        resolve_attribute_registry(category)


def test_rules_rank_mapping_is_explicit():
    assert rules_rank_for("1") == 1

    with pytest.raises(ValueError, match="no rules rank"):
        rules_rank_for("2.0")


# --- Successful activation ------------------------------------------------


async def test_first_normalization_activates_generation_one(db_session):
    product = await _product(db_session)

    result = await _service(db_session).normalize_product(product.id)

    assert result.generation == 1
    assert result.rules_rank == 1
    assert (
        await ProductNormalizationRepository(db_session).get_generation(product.id) == 1
    )


async def test_same_version_run_activates_next_generation(db_session):
    product = await _product(db_session)
    service = _service(db_session)

    first = await service.normalize_product(product.id)
    second = await service.normalize_product(product.id)

    assert (first.generation, second.generation) == (1, 2)


async def test_higher_rules_rank_supersedes(db_session, monkeypatch):
    ranks = {"1": 1, "2": 2}
    monkeypatch.setattr(normalization, "rules_rank_for", lambda version: ranks[version])
    product = await _product(db_session)
    service = _service(db_session)

    await service.normalize_product(product.id, normalization_version="1")
    second = await service.normalize_product(product.id, normalization_version="2")

    assert second.rules_rank == 2
    assert second.generation == 2


async def test_lower_rules_rank_is_rejected(db_session, monkeypatch):
    ranks = {"1": 1, "2": 2}
    monkeypatch.setattr(normalization, "rules_rank_for", lambda version: ranks[version])
    product = await _product(db_session)
    service = _service(db_session)
    await service.normalize_product(product.id, normalization_version="2")

    with pytest.raises(RankDowngradeDenied):
        await service.normalize_product(product.id, normalization_version="1")


async def test_authorized_recovery_can_downgrade(db_session, monkeypatch):
    ranks = {"1": 1, "2": 2}
    monkeypatch.setattr(normalization, "rules_rank_for", lambda version: ranks[version])
    product = await _product(db_session)
    service = _service(db_session)
    await service.normalize_product(product.id, normalization_version="2")

    result = await service.normalize_product(
        product.id,
        normalization_version="1",
        downgrade_authorizer=AllowDowngrade(),
    )

    assert result.rules_rank == 1
    assert result.generation == 2


# --- Concurrency ----------------------------------------------------------


async def test_compare_and_swap_allows_only_one_activation(db_session):
    product = await _product(db_session)
    await db_session.flush()
    service = _service(db_session)

    first = await service._activate(product.id, 0, 1, "1")

    with pytest.raises(ConcurrentNormalizationError) as error:
        await service._activate(product.id, 0, 1, "1")

    assert first == 1
    assert error.value.observed_generation == 0
    assert error.value.current_generation == 1


async def test_stale_run_cannot_overwrite_and_writes_nothing(db_session, monkeypatch):
    product = await _product(db_session, brand="Samsung")
    product_id = product.id
    await _service(db_session).normalize_product(product_id)
    cache = RecordingCache()
    service = _service(db_session, cache)

    original_get = ProductNormalizationRepository.get

    async def stale_get(self, product_id):
        current = await original_get(self, product_id)
        return Product(
            id=current.id,
            name=current.name,
            brand=current.brand,
            category=current.category,
            attributes=current.attributes,
            normalization_generation=0,
            normalization_rules_rank=0,
        )

    monkeypatch.setattr(ProductNormalizationRepository, "get", stale_get)

    with pytest.raises(ConcurrentNormalizationError):
        await service.normalize_product(product_id)

    assert cache.calls == []
    assert (
        await ProductNormalizationRepository(db_session).get_generation(product_id) == 1
    )


async def test_retry_after_rereading_succeeds(db_session, monkeypatch):
    product = await _product(db_session)
    product_id = product.id
    await _service(db_session).normalize_product(product_id)

    original_get = ProductNormalizationRepository.get

    async def stale_get(self, product_id):
        current = await original_get(self, product_id)
        return Product(
            id=current.id,
            name=current.name,
            brand=current.brand,
            category=current.category,
            attributes=current.attributes,
            normalization_generation=0,
            normalization_rules_rank=0,
        )

    monkeypatch.setattr(ProductNormalizationRepository, "get", stale_get)
    with pytest.raises(ConcurrentNormalizationError):
        await _service(db_session).normalize_product(product_id)

    monkeypatch.setattr(ProductNormalizationRepository, "get", original_get)
    result = await _service(db_session).normalize_product(product_id)

    assert result.generation == 2


# --- Atomicity ------------------------------------------------------------


async def test_attribute_failure_rolls_back_activation(db_session, monkeypatch):
    product = await _product(db_session)
    product_id = product.id
    await db_session.commit()

    async def failing_record(*args, **kwargs):
        raise RuntimeError("attribute failure")

    monkeypatch.setattr(AttributeEvidenceRepository, "record", failing_record)

    with pytest.raises(RuntimeError, match="attribute failure"):
        await _service(db_session).normalize_product(product_id)

    assert (
        await ProductNormalizationRepository(db_session).get_generation(product_id) == 0
    )
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductAttributeEvidence)
        )
        == 0
    )


async def test_identifier_failure_rolls_back_everything(db_session, monkeypatch):
    product = await _product(
        db_session,
        attributes={"identifiers": [{"scheme": "gtin", "value": GTIN_A}]},
    )
    product_id = product.id
    await db_session.commit()

    async def failing_record(*args, **kwargs):
        raise RuntimeError("identifier failure")

    monkeypatch.setattr(ProductIdentifierRepository, "record_evidence", failing_record)

    with pytest.raises(RuntimeError, match="identifier failure"):
        await _service(db_session).normalize_product(product_id)

    assert (
        await ProductNormalizationRepository(db_session).get_generation(product_id) == 0
    )
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductAttributeEvidence)
        )
        == 0
    )
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductIdentifierClaim)
        )
        == 0
    )


async def test_successful_activation_shares_one_generation(db_session):
    product = await _product(
        db_session,
        attributes={"identifiers": [{"scheme": "gtin", "value": GTIN_A}]},
    )

    result = await _service(db_session).normalize_product(product.id)

    attribute_row = await db_session.scalar(select(ProductAttributeEvidence))
    claim = await db_session.scalar(select(ProductIdentifierClaim))
    identifier_evidence = await db_session.scalar(select(ProductIdentifierEvidence))

    assert attribute_row.last_generation == result.generation
    assert claim.last_generation == result.generation
    assert identifier_evidence.generation == result.generation


# --- Evidence lifecycle ---------------------------------------------------


async def test_identical_evidence_across_generations_stays_one_row(db_session):
    product = await _product(db_session, brand="Samsung")
    service = _service(db_session)

    await service.normalize_product(product.id)
    await service.normalize_product(product.id)

    rows = (await db_session.execute(select(ProductAttributeEvidence))).scalars().all()
    assert len(rows) == 1
    assert rows[0].last_generation == 2


async def test_changed_evidence_creates_a_distinct_row_and_history(db_session):
    product = await _product(db_session, brand="Samsung")
    service = _service(db_session)
    await service.normalize_product(product.id)

    product.brand = "Apple"
    await db_session.flush()
    await service.normalize_product(product.id)

    rows = (await db_session.execute(select(ProductAttributeEvidence))).scalars().all()
    assert len(rows) == 2

    attributes = await AttributeEvidenceRepository(db_session).load_active(
        product.id, SMARTPHONE_REGISTRY
    )
    assert attributes.require(AttributeKey("brand")).value.values[0].original == "Apple"


async def test_manual_evidence_survives_automatic_normalization(db_session):
    product = await _product(db_session)
    repository = AttributeEvidenceRepository(db_session)
    manual = Evidence(
        value=AttributeValue(STORAGE, (Quantity(Decimal(256), Unit.GB),)),
        state=ValueState.MANUAL,
        source=SourceRef(SourceKind.MANUAL, "curator"),
    )
    await repository.record(
        product.id, manual, generation=None, normalization_version="manual"
    )
    await db_session.flush()

    await _service(db_session).normalize_product(product.id)

    resolution = (
        await repository.load_active(product.id, SMARTPHONE_REGISTRY)
    ).require(STORAGE)
    assert resolution.value == manual.value
    assert any(item.state is ValueState.MANUAL for item in resolution.evidence)


async def test_identifier_disappears_and_reappears(db_session):
    identifiers = {"identifiers": [{"scheme": "gtin", "value": GTIN_A}]}
    product = await _product(db_session, attributes=identifiers)
    service = _service(db_session)
    repository = ProductIdentifierRepository(db_session)

    await service.normalize_product(product.id)
    assert len((await repository.load_active(product.id)).gtin_claims) == 1

    product.attributes = {}
    await db_session.flush()
    await service.normalize_product(product.id)
    assert (await repository.load_active(product.id)).gtin_claims == ()

    product.attributes = identifiers
    await db_session.flush()
    await service.normalize_product(product.id)
    assert len((await repository.load_active(product.id)).gtin_claims) == 1


async def test_invalid_identifier_is_reported_not_persisted(db_session):
    product = await _product(
        db_session,
        attributes={"identifiers": [{"scheme": "gtin", "value": "not-a-gtin"}]},
    )

    result = await _service(db_session).normalize_product(product.id)

    assert result.rejected_identifier_count == 1
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductIdentifierClaim)
        )
        == 0
    )


# --- Cache ----------------------------------------------------------------


async def test_successful_commit_invalidates_cache(db_session):
    product = await _product(db_session)
    cache = RecordingCache()

    await _service(db_session, cache).normalize_product(product.id)

    assert ("delete", (product_item(product.id),)) in cache.calls
    assert ("delete_prefix", PRODUCT_LIST_PREFIX) in cache.calls


async def test_rolled_back_run_does_not_invalidate_cache(db_session, monkeypatch):
    product = await _product(db_session)
    product_id = product.id
    await db_session.commit()
    cache = RecordingCache()

    async def failing_record(*args, **kwargs):
        raise RuntimeError("failure")

    monkeypatch.setattr(AttributeEvidenceRepository, "record", failing_record)

    with pytest.raises(RuntimeError):
        await _service(db_session, cache).normalize_product(product_id)

    assert cache.calls == []


# --- Rejected observations and transaction ownership ----------------------


async def test_invalid_identifier_observation_is_persisted(db_session):
    product = await _product(
        db_session,
        attributes={"identifiers": [{"scheme": "gtin", "value": "not-a-gtin"}]},
    )

    result = await _service(db_session).normalize_product(product.id)

    assert result.rejected_identifier_count == 1
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductIdentifierObservation)
        )
        == 1
    )

    identifiers = await ProductIdentifierRepository(db_session).load_active(product.id)
    assert identifiers.gtin_claims == ()
    assert len(identifiers.rejected) == 1


async def test_identifier_observation_failure_rolls_back(db_session, monkeypatch):
    product = await _product(
        db_session,
        attributes={
            "identifiers": [
                {"scheme": "gtin", "value": GTIN_A},
                {"scheme": "gtin", "value": "not-a-gtin"},
            ]
        },
    )
    product_id = product.id
    await db_session.commit()

    async def failing_record(*args, **kwargs):
        raise RuntimeError("observation failure")

    monkeypatch.setattr(
        ProductIdentifierRepository, "record_observation", failing_record
    )

    with pytest.raises(RuntimeError, match="observation failure"):
        await _service(db_session).normalize_product(product_id)

    assert (
        await ProductNormalizationRepository(db_session).get_generation(product_id) == 0
    )
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductIdentifierClaim)
        )
        == 0
    )
    assert (
        await db_session.scalar(
            select(func.count()).select_from(ProductIdentifierObservation)
        )
        == 0
    )


async def test_service_owns_and_commits_the_session_transaction(db_session):
    """Documents service-owned transactions: callers must not nest work."""
    product = await _product(db_session)
    unrelated = Product(name="Unrelated", attributes={})
    db_session.add(unrelated)
    await db_session.flush()

    await _service(db_session).normalize_product(product.id)

    # The service committed the entire session, including the caller's
    # pending row. This is why it must not be called inside a larger unit of
    # work.
    assert unrelated.id is not None
    assert await db_session.scalar(select(func.count()).select_from(Product)) == 2
