from uuid import uuid4

import pytest

from app.domain.matching.family_key import build_family_key
from app.domain.matching.results import (
    FamilyMatchResult,
    MatchOutcome,
    MatchSignal,
    OverallRelation,
    ProductMatchResult,
    SignalDirection,
    VariantMatchResult,
)
from app.domain.matching.variant_key import build_variant_key
from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.services.candidate_matching import (
    CandidateDecision,
    CandidateEvaluation,
    CandidateMatchDecision,
    EvaluationClass,
    classify_result,
    decide,
)

FAMILY_KEY = build_family_key(AttributeSet(registry=SMARTPHONE_REGISTRY))
VARIANT_KEY = build_variant_key(AttributeSet(registry=SMARTPHONE_REGISTRY), FAMILY_KEY)


def _signals(outcome: MatchOutcome) -> tuple[MatchSignal, ...]:
    if outcome is MatchOutcome.MATCH:
        return (
            MatchSignal(
                "model_name", SignalDirection.SUPPORTS, "strong", None, "match"
            ),
        )
    if outcome is MatchOutcome.NO_MATCH:
        return (
            MatchSignal("model_name", SignalDirection.OPPOSES, "strong", None, "no"),
        )
    if outcome is MatchOutcome.CONFLICT:
        return (
            MatchSignal("model_name", SignalDirection.SUPPORTS, "strong", None, "yes"),
            MatchSignal("model_name", SignalDirection.OPPOSES, "strong", None, "no"),
        )
    return ()


def product_result(
    family_outcome: MatchOutcome,
    variant_outcome: MatchOutcome | None = None,
) -> ProductMatchResult:
    family = FamilyMatchResult(
        family_outcome,
        FAMILY_KEY,
        FAMILY_KEY,
        _signals(family_outcome),
    )
    variant = None
    if variant_outcome is not None:
        variant = VariantMatchResult(
            variant_outcome,
            VARIANT_KEY,
            VARIANT_KEY,
            _signals(variant_outcome),
        )
    return ProductMatchResult(family=family, variant=variant)


@pytest.mark.parametrize(
    ("family", "variant", "expected"),
    [
        (MatchOutcome.MATCH, MatchOutcome.MATCH, EvaluationClass.MATCH),
        (MatchOutcome.MATCH, MatchOutcome.NO_MATCH, EvaluationClass.NO_MATCH),
        (MatchOutcome.NO_MATCH, None, EvaluationClass.NO_MATCH),
        (MatchOutcome.MATCH, MatchOutcome.CONFLICT, EvaluationClass.CONFLICT),
        (MatchOutcome.MATCH, MatchOutcome.POSSIBLE_MATCH, EvaluationClass.POSSIBLE),
        (MatchOutcome.POSSIBLE_MATCH, MatchOutcome.MATCH, EvaluationClass.POSSIBLE),
        (
            MatchOutcome.MATCH,
            MatchOutcome.INSUFFICIENT_INFORMATION,
            EvaluationClass.INSUFFICIENT,
        ),
        (
            MatchOutcome.INSUFFICIENT_INFORMATION,
            None,
            EvaluationClass.INSUFFICIENT,
        ),
    ],
)
def test_classify_result(family, variant, expected):
    evaluation = classify_result(uuid4(), product_result(family, variant))

    assert evaluation.classification is expected


def test_classify_rejects_wrong_types():
    with pytest.raises(TypeError, match="UUID"):
        classify_result("id", product_result(MatchOutcome.NO_MATCH))

    with pytest.raises(TypeError, match="ProductMatchResult"):
        classify_result(uuid4(), "result")


def evaluation(
    classification: EvaluationClass,
    product_id=None,
) -> CandidateEvaluation:
    relation = {
        EvaluationClass.MATCH: OverallRelation.SAME_PRODUCT,
        EvaluationClass.NO_MATCH: OverallRelation.DIFFERENT_FAMILY,
        EvaluationClass.POSSIBLE: OverallRelation.UNCERTAIN,
        EvaluationClass.CONFLICT: OverallRelation.CONFLICT,
        EvaluationClass.INSUFFICIENT: OverallRelation.UNCERTAIN,
    }[classification]
    family = {
        EvaluationClass.MATCH: MatchOutcome.MATCH,
        EvaluationClass.NO_MATCH: MatchOutcome.NO_MATCH,
        EvaluationClass.POSSIBLE: MatchOutcome.MATCH,
        EvaluationClass.CONFLICT: MatchOutcome.CONFLICT,
        EvaluationClass.INSUFFICIENT: MatchOutcome.MATCH,
    }[classification]
    variant = {
        EvaluationClass.MATCH: MatchOutcome.MATCH,
        EvaluationClass.NO_MATCH: None,
        EvaluationClass.POSSIBLE: MatchOutcome.POSSIBLE_MATCH,
        EvaluationClass.CONFLICT: None,
        EvaluationClass.INSUFFICIENT: MatchOutcome.INSUFFICIENT_INFORMATION,
    }[classification]
    return CandidateEvaluation(
        product_id=product_id or uuid4(),
        classification=classification,
        relation=relation,
        family_outcome=family,
        variant_outcome=variant,
    )


