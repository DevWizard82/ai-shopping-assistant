from uuid import uuid4

import pytest

from app.domain.normalization.identifiers import Gtin, Mpn
from app.models import Product, ProductIdentifierClaim
from app.repositories.product_candidate import ProductCandidateRepository

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

GTIN_A = "4006381333931"
GTIN_B = "96385074"


async def _product(session, *, status: str = "active") -> Product:
    product = Product(name=f"Product {uuid4()}", attributes={}, status=status)
    session.add(product)
    await session.flush()
    return product


async def _gtin(
    session,
    product: Product,
    code: str = GTIN_A,
    *,
    is_valid: bool = True,
    role: str = "unit",
) -> None:
    session.add(
        ProductIdentifierClaim(
            product_id=product.id,
            scheme="gtin",
            value=Gtin.parse(code).canonical,
            original_value=code,
            role=role,
            is_valid=is_valid,
            normalization_version="v1",
        )
    )
    await session.flush()


async def _mpn(
    session,
    product: Product,
    value: str = "SM-S938B",
    scope: str | None = "samsung",
    *,
    is_valid: bool = True,
) -> None:
    session.add(
        ProductIdentifierClaim(
            product_id=product.id,
            scheme="mpn",
            value=value,
            original_value=value,
            manufacturer_scope=scope,
            is_valid=is_valid,
            normalization_version="v1",
        )
    )
    await session.flush()


async def test_retrieves_by_valid_gtin(db_session):
    product = await _product(db_session)
    await _gtin(db_session, product)

    result = await ProductCandidateRepository(db_session).discover(
        gtins=(Gtin.parse(GTIN_A),)
    )

    assert [candidate.product_id for candidate in result.candidates] == [product.id]
    assert result.candidates[0].matched_schemes == ("gtin",)
    assert result.is_complete is True
    assert result.overflowed is False


async def test_retrieves_by_valid_mpn_with_known_scope(db_session):
    product = await _product(db_session)
    await _mpn(db_session, product)

    result = await ProductCandidateRepository(db_session).discover(
        mpns=(Mpn("sm-s938b", "Samsung"),)
    )

    assert [candidate.product_id for candidate in result.candidates] == [product.id]
    assert result.candidates[0].matched_schemes == ("mpn",)


async def test_mpn_without_scope_is_not_retrieved(db_session):
    product = await _product(db_session)
    await _mpn(db_session, product)

    result = await ProductCandidateRepository(db_session).discover(
        mpns=(Mpn("SM-S938B"),)
    )

    assert result.is_empty is True
    assert result.is_complete is True


async def test_invalid_claims_are_not_retrieved(db_session):
    gtin_product = await _product(db_session)
    mpn_product = await _product(db_session)
    await _gtin(db_session, gtin_product, is_valid=False)
    await _mpn(db_session, mpn_product, is_valid=False)

    result = await ProductCandidateRepository(db_session).discover(
        gtins=(Gtin.parse(GTIN_A),),
        mpns=(Mpn("SM-S938B", "samsung"),),
    )

    assert result.is_empty is True


async def test_provisional_products_are_not_eligible(db_session):
    product = await _product(db_session, status="provisional")
    await _gtin(db_session, product)

    result = await ProductCandidateRepository(db_session).discover(
        gtins=(Gtin.parse(GTIN_A),)
    )

    assert result.is_empty is True


async def test_candidates_are_deduplicated_with_gtin_priority(db_session):
    product = await _product(db_session)
    await _gtin(db_session, product)
    await _mpn(db_session, product)

    result = await ProductCandidateRepository(db_session).discover(
        gtins=(Gtin.parse(GTIN_A),),
        mpns=(Mpn("SM-S938B", "samsung"),),
    )

    assert len(result.candidates) == 1
    assert result.candidates[0].product_id == product.id
    assert result.candidates[0].matched_schemes == ("gtin", "mpn")


async def test_gtin_candidates_precede_mpn_candidates(db_session):
    mpn_product = await _product(db_session)
    await _mpn(db_session, mpn_product)
    gtin_product = await _product(db_session)
    await _gtin(db_session, gtin_product)

    result = await ProductCandidateRepository(db_session).discover(
        gtins=(Gtin.parse(GTIN_A),),
        mpns=(Mpn("SM-S938B", "samsung"),),
    )

    assert [candidate.product_id for candidate in result.candidates] == [
        gtin_product.id,
        mpn_product.id,
    ]


async def test_empty_when_nothing_matches(db_session):
    unrelated = await _product(db_session)
    await _gtin(db_session, unrelated, code=GTIN_B)

    result = await ProductCandidateRepository(db_session).discover(
        gtins=(Gtin.parse(GTIN_A),)
    )

    assert result.candidates == ()
    assert result.is_empty is True
    assert result.is_complete is True


async def test_no_identifiers_returns_empty_without_error(db_session):
    result = await ProductCandidateRepository(db_session).discover()

    assert result.is_empty is True
    assert result.is_complete is True


async def test_overflow_is_explicit_and_bounded(db_session):
    for _ in range(21):
        product = await _product(db_session)
        await _gtin(db_session, product)

    result = await ProductCandidateRepository(db_session).discover(
        gtins=(Gtin.parse(GTIN_A),)
    )

    assert len(result.candidates) == 20
    assert result.overflowed is True
    assert result.is_complete is False


async def test_results_are_deterministic(db_session):
    for _ in range(3):
        product = await _product(db_session)
        await _gtin(db_session, product)

    repository = ProductCandidateRepository(db_session)
    first = await repository.discover(gtins=(Gtin.parse(GTIN_A),))
    second = await repository.discover(gtins=(Gtin.parse(GTIN_A),))

    assert first == second


async def test_unrelated_products_are_not_returned(db_session):
    matching = await _product(db_session)
    await _gtin(db_session, matching)
    unrelated = await _product(db_session)
    await _gtin(db_session, unrelated, code=GTIN_B)

    result = await ProductCandidateRepository(db_session).discover(
        gtins=(Gtin.parse(GTIN_A),)
    )

    assert [candidate.product_id for candidate in result.candidates] == [matching.id]
