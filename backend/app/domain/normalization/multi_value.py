"""Read-only interpretation of multi-valued attribute observations.

This layer never rewrites ``Provenanced.state`` or unions observations. It
compares the selected ``AttributeValue`` of one key across two
``AttributeSet`` instances, reports the structural set relationship, and
separately assesses semantic compatibility using the registry definition.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeObservation,
    AttributeScalar,
    AttributeValue,
)
from app.domain.normalization.attributes import AttributeDefinition
from app.domain.normalization.values import Provenanced, ValueState

__all__ = [
    "MultiValueInterpretation",
    "MultiValueRelation",
    "SemanticCompatibility",
    "SetRelation",
    "interpret_multi_value",
]


class SetRelation(StrEnum):
    """Pure structural relationship between two value sets."""

    EQUAL = "equal"
    SUBSET = "subset"
    SUPERSET = "superset"
    OVERLAP = "overlap"
    DISJOINT = "disjoint"


class SemanticCompatibility(StrEnum):
    """What the structure and completeness evidence allow us to conclude."""

    COMPATIBLE = "compatible"
    POSSIBLY_COMPATIBLE = "possibly_compatible"
    CONTRADICTORY = "contradictory"
    UNRESOLVED = "unresolved"


class MultiValueRelation(StrEnum):
    """Public interpretation label."""

    EQUAL = "equal"
    COMPATIBLE_PARTIAL = "compatible_partial"
    CONTRADICTION = "contradiction"
    OVERLAP = "overlap"
    DISJOINT = "disjoint"
    UNRESOLVED = "unresolved"


@dataclass(frozen=True, slots=True)
class MultiValueInterpretation:
    """Immutable result of comparing one key across two attribute sets.

    ``relation`` and ``compatibility`` are symmetric. ``shared``,
    ``left_only`` and ``right_only`` preserve the left/right tuple order and
    are therefore oriented by the argument order.
    """

    key: AttributeKey
    left: Provenanced[AttributeObservation] | None
    right: Provenanced[AttributeObservation] | None
    set_relation: SetRelation | None
    relation: MultiValueRelation
    compatibility: SemanticCompatibility
    shared: tuple[AttributeScalar, ...] = ()
    left_only: tuple[AttributeScalar, ...] = ()
    right_only: tuple[AttributeScalar, ...] = ()
    left_complete: bool = False
    right_complete: bool = False
    completeness_mismatch: bool = False
    order_mismatch: bool = False
    is_single_valued: bool = False
    unresolved_reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.key, AttributeKey):
            raise TypeError("key must be an AttributeKey")

        for name in ("left", "right"):
            resolution = getattr(self, name)
            if resolution is not None and not isinstance(resolution, Provenanced):
                raise TypeError(f"{name} must be a Provenanced value or None")

        relation = MultiValueRelation(self.relation)
        compatibility = SemanticCompatibility(self.compatibility)
        object.__setattr__(self, "relation", relation)
        object.__setattr__(self, "compatibility", compatibility)

        if self.set_relation is not None:
            set_relation = SetRelation(self.set_relation)
            object.__setattr__(self, "set_relation", set_relation)

        for name in (
            "shared",
            "left_only",
            "right_only",
        ):
            try:
                items = tuple(getattr(self, name))
            except TypeError as exc:
                raise TypeError(f"{name} must be an iterable") from exc
            object.__setattr__(self, name, items)

        for name in (
            "left_complete",
            "right_complete",
            "completeness_mismatch",
            "order_mismatch",
            "is_single_valued",
        ):
            if not isinstance(getattr(self, name), bool):
                raise TypeError(f"{name} must be a bool")

        if self.set_relation is None:
            if relation is not MultiValueRelation.UNRESOLVED:
                raise ValueError("no structural relation requires UNRESOLVED")
            if compatibility is not SemanticCompatibility.UNRESOLVED:
                raise ValueError("no structural relation requires UNRESOLVED")
            if self.shared or self.left_only or self.right_only:
                raise ValueError("no structural relation means no set differences")
            if self.unresolved_reason is None:
                raise ValueError("an unresolved result must explain why")
        elif self.unresolved_reason is not None:
            raise ValueError("a compared result must not carry an unresolved reason")


def _selected(
    resolution: Provenanced[AttributeObservation] | None,
) -> AttributeValue | None:
    if resolution is None:
        return None
    return resolution.value if isinstance(resolution.value, AttributeValue) else None


def _side_reason(
    resolution: Provenanced[AttributeObservation] | None,
    side: str,
) -> str | None:
    if resolution is None:
        return f"{side}:missing"
    if resolution.state is ValueState.UNKNOWN:
        return f"{side}:unknown"
    if resolution.state is ValueState.AMBIGUOUS:
        return f"{side}:ambiguous"
    if resolution.state is ValueState.CONFLICTING:
        return f"{side}:conflicting"
    if resolution.state is ValueState.MISSING:
        return f"{side}:missing"
    return None


def _classify(left: frozenset, right: frozenset) -> SetRelation:
    if left == right:
        return SetRelation.EQUAL
    if left < right:
        return SetRelation.SUBSET
    if left > right:
        return SetRelation.SUPERSET
    if left & right:
        return SetRelation.OVERLAP
    return SetRelation.DISJOINT


def _interpret(
    set_relation: SetRelation,
    left_complete: bool,
    right_complete: bool,
    is_single_valued: bool,
) -> tuple[MultiValueRelation, SemanticCompatibility]:
    if set_relation is SetRelation.EQUAL:
        return MultiValueRelation.EQUAL, SemanticCompatibility.COMPATIBLE

    if is_single_valued:
        return (
            MultiValueRelation.CONTRADICTION,
            SemanticCompatibility.CONTRADICTORY,
        )

    if set_relation in {SetRelation.SUBSET, SetRelation.SUPERSET}:
        smaller_complete = (
            left_complete if set_relation is SetRelation.SUBSET else right_complete
        )
        if smaller_complete:
            return (
                MultiValueRelation.CONTRADICTION,
                SemanticCompatibility.CONTRADICTORY,
            )
        return (
            MultiValueRelation.COMPATIBLE_PARTIAL,
            SemanticCompatibility.POSSIBLY_COMPATIBLE,
        )

    any_complete = left_complete or right_complete

    if set_relation is SetRelation.OVERLAP:
        if any_complete:
            return MultiValueRelation.OVERLAP, SemanticCompatibility.CONTRADICTORY
        return (
            MultiValueRelation.UNRESOLVED,
            SemanticCompatibility.POSSIBLY_COMPATIBLE,
        )

    if any_complete:
        return MultiValueRelation.DISJOINT, SemanticCompatibility.CONTRADICTORY
    return MultiValueRelation.UNRESOLVED, SemanticCompatibility.POSSIBLY_COMPATIBLE


def interpret_multi_value(
    left: AttributeSet,
    right: AttributeSet,
    key: AttributeKey,
) -> MultiValueInterpretation:
    """Interpret one attribute key across two sets, without merging them.

    The definition comes from the sets' registries. Both sets must register the
    key with an equal definition. Missing or unresolved selected values produce
    an explicit UNRESOLVED result instead of an empty set.
    """
    if not isinstance(left, AttributeSet):
        raise TypeError("left must be an AttributeSet")
    if not isinstance(right, AttributeSet):
        raise TypeError("right must be an AttributeSet")
    if not isinstance(key, AttributeKey):
        raise TypeError("key must be an AttributeKey")

    left_definition = left.registry.get(key)
    right_definition = right.registry.get(key)
    if left_definition is None or right_definition is None:
        raise LookupError(f"attribute key not registered: {key.value}")
    if left_definition != right_definition:
        raise ValueError("attribute sets disagree on the definition for the key")

    definition: AttributeDefinition = left_definition
    left_resolution = left.get(key)
    right_resolution = right.get(key)
    left_value = _selected(left_resolution)
    right_value = _selected(right_resolution)

    is_single_valued = definition.max_values == 1

    left_unresolved = (
        left_resolution is None
        or left_resolution.state is ValueState.CONFLICTING
        or left_value is None
    )
    right_unresolved = (
        right_resolution is None
        or right_resolution.state is ValueState.CONFLICTING
        or right_value is None
    )

    if left_unresolved or right_unresolved:
        reasons = tuple(
            reason
            for reason in (
                _side_reason(left_resolution, "left"),
                _side_reason(right_resolution, "right"),
            )
            if reason is not None
        )
        return MultiValueInterpretation(
            key=key,
            left=left_resolution,
            right=right_resolution,
            set_relation=None,
            relation=MultiValueRelation.UNRESOLVED,
            compatibility=SemanticCompatibility.UNRESOLVED,
            is_single_valued=is_single_valued,
            unresolved_reason=",".join(reasons) or "no comparable observation",
        )

    left_set = frozenset(left_value.values)
    right_set = frozenset(right_value.values)
    set_relation = _classify(left_set, right_set)

    relation, compatibility = _interpret(
        set_relation,
        left_value.is_complete,
        right_value.is_complete,
        is_single_valued,
    )

    return MultiValueInterpretation(
        key=key,
        left=left_resolution,
        right=right_resolution,
        set_relation=set_relation,
        relation=relation,
        compatibility=compatibility,
        shared=tuple(value for value in left_value.values if value in right_set),
        left_only=tuple(value for value in left_value.values if value not in right_set),
        right_only=tuple(
            value for value in right_value.values if value not in left_set
        ),
        left_complete=left_value.is_complete,
        right_complete=right_value.is_complete,
        completeness_mismatch=(
            left_set == right_set and left_value.is_complete != right_value.is_complete
        ),
        order_mismatch=(
            left_set == right_set and left_value.values != right_value.values
        ),
        is_single_valued=is_single_valued,
    )
