"""Signal construction from two matching candidates.

Signals describe evidence. They do not decide family or variant outcomes, which
belongs to the matching engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from app.domain.matching.policy import (
    MatchPolicy,
    MpnLevel,
    RegistryCompatibility,
    identifier_like_identity_keys,
    shared_mpn_level,
)
from app.domain.matching.results import (
    MatchSignal,
    SignalDirection,
    SignalKind,
    SignalStrength,
)
from app.domain.normalization.attribute_set import AttributeEntry, AttributeSet
from app.domain.normalization.attribute_values import (
    AttributeDimensionMismatchError,
    AttributeKey,
    AttributeMeasure,
    AttributeUnit,
    AttributeValue,
    InexactAttributeMeasurementError,
)
from app.domain.normalization.attributes import AttributeDefinition, AttributeRegistry
from app.domain.normalization.identifiers import GtinRole, VariantIdentifiers
from app.domain.normalization.multi_value import (
    MultiValueRelation,
    SemanticCompatibility,
    interpret_multi_value,
)
from app.domain.normalization.units import (
    DimensionMismatchError,
    InexactConversionError,
    Quantity,
    Unit,
)
from app.domain.normalization.values import Evidence, Provenanced, SourceRef, ValueState

__all__ = [
    "MatchCandidate",
    "build_category_signal",
    "build_family_signals",
    "build_variant_signals",
]

_CONCRETE_STATES = frozenset(
    {ValueState.EXPLICIT, ValueState.EXTRACTED, ValueState.MANUAL}
)
_GTIN_ROLE_ORDER = (GtinRole.UNIT, GtinRole.MULTIPACK, GtinRole.CASE)


class _IdentifierClass(StrEnum):
    PLUS = "plus"
    MINUS = "minus"
    QUESTION = "question"
    MISSING = "missing"


class _AttributeRelation(StrEnum):
    EQUAL = "equal"
    PARTIAL = "partial"
    CONTRADICTION = "contradiction"
    UNRESOLVED = "unresolved"


@dataclass(frozen=True, slots=True)
class _AttributeComparison:
    key: AttributeKey
    relation: _AttributeRelation
    explanation: str


@dataclass(frozen=True, slots=True)
class MatchCandidate:
    """One product observation: validated attributes plus identifier claims."""

    attributes: AttributeSet
    identifiers: VariantIdentifiers = field(default_factory=VariantIdentifiers)
    mpn_level: MpnLevel | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.attributes, AttributeSet):
            raise TypeError("attributes must be an AttributeSet")
        if not isinstance(self.identifiers, VariantIdentifiers):
            raise TypeError("identifiers must be VariantIdentifiers")
        if self.mpn_level is not None:
            try:
                level = MpnLevel(self.mpn_level)
            except ValueError as exc:
                raise ValueError(f"unknown MPN level: {self.mpn_level!r}") from exc
            object.__setattr__(self, "mpn_level", level)


def _policy(policy: MatchPolicy | None) -> MatchPolicy:
    if policy is None:
        return MatchPolicy()
    if not isinstance(policy, MatchPolicy):
        raise TypeError("policy must be a MatchPolicy or None")
    return policy


def _candidate(value: object, name: str) -> MatchCandidate:
    if not isinstance(value, MatchCandidate):
        raise TypeError(f"{name} must be a MatchCandidate")
    return value


# --- Identifier classification -------------------------------------------


def _gtin_by_role(identifiers: VariantIdentifiers) -> dict[GtinRole, set[str]]:
    grouped: dict[GtinRole, set[str]] = {}
    for claim in identifiers.gtin_claims:
        grouped.setdefault(claim.role, set()).add(claim.gtin.canonical)
    return grouped


def _classify_gtin(
    left: MatchCandidate,
    right: MatchCandidate,
) -> tuple[_IdentifierClass, GtinRole | None]:
    left_roles = _gtin_by_role(left.identifiers)
    right_roles = _gtin_by_role(right.identifiers)

    for role in _GTIN_ROLE_ORDER:
        left_values = left_roles.get(role)
        right_values = right_roles.get(role)
        if not left_values or not right_values:
            continue
        if left_values == right_values:
            return _IdentifierClass.PLUS, role
        if left_values & right_values:
            return _IdentifierClass.QUESTION, role
        return _IdentifierClass.MINUS, role

    return _IdentifierClass.MISSING, None


def _mpn_keys(candidate: MatchCandidate) -> set[tuple[str, str, str]]:
    return {
        claim.mpn.identity_key
        for claim in candidate.identifiers.mpn_claims
        if claim.mpn.identity_key is not None
    }


def _classify_mpn(
    left: MatchCandidate,
    right: MatchCandidate,
) -> _IdentifierClass:
    left_keys = _mpn_keys(left)
    right_keys = _mpn_keys(right)

    if not left_keys or not right_keys:
        return _IdentifierClass.MISSING
    if len(left_keys) == 1 and len(right_keys) == 1 and left_keys == right_keys:
        return _IdentifierClass.PLUS
    if left_keys & right_keys:
        return _IdentifierClass.QUESTION
    return _IdentifierClass.MINUS


def _has_unscoped_mpn(candidate: MatchCandidate) -> bool:
    return any(
        not claim.mpn.is_match_eligible for claim in candidate.identifiers.mpn_claims
    )


def _candidate_level(candidate: MatchCandidate, policy: MatchPolicy) -> MpnLevel:
    return candidate.mpn_level or policy.mpn_level


# --- Attribute comparison ------------------------------------------------


def _canonical_value(
    value: AttributeValue,
    definition: AttributeDefinition,
) -> AttributeValue | None:
    """Convert a copy of ``value`` to the definition's canonical unit.

    The original value is never mutated. Returns ``None`` when a conversion is
    inexact, unsupported or impossible.
    """
    canonical_scalars = []

    for scalar in value.values:
        if isinstance(scalar, Quantity):
            unit = definition.canonical_unit
            if not isinstance(unit, Unit):
                return None
            try:
                canonical_scalars.append(scalar.to(unit).quantity)
            except (DimensionMismatchError, InexactConversionError):
                return None
        elif isinstance(scalar, AttributeMeasure):
            unit = definition.canonical_unit
            if not isinstance(unit, AttributeUnit):
                return None
            try:
                canonical_scalars.append(scalar.to(unit))
            except (
                AttributeDimensionMismatchError,
                InexactAttributeMeasurementError,
            ):
                return None
        else:
            canonical_scalars.append(scalar)

    try:
        return AttributeValue(
            value.key,
            tuple(canonical_scalars),
            raw_text=value.raw_text,
            is_complete=value.is_complete,
        )
    except (TypeError, ValueError):
        return None


def _comparison_set(
    registry: AttributeRegistry,
    key: AttributeKey,
    value: AttributeValue,
    source: SourceRef,
) -> AttributeSet:
    entry = AttributeEntry(
        key=key,
        resolution=Provenanced(
            evidence=(Evidence(value=value, state=ValueState.EXPLICIT, source=source),)
        ),
    )
    return AttributeSet(registry=registry, entries=(entry,))


def _compare_attribute(
    left: AttributeSet,
    right: AttributeSet,
    key: AttributeKey,
) -> _AttributeComparison:
    left_definition = left.registry.get(key)
    right_definition = right.registry.get(key)

    if (
        left_definition is None
        or right_definition is None
        or left_definition != right_definition
    ):
        return _AttributeComparison(
            key, _AttributeRelation.UNRESOLVED, "definition unavailable or incompatible"
        )

    left_resolution = left.get(key)
    right_resolution = right.get(key)
    if left_resolution is None or right_resolution is None:
        return _AttributeComparison(key, _AttributeRelation.UNRESOLVED, "missing")

    if (
        left_resolution.state not in _CONCRETE_STATES
        or right_resolution.state not in _CONCRETE_STATES
        or not isinstance(left_resolution.value, AttributeValue)
        or not isinstance(right_resolution.value, AttributeValue)
    ):
        return _AttributeComparison(
            key,
            _AttributeRelation.UNRESOLVED,
            f"state {left_resolution.state.value}/{right_resolution.state.value}",
        )

    left_value = _canonical_value(left_resolution.value, left_definition)
    right_value = _canonical_value(right_resolution.value, right_definition)
    if left_value is None or right_value is None:
        return _AttributeComparison(
            key,
            _AttributeRelation.UNRESOLVED,
            "cannot canonicalize to the definition unit",
        )

    source = left_resolution.evidence[0].source
    try:
        comparison_left = _comparison_set(left.registry, key, left_value, source)
        comparison_right = _comparison_set(right.registry, key, right_value, source)
        interpretation = interpret_multi_value(comparison_left, comparison_right, key)
    except (LookupError, TypeError, ValueError):
        return _AttributeComparison(
            key, _AttributeRelation.UNRESOLVED, "comparison values are incompatible"
        )

    if interpretation.compatibility is SemanticCompatibility.CONTRADICTORY:
        relation = _AttributeRelation.CONTRADICTION
    elif interpretation.relation is MultiValueRelation.EQUAL:
        relation = _AttributeRelation.EQUAL
    elif interpretation.relation is MultiValueRelation.COMPATIBLE_PARTIAL:
        relation = _AttributeRelation.PARTIAL
    else:
        relation = _AttributeRelation.UNRESOLVED

    return _AttributeComparison(
        key,
        relation,
        f"{interpretation.relation.value}/{interpretation.compatibility.value}",
    )


def _compare_identity_group(
    left: AttributeSet,
    right: AttributeSet,
    keys: tuple[AttributeKey, ...],
) -> _AttributeRelation:
    relations = tuple(_compare_attribute(left, right, key).relation for key in keys)

    if any(relation is _AttributeRelation.CONTRADICTION for relation in relations):
        return _AttributeRelation.CONTRADICTION
    if any(relation is _AttributeRelation.EQUAL for relation in relations):
        return _AttributeRelation.EQUAL
    if any(relation is _AttributeRelation.PARTIAL for relation in relations):
        return _AttributeRelation.PARTIAL
    return _AttributeRelation.UNRESOLVED


# --- Signal builders -----------------------------------------------------


def build_category_signal(
    compatibility: RegistryCompatibility,
    policy: MatchPolicy,
) -> MatchSignal:
    if compatibility is RegistryCompatibility.IDENTICAL:
        return MatchSignal(
            SignalKind.CATEGORY,
            SignalDirection.SUPPORTS,
            SignalStrength.WEAK,
            None,
            "identical category registry",
        )

    if compatibility is RegistryCompatibility.DIFFERENT_CATEGORY:
        return MatchSignal(
            SignalKind.CATEGORY,
            SignalDirection.OPPOSES,
            SignalStrength.DECISIVE,
            None,
            "different category registries",
        )

    if policy.allow_partial_registry_comparison:
        return MatchSignal(
            SignalKind.CATEGORY,
            SignalDirection.NEUTRAL,
            SignalStrength.WEAK,
            None,
            "same category but different definitions; partial comparison allowed",
        )

    return MatchSignal(
        SignalKind.CATEGORY,
        SignalDirection.NEUTRAL,
        SignalStrength.STRONG,
        None,
        "same category but different definitions; matching rejected by default",
    )


def _gtin_signal(
    classification: _IdentifierClass,
    role: GtinRole | None,
) -> MatchSignal | None:
    if classification is _IdentifierClass.MISSING or role is None:
        return None

    if classification is _IdentifierClass.PLUS:
        return MatchSignal(
            SignalKind.GTIN,
            SignalDirection.SUPPORTS,
            SignalStrength.DECISIVE if role is GtinRole.UNIT else SignalStrength.STRONG,
            None,
            f"shared {role.value} GTIN",
        )

    if classification is _IdentifierClass.MINUS:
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


def _mpn_signal(
    classification: _IdentifierClass,
    level: MpnLevel,
    *,
    positive_strength: SignalStrength = SignalStrength.STRONG,
) -> MatchSignal | None:
    if classification is _IdentifierClass.MISSING:
        return None

    if classification is _IdentifierClass.PLUS:
        return MatchSignal(
            SignalKind.MPN,
            SignalDirection.SUPPORTS,
            positive_strength,
            None,
            f"shared manufacturer-scoped MPN ({level.value} level)",
        )

    if classification is _IdentifierClass.MINUS:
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

    return MatchSignal(
        SignalKind.MPN,
        SignalDirection.NEUTRAL,
        SignalStrength.WEAK,
        None,
        "conflicting MPN claims",
    )


def _identity_signal(
    kind: SignalKind,
    relation: _AttributeRelation,
    policy: MatchPolicy,
    keys: tuple[AttributeKey, ...],
) -> MatchSignal:
    key_names = ",".join(key.value for key in keys)

    if relation is _AttributeRelation.EQUAL:
        return MatchSignal(
            kind,
            SignalDirection.SUPPORTS,
            SignalStrength.STRONG,
            None,
            f"{key_names} agree",
        )

    if relation is _AttributeRelation.CONTRADICTION:
        if kind is SignalKind.BRAND:
            decisive = policy.brand_mismatch_is_decisive
        else:
            decisive = policy.model_mismatch_is_decisive
        return MatchSignal(
            kind,
            SignalDirection.OPPOSES,
            SignalStrength.DECISIVE if decisive else SignalStrength.STRONG,
            None,
            f"{key_names} disagree",
        )

    return MatchSignal(
        kind,
        SignalDirection.NEUTRAL,
        SignalStrength.WEAK,
        None,
        f"{key_names} unresolved",
    )


def _attribute_signal(
    comparison: _AttributeComparison,
    *,
    mandatory: bool,
) -> MatchSignal:
    if comparison.relation is _AttributeRelation.EQUAL:
        direction = SignalDirection.SUPPORTS
        strength = SignalStrength.STRONG if mandatory else SignalStrength.WEAK
    elif comparison.relation is _AttributeRelation.CONTRADICTION:
        direction = SignalDirection.OPPOSES
        strength = SignalStrength.STRONG if mandatory else SignalStrength.WEAK
    else:
        direction, strength = SignalDirection.NEUTRAL, SignalStrength.WEAK

    label = "mandatory" if mandatory else "optional"
    return MatchSignal(
        SignalKind.VARIANT_ATTRIBUTE,
        direction,
        strength,
        comparison.key,
        f"{label} {comparison.key.value}: {comparison.relation.value} "
        f"({comparison.explanation})",
    )


def _completeness_signal(
    relations: tuple[_AttributeComparison, ...],
    threshold: int,
) -> MatchSignal:
    equal = sum(1 for item in relations if item.relation is _AttributeRelation.EQUAL)
    contradictory = sum(
        1 for item in relations if item.relation is _AttributeRelation.CONTRADICTION
    )
    unresolved = len(relations) - equal - contradictory

    if not relations:
        direction, strength = SignalDirection.NEUTRAL, SignalStrength.WEAK
        detail = "no mandatory discriminators"
    elif contradictory:
        direction, strength = SignalDirection.OPPOSES, SignalStrength.STRONG
        detail = f"{contradictory} contradictory mandatory discriminator(s)"
    elif equal >= threshold:
        direction, strength = SignalDirection.SUPPORTS, SignalStrength.STRONG
        detail = f"{equal} mandatory discriminator(s) satisfied"
    else:
        direction, strength = SignalDirection.NEUTRAL, SignalStrength.WEAK
        detail = f"{equal} equal, {unresolved} unresolved, threshold {threshold}"

    return MatchSignal(
        SignalKind.COMPLETENESS,
        direction,
        strength,
        None,
        detail,
    )


def _level_mismatch_signal(
    left_level: MpnLevel,
    right_level: MpnLevel,
    shared: MpnLevel,
) -> MatchSignal | None:
    if left_level is right_level:
        return None
    return MatchSignal(
        SignalKind.CONFIGURATION,
        SignalDirection.NEUTRAL,
        SignalStrength.WEAK,
        None,
        f"MPN level mismatch: {left_level.value}/{right_level.value}; "
        f"using {shared.value}",
    )


def _configuration_signals(
    registry: AttributeRegistry,
) -> tuple[MatchSignal, ...]:
    keys = identifier_like_identity_keys(registry)
    if not keys:
        return ()

    return tuple(
        MatchSignal(
            SignalKind.CONFIGURATION,
            SignalDirection.NEUTRAL,
            SignalStrength.WEAK,
            key,
            f"IDENTITY attribute {key.value} accepts an identifier scalar; "
            "excluded from FamilyKey",
        )
        for key in keys
    )


def build_family_signals(
    left: MatchCandidate,
    right: MatchCandidate,
    *,
    policy: MatchPolicy | None = None,
) -> tuple[MatchSignal, ...]:
    """Construct family-level signals without deciding an outcome."""
    left = _candidate(left, "left")
    right = _candidate(right, "right")
    policy = _policy(policy)
    policy.validate_registry(left.attributes.registry)

    compatibility = policy.registry_compatibility(left.attributes, right.attributes)
    signals: list[MatchSignal] = [build_category_signal(compatibility, policy)]
    signals.extend(_configuration_signals(left.attributes.registry))

    if (
        compatibility is RegistryCompatibility.SAME_CATEGORY_DIFFERENT_DEFINITIONS
        and not policy.allow_partial_registry_comparison
    ):
        # The compatibility gate blocks ordinary product evidence. Only the
        # category diagnostic (and configuration diagnostics) may escape.
        return tuple(signals)

    gtin_class, gtin_role = _classify_gtin(left, right)
    # A different GTIN is neutral for family identity: variants of one family
    # have different GTINs. It remains negative at the variant layer.
    if gtin_class is not _IdentifierClass.MINUS:
        gtin_signal = _gtin_signal(gtin_class, gtin_role)
        if gtin_signal is not None:
            signals.append(gtin_signal)

    left_level = _candidate_level(left, policy)
    right_level = _candidate_level(right, policy)
    level, mismatch = shared_mpn_level(left_level, right_level)
    if mismatch:
        level_signal = _level_mismatch_signal(left_level, right_level, level)
        if level_signal is not None:
            signals.append(level_signal)

    mpn_signal = _mpn_signal(_classify_mpn(left, right), level)
    if mpn_signal is not None:
        signals.append(mpn_signal)

    if _has_unscoped_mpn(left) or _has_unscoped_mpn(right):
        signals.append(
            MatchSignal(
                SignalKind.MPN,
                SignalDirection.NEUTRAL,
                SignalStrength.WEAK,
                None,
                "unscoped MPN ignored",
            )
        )

    for kind, keys in (
        (SignalKind.BRAND, policy.brand_keys),
        (SignalKind.MODEL_NAME, policy.model_name_keys),
        (SignalKind.MODEL_NUMBER, policy.model_number_keys),
    ):
        if keys:
            signals.append(
                _identity_signal(
                    kind,
                    _compare_identity_group(left.attributes, right.attributes, keys),
                    policy,
                    keys,
                )
            )

    return tuple(signals)


def build_variant_signals(
    left: MatchCandidate,
    right: MatchCandidate,
    *,
    policy: MatchPolicy | None = None,
) -> tuple[MatchSignal, ...]:
    """Construct variant-level signals without deciding an outcome."""
    left = _candidate(left, "left")
    right = _candidate(right, "right")
    policy = _policy(policy)
    bound = policy.bound_discriminators(left.attributes.registry)

    signals: list[MatchSignal] = []

    gtin_class, gtin_role = _classify_gtin(left, right)
    gtin_signal = _gtin_signal(gtin_class, gtin_role)
    if gtin_signal is not None:
        signals.append(gtin_signal)

    left_level = _candidate_level(left, policy)
    right_level = _candidate_level(right, policy)
    level, mismatch = shared_mpn_level(left_level, right_level)
    if mismatch:
        level_signal = _level_mismatch_signal(left_level, right_level, level)
        if level_signal is not None:
            signals.append(level_signal)

    mpn_signal = _mpn_signal(
        _classify_mpn(left, right),
        level,
        positive_strength=(
            SignalStrength.STRONG if level is MpnLevel.VARIANT else SignalStrength.WEAK
        ),
    )
    if mpn_signal is not None:
        signals.append(mpn_signal)

    if _has_unscoped_mpn(left) or _has_unscoped_mpn(right):
        signals.append(
            MatchSignal(
                SignalKind.MPN,
                SignalDirection.NEUTRAL,
                SignalStrength.WEAK,
                None,
                "unscoped MPN ignored",
            )
        )

    mandatory_comparisons = tuple(
        _compare_attribute(left.attributes, right.attributes, key)
        for key in bound.mandatory_keys
    )
    for comparison in mandatory_comparisons:
        signals.append(_attribute_signal(comparison, mandatory=True))

    for key in bound.optional_keys:
        signals.append(
            _attribute_signal(
                _compare_attribute(left.attributes, right.attributes, key),
                mandatory=False,
            )
        )

    signals.append(_completeness_signal(mandatory_comparisons, bound.threshold))

    return tuple(signals)
