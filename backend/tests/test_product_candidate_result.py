from uuid import uuid4

import pytest

from app.domain.normalization.identifiers import IdentifierScheme
from app.repositories.product_candidate import (
    MAX_DISCOVERED_CANDIDATES,
    MAX_MATCH_EVALUATION_CANDIDATES,
    CandidateDiscoveryResult,
    CandidateProduct,
)


def test_candidate_product_orders_gtin_before_mpn():
    candidate = CandidateProduct(
        product_id=uuid4(),
        matched_schemes=(IdentifierScheme.MPN, IdentifierScheme.GTIN),
    )

    assert candidate.matched_schemes == (
        IdentifierScheme.GTIN,
        IdentifierScheme.MPN,
    )


@pytest.mark.parametrize(
    "schemes",
    [(), (IdentifierScheme.GTIN, IdentifierScheme.GTIN), (IdentifierScheme.ASIN,)],
)
def test_candidate_product_rejects_invalid_schemes(schemes):
    with pytest.raises(ValueError):
        CandidateProduct(product_id=uuid4(), matched_schemes=schemes)


def test_candidate_product_requires_uuid():
    with pytest.raises(TypeError, match="UUID"):
        CandidateProduct(product_id="id", matched_schemes=(IdentifierScheme.GTIN,))


def test_result_invariants():
    candidate = CandidateProduct(uuid4(), (IdentifierScheme.GTIN,))

    complete = CandidateDiscoveryResult((candidate,), True, False)
    assert complete.is_empty is False
    assert CandidateDiscoveryResult((), True, False).is_empty is True

    with pytest.raises(ValueError, match="overflowed"):
        CandidateDiscoveryResult((candidate,), True, True)

    with pytest.raises(ValueError, match="unique"):
        CandidateDiscoveryResult((candidate, candidate), True, False)

    with pytest.raises(TypeError, match="CandidateProduct"):
        CandidateDiscoveryResult(("candidate",), True, False)


def test_result_rejects_more_than_the_discovery_limit():
    candidates = tuple(
        CandidateProduct(uuid4(), (IdentifierScheme.GTIN,))
        for _ in range(MAX_DISCOVERED_CANDIDATES + 1)
    )

    with pytest.raises(ValueError, match="discovery limit"):
        CandidateDiscoveryResult(candidates, False, True)


def test_evaluation_limit_is_explicit():
    assert MAX_MATCH_EVALUATION_CANDIDATES == 5
    assert MAX_MATCH_EVALUATION_CANDIDATES < MAX_DISCOVERED_CANDIDATES
