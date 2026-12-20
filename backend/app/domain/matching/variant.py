"""Variant matching decision engine.

Implements the frozen V1-V21 precedence over the signals produced by
``build_variant_signals``. Family correspondence is validated first; no
listing, persistence or product-level orchestration is performed here.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.domain.matching.family_key import build_family_key
from app.domain.matching.policy import (
    BoundDiscriminatorPolicy,
    MatchPolicy,
    MpnLevel,
    shared_mpn_level,
)
from app.domain.matching.results import (
    FamilyMatchResult,
    MatchOutcome,
    MatchSignal,
    SignalDirection,
    SignalKind,
    SignalStrength,
    VariantMatchResult,
)
from app.domain.matching.signals import MatchCandidate, build_variant_signals
from app.domain.matching.variant_key import VariantKey, build_variant_key
from app.domain.normalization.attribute_values import AttributeKey
from app.domain.normalization.attributes import AttributeRole
from app.domain.normalization.identifiers import GtinRole
from app.domain.normalization.values import ValueState

__all__ = ["match_variant"]

_GTIN_ROLE_ORDER = (GtinRole.UNIT, GtinRole.MULTIPACK, GtinRole.CASE)
_PERMITTED_FAMILY_OUTCOMES = frozenset(
    {MatchOutcome.MATCH, MatchOutcome.POSSIBLE_MATCH}
)


@dataclass(frozen=True, slots=True)
class _VariantClassification:
    gtin_unit_positive: bool = False
    gtin_role_positive: bool = False
    gtin_negative: bool = False
    gtin_conflict: bool = False

    mpn_positive: bool = False
    mpn_negative: bool = False
    mpn_level: MpnLevel = MpnLevel.UNKNOWN

    attr_positive: bool = False
    attr_negative: bool = False
    attr_partial: bool = False
    attr_empty: bool = False

    optional_positive: bool = False
    optional_negative: bool = False

    @property
    def gtin_positive(self) -> bool:
        return self.gtin_unit_positive or self.gtin_role_positive


_CONCRETE_STATES = frozenset(
    {ValueState.EXPLICIT, ValueState.EXTRACTED, ValueState.MANUAL}
)


def _claim_is_reliable(claim) -> bool:
    """A claim is reliable only if at least one supporting record is concrete."""
    return any(item.state in _CONCRETE_STATES for item in claim.evidence)


@dataclass(frozen=True, slots=True)
class _RoleClaims:
    values: frozenset[str]
    has_unreliable: bool


def _gtin_role_claims(identifiers) -> dict[GtinRole, _RoleClaims]:
    grouped: dict[GtinRole, set[str]] = {}
    unreliable: set[GtinRole] = set()
    for claim in identifiers.gtin_claims:
        grouped.setdefault(claim.role, set()).add(claim.gtin.canonical)
        if not _claim_is_reliable(claim):
            unreliable.add(claim.role)
    return {
        role: _RoleClaims(frozenset(values), role in unreliable)
        for role, values in grouped.items()
    }


class _GtinClass(StrEnum):
    UNIT_POSITIVE = "unit_positive"
    ROLE_POSITIVE = "role_positive"
    NEGATIVE = "negative"
    CONFLICT = "conflict"
    MISSING = "missing"


@dataclass(frozen=True, slots=True)
class _GtinAssessment:
    classification: _GtinClass
    role: GtinRole | None = None


def _assess_gtin(left: MatchCandidate, right: MatchCandidate) -> _GtinAssessment:
    """Single source of truth for the selected GTIN role comparison."""
    left_roles = _gtin_role_claims(left.identifiers)
    right_roles = _gtin_role_claims(right.identifiers)

    for role in _GTIN_ROLE_ORDER:
        left_claims = left_roles.get(role)
        right_claims = right_roles.get(role)
        if left_claims is None or right_claims is None:
            continue

        if left_claims.has_unreliable or right_claims.has_unreliable:
            return _GtinAssessment(_GtinClass.CONFLICT, role)

        if len(left_claims.values) > 1 or len(right_claims.values) > 1:
            return _GtinAssessment(_GtinClass.CONFLICT, role)

        if left_claims.values == right_claims.values:
            classification = (
                _GtinClass.UNIT_POSITIVE
                if role is GtinRole.UNIT
                else _GtinClass.ROLE_POSITIVE
            )
            return _GtinAssessment(classification, role)

        return _GtinAssessment(_GtinClass.NEGATIVE, role)

    return _GtinAssessment(_GtinClass.MISSING)


def _variant_gtin_signal(assessment: _GtinAssessment) -> MatchSignal | None:
    role = assessment.role
    if assessment.classification is _GtinClass.MISSING or role is None:
        return None

    if assessment.classification is _GtinClass.UNIT_POSITIVE:
        return MatchSignal(
            SignalKind.GTIN,
            SignalDirection.SUPPORTS,
            SignalStrength.DECISIVE,
            None,
            f"shared {role.value} GTIN",
        )

    if assessment.classification is _GtinClass.ROLE_POSITIVE:
        return MatchSignal(
            SignalKind.GTIN,
            SignalDirection.SUPPORTS,
            SignalStrength.STRONG,
            None,
            f"shared {role.value} GTIN",
        )

    if assessment.classification is _GtinClass.NEGATIVE:
        return MatchSignal(
            SignalKind.GTIN,
            SignalDirection.OPPOSES,
            SignalStrength.STRONG,
            None,
            f"no shared {role.value} GTIN",
        )

    return MatchSignal(
        SignalKind.GTIN,
        SignalDirection.NEUTRAL,
        SignalStrength.WEAK,
        None,
        f"conflicting {role.value} GTIN claims",
    )


class _MpnClass(StrEnum):
    PLUS = "plus"
    MINUS = "minus"
    CONFLICT = "conflict"
    MISSING = "missing"


@dataclass(frozen=True, slots=True)
class _MpnAssessment:
    classification: _MpnClass
    level: MpnLevel
    has_unscoped: bool = False


def _assess_mpn(
    left: MatchCandidate,
    right: MatchCandidate,
    policy: MatchPolicy,
) -> _MpnAssessment:
    left_claims = tuple(
        claim for claim in left.identifiers.mpn_claims if claim.mpn.is_match_eligible
    )
    right_claims = tuple(
        claim for claim in right.identifiers.mpn_claims if claim.mpn.is_match_eligible
    )

    left_keys = {
        claim.mpn.identity_key
        for claim in left_claims
        if claim.mpn.identity_key is not None
    }
    right_keys = {
        claim.mpn.identity_key
        for claim in right_claims
        if claim.mpn.identity_key is not None
    }

    left_level = left.mpn_level or policy.mpn_level
    right_level = right.mpn_level or policy.mpn_level
    level, _ = shared_mpn_level(left_level, right_level)

    has_unscoped = any(
        not claim.mpn.is_match_eligible for claim in left.identifiers.mpn_claims
    ) or any(not claim.mpn.is_match_eligible for claim in right.identifiers.mpn_claims)

    if any(not _claim_is_reliable(claim) for claim in left_claims + right_claims):
        return _MpnAssessment(_MpnClass.CONFLICT, level, has_unscoped)

    if not left_keys or not right_keys:
        return _MpnAssessment(_MpnClass.MISSING, level, has_unscoped)

    if len(left_keys) > 1 or len(right_keys) > 1:
        return _MpnAssessment(_MpnClass.CONFLICT, level, has_unscoped)

    left_key = next(iter(left_keys))
    right_key = next(iter(right_keys))
    if left_key == right_key:
        return _MpnAssessment(_MpnClass.PLUS, level, has_unscoped)

    return _MpnAssessment(_MpnClass.MINUS, level, has_unscoped)


def _variant_mpn_signal(assessment: _MpnAssessment) -> MatchSignal | None:
    level = assessment.level

    if assessment.classification is _MpnClass.PLUS:
        return MatchSignal(
            SignalKind.MPN,
            SignalDirection.SUPPORTS,
            SignalStrength.STRONG if level is MpnLevel.VARIANT else SignalStrength.WEAK,
            None,
            f"shared manufacturer-scoped MPN ({level.value} level)",
        )

    if assessment.classification is _MpnClass.MINUS:
        if level is MpnLevel.VARIANT:
            direction, strength = SignalDirection.OPPOSES, SignalStrength.STRONG
        elif level is MpnLevel.FAMILY:
            direction, strength = SignalDirection.OPPOSES, SignalStrength.WEAK
        else:
            direction, strength = SignalDirection.NEUTRAL, SignalStrength.WEAK
        return MatchSignal(
            SignalKind.MPN,
            direction,
            strength,
            None,
            f"different manufacturer-scoped MPN ({level.value} level)",
        )

    if assessment.classification is _MpnClass.CONFLICT:
        return MatchSignal(
            SignalKind.MPN,
            SignalDirection.NEUTRAL,
            SignalStrength.WEAK,
            None,
            "conflicting MPN claims",
        )

    if assessment.has_unscoped:
        return MatchSignal(
            SignalKind.MPN,
            SignalDirection.NEUTRAL,
            SignalStrength.WEAK,
            None,
            "unscoped MPN ignored",
        )

    return None


def _classify_variant(
    left: MatchCandidate,
    right: MatchCandidate,
    signals: tuple[MatchSignal, ...],
    bound: BoundDiscriminatorPolicy,
    gtin: _GtinAssessment,
    mpn: _MpnAssessment,
) -> _VariantClassification:
    gtin_unit_positive = gtin.classification is _GtinClass.UNIT_POSITIVE
    gtin_role_positive = gtin.classification is _GtinClass.ROLE_POSITIVE
    gtin_negative = gtin.classification is _GtinClass.NEGATIVE
    gtin_conflict = gtin.classification is _GtinClass.CONFLICT

    mpn_positive = mpn.classification is _MpnClass.PLUS
    mpn_negative = mpn.classification is _MpnClass.MINUS
    level = mpn.level

    mandatory = frozenset(bound.mandatory_keys)
    optional = frozenset(bound.optional_keys)
    equal = contradictory = 0

    for signal in signals:
        if signal.kind is not SignalKind.VARIANT_ATTRIBUTE:
            continue
        if signal.attribute_key in mandatory:
            if signal.direction is SignalDirection.SUPPORTS:
                equal += 1
            elif signal.direction is SignalDirection.OPPOSES:
                contradictory += 1

    optional_equal = optional_opposed = 0
    for signal in signals:
        if signal.kind is not SignalKind.VARIANT_ATTRIBUTE:
            continue
        if signal.attribute_key in optional:
            if signal.direction is SignalDirection.SUPPORTS:
                optional_equal += 1
            elif signal.direction is SignalDirection.OPPOSES:
                optional_opposed += 1

    attr_empty = not mandatory
    attr_positive = bool(mandatory) and contradictory == 0 and equal >= bound.threshold
    attr_negative = contradictory > 0
    attr_partial = (
        bool(mandatory) and contradictory == 0 and 0 < equal < bound.threshold
    )

    return _VariantClassification(
        gtin_unit_positive=gtin_unit_positive,
        gtin_role_positive=gtin_role_positive,
        gtin_negative=gtin_negative,
        gtin_conflict=gtin_conflict,
        mpn_positive=mpn_positive,
        mpn_negative=mpn_negative,
        mpn_level=level,
        attr_positive=attr_positive,
        attr_negative=attr_negative,
        attr_partial=attr_partial,
        attr_empty=attr_empty,
        optional_positive=optional_equal > 0 and optional_opposed == 0,
        optional_negative=optional_opposed > 0,
    )


def _evaluate_variant_precedence(c: _VariantClassification) -> MatchOutcome:
    """Evaluate the frozen V1-V21 rules in order."""
    if c.attr_negative and c.gtin_positive:  # V1
        return MatchOutcome.CONFLICT
    if c.attr_negative and c.mpn_positive and c.mpn_level is MpnLevel.VARIANT:  # V2
        return MatchOutcome.CONFLICT
    if c.attr_negative and c.gtin_negative:  # V3
        return MatchOutcome.NO_MATCH
    if c.attr_negative:  # V4
        return MatchOutcome.NO_MATCH
    if c.gtin_positive and c.mpn_negative and c.mpn_level is MpnLevel.VARIANT:  # V5
        return MatchOutcome.CONFLICT
    if c.gtin_unit_positive:  # V6a
        return MatchOutcome.MATCH
    if c.gtin_role_positive:  # V6b
        return MatchOutcome.POSSIBLE_MATCH
    if c.gtin_negative and c.mpn_positive and c.mpn_level is MpnLevel.VARIANT:  # V7
        return MatchOutcome.CONFLICT
    if c.gtin_negative and c.attr_positive:  # V8
        return MatchOutcome.CONFLICT
    if c.gtin_negative and c.mpn_negative and c.mpn_level is MpnLevel.VARIANT:  # V9
        return MatchOutcome.NO_MATCH
    if c.gtin_negative and c.attr_partial:  # V10
        return MatchOutcome.POSSIBLE_MATCH
    if c.gtin_negative:  # V11
        return MatchOutcome.NO_MATCH
    if c.gtin_conflict and (  # V12
        c.attr_positive or (c.mpn_positive and c.mpn_level is MpnLevel.VARIANT)
    ):
        return MatchOutcome.POSSIBLE_MATCH
    if (  # V13
        c.mpn_positive
        and c.mpn_level is MpnLevel.VARIANT
        and (c.attr_positive or (c.attr_empty and c.optional_positive))
        and not c.optional_negative
    ):
        return MatchOutcome.MATCH
    if c.mpn_positive and c.mpn_level is MpnLevel.VARIANT:  # V14
        return MatchOutcome.POSSIBLE_MATCH
    if (  # V15
        c.mpn_negative and c.mpn_level is MpnLevel.VARIANT and c.attr_positive
    ):
        return MatchOutcome.CONFLICT
    if (  # V16
        c.mpn_negative and c.mpn_level is MpnLevel.VARIANT and c.attr_partial
    ):
        return MatchOutcome.POSSIBLE_MATCH
    if c.mpn_negative and c.mpn_level is MpnLevel.VARIANT:  # V17
        return MatchOutcome.NO_MATCH
    if c.attr_positive and not c.optional_negative:  # V18
        return MatchOutcome.MATCH
    if c.attr_positive and c.optional_negative:  # V19
        return MatchOutcome.POSSIBLE_MATCH
    if c.attr_partial or c.mpn_positive:  # V20
        return MatchOutcome.POSSIBLE_MATCH
    return MatchOutcome.INSUFFICIENT_INFORMATION  # V21


def _unresolved_union(
    left_key: VariantKey,
    right_key: VariantKey,
) -> tuple[AttributeKey, ...]:
    left_registry = left_key.registry
    right_registry = right_key.registry

    left_keys = {
        definition.key
        for definition in left_registry.definitions
        if definition.role is AttributeRole.VARIANT_DEFINING
    }
    right_keys = {
        definition.key
        for definition in right_registry.definitions
        if definition.role is AttributeRole.VARIANT_DEFINING
    }

    unresolved = set(left_key.unresolved) | set(right_key.unresolved)

    for key in left_keys | right_keys:
        left_definition = left_registry.get(key)
        right_definition = right_registry.get(key)
        if (
            left_definition is None
            or right_definition is None
            or left_definition != right_definition
        ):
            unresolved.add(key)

    return tuple(sorted(unresolved, key=lambda key: key.value))


def _validate_family_correspondence(
    left: MatchCandidate,
    right: MatchCandidate,
    family: FamilyMatchResult,
) -> None:
    if not isinstance(family, FamilyMatchResult):
        raise TypeError("family must be a FamilyMatchResult")

    if family.left_family_key != build_family_key(left.attributes):
        raise ValueError("left family key does not correspond to the left candidate")
    if family.right_family_key != build_family_key(right.attributes):
        raise ValueError("right family key does not correspond to the right candidate")

    if family.outcome not in _PERMITTED_FAMILY_OUTCOMES:
        raise ValueError(
            f"family outcome {family.outcome.value} does not permit variant matching"
        )


def match_variant(
    left: MatchCandidate,
    right: MatchCandidate,
    *,
    family: FamilyMatchResult,
    policy: MatchPolicy | None = None,
) -> VariantMatchResult:
    """Match two candidates at the variant level within a compatible family."""
    if not isinstance(left, MatchCandidate):
        raise TypeError("left must be a MatchCandidate")
    if not isinstance(right, MatchCandidate):
        raise TypeError("right must be a MatchCandidate")
    if policy is not None and not isinstance(policy, MatchPolicy):
        raise TypeError("policy must be a MatchPolicy or None")

    if policy is None:
        policy = MatchPolicy()

    _validate_family_correspondence(left, right, family)

    policy.validate_registry(left.attributes.registry)
    policy.validate_registry(right.attributes.registry)

    left_key = build_variant_key(left.attributes, family.left_family_key)
    right_key = build_variant_key(right.attributes, family.right_family_key)

    raw_signals = build_variant_signals(left, right, policy=policy)
    gtin = _assess_gtin(left, right)
    mpn = _assess_mpn(left, right, policy)

    gtin_signal = _variant_gtin_signal(gtin)
    mpn_signal = _variant_mpn_signal(mpn)

    signals = tuple(
        signal
        for signal in raw_signals
        if signal.kind not in {SignalKind.GTIN, SignalKind.MPN}
    )
    if gtin_signal is not None:
        signals = (*signals, gtin_signal)
    if mpn_signal is not None:
        signals = (*signals, mpn_signal)

    bound = policy.bound_discriminators(left.attributes.registry)
    classification = _classify_variant(left, right, signals, bound, gtin, mpn)

    return VariantMatchResult(
        outcome=_evaluate_variant_precedence(classification),
        left_variant_key=left_key,
        right_variant_key=right_key,
        signals=signals,
        unresolved_attributes=_unresolved_union(left_key, right_key),
    )
