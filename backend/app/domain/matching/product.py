"""Product-level matching orchestration.

Combines the frozen family engine and the variant engine. It performs no
classification of its own: ``ProductMatchResult`` already derives the overall
relation from the two sub-results.
"""

from __future__ import annotations

from app.domain.matching.family import match_family
from app.domain.matching.policy import MatchPolicy
from app.domain.matching.results import MatchOutcome, ProductMatchResult
from app.domain.matching.signals import MatchCandidate
from app.domain.matching.variant import match_variant

__all__ = ["match_product"]

_VARIANT_PERMITTED = frozenset({MatchOutcome.MATCH, MatchOutcome.POSSIBLE_MATCH})


def match_product(
    left: MatchCandidate,
    right: MatchCandidate,
    *,
    policy: MatchPolicy | None = None,
) -> ProductMatchResult:
    """Match two candidates at the highest domain level.

    Family matching always runs first. Variant matching runs only when the
    family outcome is MATCH or POSSIBLE_MATCH, using the same policy instance.
    """
    if policy is not None and not isinstance(policy, MatchPolicy):
        raise TypeError("policy must be a MatchPolicy or None")

    if policy is None:
        policy = MatchPolicy()

    family = match_family(left, right, policy=policy)

    variant = None
    if family.outcome in _VARIANT_PERMITTED:
        variant = match_variant(left, right, family=family, policy=policy)

    return ProductMatchResult(family=family, variant=variant)
