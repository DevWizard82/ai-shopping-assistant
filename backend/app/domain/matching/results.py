"""Immutable matching result contracts.

These types describe decisions and their explanations. They contain no
matching algorithms: rule evaluation belongs to the matching engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from app.domain.matching.family_key import FamilyKey
from app.domain.matching.variant_key import VariantKey
from app.domain.normalization.attribute_values import AttributeKey

__all__ = [
    "FamilyMatchResult",
    "MatchOutcome",
    "MatchSignal",
    "OverallRelation",
    "ProductMatchResult",
    "SignalDirection",
    "SignalKind",
    "SignalStrength",
    "VariantMatchResult",
]


class MatchOutcome(StrEnum):
    MATCH = "match"
    POSSIBLE_MATCH = "possible_match"
    NO_MATCH = "no_match"
    INSUFFICIENT_INFORMATION = "insufficient_information"
    CONFLICT = "conflict"


class OverallRelation(StrEnum):
    SAME_PRODUCT = "same_product"
    SAME_FAMILY_DIFFERENT_VARIANT = "same_family_different_variant"
    DIFFERENT_FAMILY = "different_family"
    UNCERTAIN = "uncertain"
    CONFLICT = "conflict"


class SignalKind(StrEnum):
    CATEGORY = "category"
    GTIN = "gtin"
    MPN = "mpn"
    BRAND = "brand"
    MODEL_NAME = "model_name"
    MODEL_NUMBER = "model_number"
    VARIANT_ATTRIBUTE = "variant_attribute"
    DESCRIPTIVE_ATTRIBUTE = "descriptive_attribute"
    COMPLETENESS = "completeness"
    CONFIGURATION = "configuration"


class SignalDirection(StrEnum):
    SUPPORTS = "supports"
    OPPOSES = "opposes"
    NEUTRAL = "neutral"


class SignalStrength(StrEnum):
    DECISIVE = "decisive"
    STRONG = "strong"
    WEAK = "weak"


_ATTRIBUTE_SCOPED_KINDS = frozenset(
    {SignalKind.VARIANT_ATTRIBUTE, SignalKind.DESCRIPTIVE_ATTRIBUTE}
)
_POSITIVE_OUTCOMES = frozenset({MatchOutcome.MATCH, MatchOutcome.POSSIBLE_MATCH})


def _require_str(value: object, name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string, got {type(value).__name__}")
    return value


def _require_non_empty_str(value: object, name: str) -> str:
    text = _require_str(value, name)
    if not text.strip():
        raise ValueError(f"{name} must not be empty")
    return text


def _coerce_enum(enum_type, value: object, name: str):
    try:
        return enum_type(value)
    except ValueError as exc:
        raise ValueError(f"unknown {name}: {value!r}") from exc


@dataclass(frozen=True, slots=True)
class MatchSignal:
    """One explained piece of matching evidence.

    Configuration diagnostics are ``CONFIGURATION`` signals with a
    ``NEUTRAL`` direction. They never count as product evidence.
    """

    kind: SignalKind
    direction: SignalDirection
    strength: SignalStrength
    attribute_key: AttributeKey | None
    explanation: str

    def __post_init__(self) -> None:
        kind = _coerce_enum(SignalKind, self.kind, "signal kind")
        direction = _coerce_enum(SignalDirection, self.direction, "signal direction")
        strength = _coerce_enum(SignalStrength, self.strength, "signal strength")
        object.__setattr__(self, "kind", kind)
        object.__setattr__(self, "direction", direction)
        object.__setattr__(self, "strength", strength)

        object.__setattr__(
            self,
            "explanation",
            _require_non_empty_str(self.explanation, "explanation").strip(),
        )

        if self.attribute_key is not None and not isinstance(
            self.attribute_key, AttributeKey
        ):
            raise TypeError("attribute_key must be an AttributeKey or None")

        if kind in _ATTRIBUTE_SCOPED_KINDS and self.attribute_key is None:
            raise ValueError(f"{kind.value} signals require an attribute key")
        if (
            kind not in _ATTRIBUTE_SCOPED_KINDS
            and kind is not SignalKind.CONFIGURATION
            and self.attribute_key is not None
        ):
            raise ValueError(f"{kind.value} signals must not carry an attribute key")

        if (
            kind is SignalKind.CONFIGURATION
            and direction is not SignalDirection.NEUTRAL
        ):
            raise ValueError("configuration signals must be NEUTRAL")


def _signal_sort_key(signal: MatchSignal) -> tuple:
    return (
        signal.kind.value,
        signal.direction.value,
        signal.strength.value,
        signal.attribute_key.value if signal.attribute_key is not None else "",
        signal.explanation,
    )


def _freeze_signals(signals: object) -> tuple[MatchSignal, ...]:
    try:
        frozen = tuple(signals)  # type: ignore[arg-type]
    except TypeError as exc:
        raise TypeError("signals must be an iterable") from exc

    for signal in frozen:
        if not isinstance(signal, MatchSignal):
            raise TypeError("signals must contain MatchSignal records")

    return tuple(sorted(frozen, key=_signal_sort_key))


def _validate_outcome_signals(
    outcome: MatchOutcome,
    signals: tuple[MatchSignal, ...],
) -> None:
    supports = tuple(
        signal for signal in signals if signal.direction is SignalDirection.SUPPORTS
    )
    opposes = tuple(
        signal for signal in signals if signal.direction is SignalDirection.OPPOSES
    )

    if outcome is MatchOutcome.MATCH:
        if not supports:
            raise ValueError("MATCH requires at least one SUPPORTS signal")
        if any(signal.strength is SignalStrength.DECISIVE for signal in opposes):
            raise ValueError("MATCH cannot carry a DECISIVE OPPOSES signal")

    if outcome is MatchOutcome.NO_MATCH and not opposes:
        raise ValueError("NO_MATCH requires at least one OPPOSES signal")

    if outcome is MatchOutcome.CONFLICT and not (supports and opposes):
        raise ValueError("CONFLICT requires both SUPPORTS and OPPOSES signals")


def _require_family_key(value: object, name: str) -> FamilyKey:
    if not isinstance(value, FamilyKey):
        raise TypeError(f"{name} must be a FamilyKey")
    return value


def _require_variant_key(value: object, name: str) -> VariantKey:
    if not isinstance(value, VariantKey):
        raise TypeError(f"{name} must be a VariantKey")
    return value


@dataclass(frozen=True, slots=True)
class FamilyMatchResult:
    """Family-level decision with its explained signals."""

    outcome: MatchOutcome
    left_family_key: FamilyKey
    right_family_key: FamilyKey
    signals: tuple[MatchSignal, ...]

    def __post_init__(self) -> None:
        outcome = _coerce_enum(MatchOutcome, self.outcome, "match outcome")
        object.__setattr__(self, "outcome", outcome)
        object.__setattr__(
            self,
            "left_family_key",
            _require_family_key(self.left_family_key, "left_family_key"),
        )
        object.__setattr__(
            self,
            "right_family_key",
            _require_family_key(self.right_family_key, "right_family_key"),
        )

        signals = _freeze_signals(self.signals)
        _validate_outcome_signals(outcome, signals)
        object.__setattr__(self, "signals", signals)

    @property
    def configuration_issues(self) -> tuple[str, ...]:
        return tuple(
            signal.explanation
            for signal in self.signals
            if signal.kind is SignalKind.CONFIGURATION
        )


@dataclass(frozen=True, slots=True)
class VariantMatchResult:
    """Variant-level decision with unresolved attributes and signals."""

    outcome: MatchOutcome
    left_variant_key: VariantKey
    right_variant_key: VariantKey
    signals: tuple[MatchSignal, ...]
    unresolved_attributes: tuple[AttributeKey, ...] = ()

    def __post_init__(self) -> None:
        outcome = _coerce_enum(MatchOutcome, self.outcome, "match outcome")
        object.__setattr__(self, "outcome", outcome)
        object.__setattr__(
            self,
            "left_variant_key",
            _require_variant_key(self.left_variant_key, "left_variant_key"),
        )
        object.__setattr__(
            self,
            "right_variant_key",
            _require_variant_key(self.right_variant_key, "right_variant_key"),
        )

        signals = _freeze_signals(self.signals)
        _validate_outcome_signals(outcome, signals)
        object.__setattr__(self, "signals", signals)

        try:
            unresolved = tuple(self.unresolved_attributes)
        except TypeError as exc:
            raise TypeError("unresolved_attributes must be an iterable") from exc
        for key in unresolved:
            if not isinstance(key, AttributeKey):
                raise TypeError("unresolved_attributes must contain AttributeKey")
        object.__setattr__(
            self,
            "unresolved_attributes",
            tuple(sorted(set(unresolved), key=lambda key: key.value)),
        )

    @property
    def configuration_issues(self) -> tuple[str, ...]:
        return tuple(
            signal.explanation
            for signal in self.signals
            if signal.kind is SignalKind.CONFIGURATION
        )


@dataclass(frozen=True, slots=True)
class ProductMatchResult:
    """Aggregate result. The overall relation is derived, never supplied."""

    family: FamilyMatchResult
    variant: VariantMatchResult | None = None
    relation: OverallRelation = field(init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.family, FamilyMatchResult):
            raise TypeError("family must be a FamilyMatchResult")
        if self.variant is not None and not isinstance(
            self.variant, VariantMatchResult
        ):
            raise TypeError("variant must be a VariantMatchResult or None")

        needs_variant = self.family.outcome in _POSITIVE_OUTCOMES
        if needs_variant and self.variant is None:
            raise ValueError("this family outcome requires a variant result")
        if not needs_variant and self.variant is not None:
            raise ValueError("this family outcome must not carry a variant result")

        object.__setattr__(self, "relation", self._derive_relation())

    def _derive_relation(self) -> OverallRelation:
        family_outcome = self.family.outcome

        if family_outcome is MatchOutcome.NO_MATCH:
            return OverallRelation.DIFFERENT_FAMILY
        if family_outcome is MatchOutcome.INSUFFICIENT_INFORMATION:
            return OverallRelation.UNCERTAIN
        if family_outcome is MatchOutcome.CONFLICT:
            return OverallRelation.CONFLICT

        variant = self.variant
        if variant is None:
            raise ValueError("positive family outcome requires a variant result")
        variant_outcome = variant.outcome

        if variant_outcome is MatchOutcome.CONFLICT:
            return OverallRelation.CONFLICT
        if family_outcome is MatchOutcome.POSSIBLE_MATCH:
            return OverallRelation.UNCERTAIN
        if variant_outcome is MatchOutcome.MATCH:
            return OverallRelation.SAME_PRODUCT
        if variant_outcome is MatchOutcome.NO_MATCH:
            return OverallRelation.SAME_FAMILY_DIFFERENT_VARIANT
        return OverallRelation.UNCERTAIN

    @property
    def signals(self) -> tuple[MatchSignal, ...]:
        variant_signals = self.variant.signals if self.variant is not None else ()
        return self.family.signals + variant_signals

    @property
    def explanation(self) -> tuple[str, ...]:
        return tuple(signal.explanation for signal in self.signals)

    @property
    def configuration_issues(self) -> tuple[str, ...]:
        variant_issues = (
            self.variant.configuration_issues if self.variant is not None else ()
        )
        return self.family.configuration_issues + variant_issues
