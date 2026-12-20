"""Bounded candidate matching and association policy.

Combines identifier-first candidate discovery, an in-memory extraction
candidate and the pure matching engine. It never writes products or listings.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.matching.policy import MatchPolicy
from app.domain.matching.product import match_product
from app.domain.matching.results import (
    MatchOutcome,
    OverallRelation,
    ProductMatchResult,
)
from app.domain.matching.signals import MatchCandidate
from app.repositories.attribute_evidence import AttributeEvidenceRepository
from app.repositories.product_candidate import (
    MAX_MATCH_EVALUATION_CANDIDATES,
    CandidateDiscoveryResult,
)
from app.repositories.product_identifier import ProductIdentifierRepository
from app.repositories.product_normalization import ProductNormalizationRepository
from app.services.registries import resolve_attribute_registry

__all__ = [
    "CandidateDecision",
    "CandidateEvaluation",
    "CandidateMatchDecision",
    "CandidateMatchingService",
    "EvaluationClass",
    "classify_result",
    "decide",
]


class CandidateDecision(StrEnum):
    MATCHED = "matched"
    PROVISIONAL = "provisional"
    NEEDS_REVIEW = "needs_review"


class EvaluationClass(StrEnum):
    MATCH = "match"
    NO_MATCH = "no_match"
    POSSIBLE = "possible"
    CONFLICT = "conflict"
    INSUFFICIENT = "insufficient"


@dataclass(frozen=True, slots=True)
class CandidateEvaluation:
    product_id: UUID
    classification: EvaluationClass
    relation: OverallRelation
    family_outcome: MatchOutcome
    variant_outcome: MatchOutcome | None

    def __post_init__(self) -> None:
        if not isinstance(self.product_id, UUID):
            raise TypeError("product_id must be a UUID")
        object.__setattr__(self, "classification", EvaluationClass(self.classification))
        object.__setattr__(self, "relation", OverallRelation(self.relation))
        object.__setattr__(self, "family_outcome", MatchOutcome(self.family_outcome))
        if self.variant_outcome is not None:
            object.__setattr__(
                self, "variant_outcome", MatchOutcome(self.variant_outcome)
            )


@dataclass(frozen=True, slots=True)
class CandidateMatchDecision:
    decision: CandidateDecision
    matched_product_id: UUID | None
    evaluations: tuple[CandidateEvaluation, ...]
    overflowed: bool = False

    def __post_init__(self) -> None:
        decision = CandidateDecision(self.decision)
        object.__setattr__(self, "decision", decision)

        try:
            evaluations = tuple(self.evaluations)
        except TypeError as exc:
            raise TypeError("evaluations must be iterable") from exc
        for evaluation in evaluations:
            if not isinstance(evaluation, CandidateEvaluation):
                raise TypeError("evaluations must contain CandidateEvaluation")
        if len(evaluations) > MAX_MATCH_EVALUATION_CANDIDATES:
            raise ValueError("evaluations exceed the evaluation limit")
        ids = [evaluation.product_id for evaluation in evaluations]
        if len(set(ids)) != len(ids):
            raise ValueError("evaluations must be unique by product id")
        object.__setattr__(self, "evaluations", evaluations)

        if not isinstance(self.overflowed, bool):
            raise TypeError("overflowed must be a bool")

        matches = [
            evaluation
            for evaluation in evaluations
            if evaluation.classification is EvaluationClass.MATCH
        ]

        if decision is CandidateDecision.MATCHED:
            if self.overflowed:
                raise ValueError("an overflowed result cannot be matched")
            if len(matches) != 1:
                raise ValueError("matched requires exactly one MATCH evaluation")
            if any(
                evaluation.classification is not EvaluationClass.NO_MATCH
                for evaluation in evaluations
                if evaluation is not matches[0]
            ):
                raise ValueError("matched requires all other candidates to be NO_MATCH")
            if self.matched_product_id != matches[0].product_id:
                raise ValueError("matched_product_id must be the unique MATCH")
            return

        if self.matched_product_id is not None:
            raise ValueError("only a matched decision may carry a product id")

        if decision is CandidateDecision.PROVISIONAL and any(
            evaluation.classification is not EvaluationClass.NO_MATCH
            for evaluation in evaluations
        ):
            raise ValueError("provisional requires every evaluation to be NO_MATCH")


def classify_result(
    product_id: UUID,
    result: ProductMatchResult,
) -> CandidateEvaluation:
    """Map the frozen matching result onto an association class."""
    if not isinstance(product_id, UUID):
        raise TypeError("product_id must be a UUID")
    if not isinstance(result, ProductMatchResult):
        raise TypeError("result must be a ProductMatchResult")

    relation = result.relation
    family = result.family.outcome
    variant = result.variant.outcome if result.variant is not None else None

    if relation is OverallRelation.SAME_PRODUCT:
        classification = EvaluationClass.MATCH
    elif relation in {
        OverallRelation.DIFFERENT_FAMILY,
        OverallRelation.SAME_FAMILY_DIFFERENT_VARIANT,
    }:
        classification = EvaluationClass.NO_MATCH
    elif relation is OverallRelation.CONFLICT:
        classification = EvaluationClass.CONFLICT
    elif (
        family is MatchOutcome.POSSIBLE_MATCH or variant is MatchOutcome.POSSIBLE_MATCH
    ):
        classification = EvaluationClass.POSSIBLE
    else:
        classification = EvaluationClass.INSUFFICIENT

    return CandidateEvaluation(
        product_id=product_id,
        classification=classification,
        relation=relation,
        family_outcome=family,
        variant_outcome=variant,
    )


def decide(
    evaluations: tuple[CandidateEvaluation, ...],
    *,
    overflowed: bool = False,
) -> CandidateMatchDecision:
    """Apply the association policy to bounded evaluations."""
    evaluations = tuple(evaluations)

    if overflowed or len(evaluations) > MAX_MATCH_EVALUATION_CANDIDATES:
        return CandidateMatchDecision(
            CandidateDecision.NEEDS_REVIEW,
            None,
            (),
            overflowed=overflowed,
        )

    if not evaluations:
        return CandidateMatchDecision(CandidateDecision.PROVISIONAL, None, ())

    matches = [
        evaluation
        for evaluation in evaluations
        if evaluation.classification is EvaluationClass.MATCH
    ]
    others = [
        evaluation
        for evaluation in evaluations
        if evaluation.classification is not EvaluationClass.MATCH
    ]

    if len(matches) == 1 and all(
        evaluation.classification is EvaluationClass.NO_MATCH for evaluation in others
    ):
        return CandidateMatchDecision(
            CandidateDecision.MATCHED,
            matches[0].product_id,
            evaluations,
        )

    if matches:
        return CandidateMatchDecision(CandidateDecision.NEEDS_REVIEW, None, evaluations)

    if all(
        evaluation.classification is EvaluationClass.NO_MATCH
        for evaluation in evaluations
    ):
        return CandidateMatchDecision(CandidateDecision.PROVISIONAL, None, evaluations)

    return CandidateMatchDecision(CandidateDecision.NEEDS_REVIEW, None, evaluations)


class CandidateMatchingService:
    """Loads bounded persisted candidates and evaluates the association policy."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def decide(
        self,
        extraction_candidate: MatchCandidate,
        discovery: CandidateDiscoveryResult,
        *,
        policy: MatchPolicy | None = None,
    ) -> CandidateMatchDecision:
        if not isinstance(extraction_candidate, MatchCandidate):
            raise TypeError("extraction_candidate must be a MatchCandidate")
        if not isinstance(discovery, CandidateDiscoveryResult):
            raise TypeError("discovery must be a CandidateDiscoveryResult")
        if policy is not None and not isinstance(policy, MatchPolicy):
            raise TypeError("policy must be a MatchPolicy or None")

        if discovery.overflowed:
            return CandidateMatchDecision(
                CandidateDecision.NEEDS_REVIEW, None, (), overflowed=True
            )
        if len(discovery.candidates) > MAX_MATCH_EVALUATION_CANDIDATES:
            return CandidateMatchDecision(CandidateDecision.NEEDS_REVIEW, None, ())
        if not discovery.candidates:
            return CandidateMatchDecision(CandidateDecision.PROVISIONAL, None, ())

        product_ids = tuple(candidate.product_id for candidate in discovery.candidates)

        products = await ProductNormalizationRepository(self.session).get_many(
            product_ids
        )
        active = {
            product.id: product for product in products if product.status == "active"
        }
        if set(active) != set(product_ids):
            return CandidateMatchDecision(CandidateDecision.NEEDS_REVIEW, None, ())

        registries = {
            product_id: resolve_attribute_registry(product.category)
            for product_id, product in active.items()
        }
        attributes = await AttributeEvidenceRepository(self.session).load_active_many(
            product_ids, registries
        )
        identifiers = await ProductIdentifierRepository(self.session).load_active_many(
            product_ids
        )

        evaluations: list[CandidateEvaluation] = []
        for product_id in product_ids:
            if product_id not in attributes or product_id not in identifiers:
                return CandidateMatchDecision(
                    CandidateDecision.NEEDS_REVIEW, None, tuple(evaluations)
                )
            persisted = MatchCandidate(
                attributes=attributes[product_id],
                identifiers=identifiers[product_id],
            )
            result = match_product(
                extraction_candidate,
                persisted,
                policy=policy,
            )
            evaluations.append(classify_result(product_id, result))

        return decide(tuple(evaluations))