def test_no_candidates_is_provisional():
    decision = decide(())

    assert decision.decision is CandidateDecision.PROVISIONAL
    assert decision.matched_product_id is None


def test_all_no_match_is_provisional():
    decision = decide(
        (evaluation(EvaluationClass.NO_MATCH), evaluation(EvaluationClass.NO_MATCH))
    )

    assert decision.decision is CandidateDecision.PROVISIONAL


def test_unique_match_with_only_no_match_is_matched():
    winner = uuid4()
    decision = decide(
        (
            evaluation(EvaluationClass.NO_MATCH),
            evaluation(EvaluationClass.MATCH, winner),
            evaluation(EvaluationClass.NO_MATCH),
        )
    )

    assert decision.decision is CandidateDecision.MATCHED
    assert decision.matched_product_id == winner


@pytest.mark.parametrize(
    "others",
    [
        (EvaluationClass.MATCH,),
        (EvaluationClass.POSSIBLE,),
        (EvaluationClass.CONFLICT,),
        (EvaluationClass.INSUFFICIENT,),
    ],
)
def test_match_with_any_other_class_is_review(others):
    decision = decide((evaluation(EvaluationClass.MATCH), evaluation(others[0])))

    assert decision.decision is CandidateDecision.NEEDS_REVIEW
    assert decision.matched_product_id is None


@pytest.mark.parametrize(
    "classification",
    [
        EvaluationClass.POSSIBLE,
        EvaluationClass.CONFLICT,
        EvaluationClass.INSUFFICIENT,
    ],
)
def test_no_match_with_uncertainty_is_review(classification):
    decision = decide(
        (evaluation(EvaluationClass.NO_MATCH), evaluation(classification))
    )

    assert decision.decision is CandidateDecision.NEEDS_REVIEW


def test_overflow_is_review():
    decision = decide((), overflowed=True)

    assert decision.decision is CandidateDecision.NEEDS_REVIEW
    assert decision.overflowed is True


def test_more_than_five_evaluations_is_review():
    evaluations = tuple(evaluation(EvaluationClass.NO_MATCH) for _ in range(6))

    decision = decide(evaluations)

    assert decision.decision is CandidateDecision.NEEDS_REVIEW
    assert decision.evaluations == ()


def test_exactly_five_candidates_are_all_evaluated():
    evaluations = tuple(evaluation(EvaluationClass.NO_MATCH) for _ in range(5))

    decision = decide(evaluations)

    assert decision.decision is CandidateDecision.PROVISIONAL
    assert len(decision.evaluations) == 5


def test_result_invariants():
    match = evaluation(EvaluationClass.MATCH)

    with pytest.raises(ValueError, match="matched_product_id"):
        CandidateMatchDecision(
            CandidateDecision.MATCHED,
            None,
            (match,),
        )

    with pytest.raises(ValueError, match="provisional"):
        CandidateMatchDecision(
            CandidateDecision.PROVISIONAL,
            None,
            (match,),
        )

    with pytest.raises(ValueError, match="overflowed"):
        CandidateMatchDecision(
            CandidateDecision.MATCHED,
            match.product_id,
            (match,),
            overflowed=True,
        )

    duplicate = evaluation(EvaluationClass.NO_MATCH)
    with pytest.raises(ValueError, match="unique"):
        CandidateMatchDecision(
            CandidateDecision.PROVISIONAL,
            None,
            (duplicate, duplicate),
        )

    too_many = tuple(evaluation(EvaluationClass.NO_MATCH) for _ in range(6))
    with pytest.raises(ValueError, match="evaluation limit"):
        CandidateMatchDecision(
            CandidateDecision.NEEDS_REVIEW,
            None,
            too_many,
        )
