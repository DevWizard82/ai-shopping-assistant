"""Deterministic family matching decision engine.

Implements the frozen F1-F16 precedence over the signals produced by
``build_family_signals``. It performs no variant matching, persistence or I/O.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.matching.family_key import build_family_key
from app.domain.matching.policy import MatchPolicy, RegistryCompatibility
from app.domain.matching.results import (
    FamilyMatchResult,
    MatchOutcome,
    MatchSignal,
    SignalDirection,
    SignalKind,
)
from app.domain.matching.signals import (
    MatchCandidate,
    build_category_signal,
    build_family_signals,
)

__all__ = ["match_family"]


@dataclass(frozen=True, slots=True)
class _FamilyClassification:
    category_mismatch: bool
    gtin_positive: bool
    gtin_negative: bool
    mpn_positive: bool
    mpn_negative: bool
    brand_positive: bool
    brand_negative: bool
    model_positive: bool
    model_negative: bool


def _directions(
    signals: tuple[MatchSignal, ...],
    *kinds: SignalKind,
) -> tuple[SignalDirection, ...]:
    wanted = frozenset(kinds)
    return tuple(signal.direction for signal in signals if signal.kind in wanted)


def _classify_family_signals(
    signals: tuple[MatchSignal, ...],
    *,
    category_mismatch: bool,
) -> _FamilyClassification:
    """Classify signals with opposition dominating support in each group."""
    gtin = _directions(signals, SignalKind.GTIN)
    mpn = _directions(signals, SignalKind.MPN)
    brand = _directions(signals, SignalKind.BRAND)
    model = _directions(signals, SignalKind.MODEL_NAME, SignalKind.MODEL_NUMBER)

    gtin_negative = SignalDirection.OPPOSES in gtin
    mpn_negative = SignalDirection.OPPOSES in mpn
    brand_negative = SignalDirection.OPPOSES in brand
    model_negative = SignalDirection.OPPOSES in model

    return _FamilyClassification(
        category_mismatch=category_mismatch,
        gtin_positive=not gtin_negative and SignalDirection.SUPPORTS in gtin,
        gtin_negative=gtin_negative,
        mpn_positive=not mpn_negative and SignalDirection.SUPPORTS in mpn,
        mpn_negative=mpn_negative,
        brand_positive=not brand_negative and SignalDirection.SUPPORTS in brand,
        brand_negative=brand_negative,
        model_positive=not model_negative and SignalDirection.SUPPORTS in model,
        model_negative=model_negative,
    )


def _evaluate_family_precedence(
    classification: _FamilyClassification,
    policy: MatchPolicy,
) -> MatchOutcome:
    """Evaluate F1-F16 in their frozen order."""
    if classification.category_mismatch:  # F1
        return MatchOutcome.NO_MATCH

    if classification.gtin_positive and (  # F2
        classification.brand_negative or classification.model_negative
    ):
        return MatchOutcome.CONFLICT

    if classification.gtin_positive:  # F3
        return MatchOutcome.MATCH

    if classification.mpn_positive and (  # F4
        classification.brand_negative or classification.model_negative
    ):
        return MatchOutcome.CONFLICT

    if classification.mpn_positive and (  # F5
        classification.brand_positive or classification.model_positive
    ):
        return MatchOutcome.MATCH

    if classification.mpn_positive:  # F6
        return MatchOutcome.POSSIBLE_MATCH

    if classification.brand_negative and policy.brand_mismatch_is_decisive:  # F7
        return MatchOutcome.NO_MATCH

    if classification.brand_negative and classification.model_positive:  # F8
        return MatchOutcome.POSSIBLE_MATCH

    if classification.brand_negative and classification.model_negative:  # F9
        return MatchOutcome.NO_MATCH

    if classification.brand_negative:  # F10
        return MatchOutcome.INSUFFICIENT_INFORMATION

    if classification.model_negative and policy.model_mismatch_is_decisive:  # F11
        return MatchOutcome.NO_MATCH

    if classification.model_negative and classification.brand_positive:  # F12
        return MatchOutcome.POSSIBLE_MATCH

    if classification.model_negative:  # F13
        return MatchOutcome.INSUFFICIENT_INFORMATION

    if classification.brand_positive and classification.model_positive:  # F14
        return MatchOutcome.MATCH

    if classification.brand_positive or classification.model_positive:  # F15
        return MatchOutcome.POSSIBLE_MATCH

    return MatchOutcome.INSUFFICIENT_INFORMATION  # F16


def match_family(
    left: MatchCandidate,
    right: MatchCandidate,
    *,
    policy: MatchPolicy | None = None,
) -> FamilyMatchResult:
    """Match two candidates at the family level.

    F1 is terminal: when the categories differ, both FamilyKeys are still
    produced but registry-specific policy keys are deliberately not validated
    against either registry, because they may not apply to the other category.
    For same-category candidates both registries are validated before signals.
    """
    if not isinstance(left, MatchCandidate):
        raise TypeError("left must be a MatchCandidate")
    if not isinstance(right, MatchCandidate):
        raise TypeError("right must be a MatchCandidate")
    if policy is not None and not isinstance(policy, MatchPolicy):
        raise TypeError("policy must be a MatchPolicy or None")

    if policy is None:
        policy = MatchPolicy()

    compatibility = policy.registry_compatibility(left.attributes, right.attributes)
    left_key = build_family_key(left.attributes)
    right_key = build_family_key(right.attributes)

    if compatibility is RegistryCompatibility.DIFFERENT_CATEGORY:
        category_signal = build_category_signal(compatibility, policy)
        return FamilyMatchResult(
            outcome=MatchOutcome.NO_MATCH,
            left_family_key=left_key,
            right_family_key=right_key,
            signals=(category_signal,),
        )

    policy.validate_registry(left.attributes.registry)
    policy.validate_registry(right.attributes.registry)

    signals = build_family_signals(left, right, policy=policy)
    classification = _classify_family_signals(signals, category_mismatch=False)

    return FamilyMatchResult(
        outcome=_evaluate_family_precedence(classification, policy),
        left_family_key=left_key,
        right_family_key=right_key,
        signals=signals,
    )
