"""Completeness reporting for attribute sets.

Completeness is a diagnostic derived from an immutable ``AttributeSet``. It is
not a construction rule: an incomplete product is still valid and usable.

The report distinguishes resolution state, evidence-level uncertainty and
invalid payloads. Those categories are independent and may overlap.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeValue,
    InvalidAttributeValue,
)
from app.domain.normalization.values import ValueState

__all__ = [
    "AttributeDiagnostics",
    "CompletenessPolicy",
    "CompletenessReport",
    "build_completeness_report",
]

_CONCRETE_STATES = frozenset(
    {ValueState.EXPLICIT, ValueState.EXTRACTED, ValueState.MANUAL}
)
_SELECTABLE_STATES = _CONCRETE_STATES | {ValueState.CONFLICTING}


@dataclass(frozen=True, slots=True)
class CompletenessPolicy:
    """Which attributes are required for a completeness check.

    By default the registry's ``required_for_completeness`` flags apply.
    ``additional_required_keys`` extends them; with
    ``ignore_registry_required=True`` only the additional keys are required.
    """

    additional_required_keys: tuple[AttributeKey, ...] = ()
    ignore_registry_required: bool = False

    def __post_init__(self) -> None:
        try:
            keys = tuple(self.additional_required_keys)
        except TypeError as exc:
            raise TypeError("additional_required_keys must be an iterable") from exc

        for key in keys:
            if not isinstance(key, AttributeKey):
                raise TypeError("additional_required_keys must contain AttributeKey")

        if len(set(keys)) != len(keys):
            raise ValueError("additional_required_keys must be unique")

        if not isinstance(self.ignore_registry_required, bool):
            raise TypeError("ignore_registry_required must be a bool")

        object.__setattr__(
            self,
            "additional_required_keys",
            tuple(sorted(keys, key=lambda key: key.value)),
        )


@dataclass(frozen=True, slots=True)
class AttributeDiagnostics:
    """Independent diagnostic flags for one attribute key."""

    key: AttributeKey
    required: bool
    has_evidence: bool
    state: ValueState
    selected_value: AttributeValue | None
    has_invalid_observations: bool
    has_unknown_evidence: bool
    has_ambiguous_evidence: bool
    has_conflict: bool
    is_multi_valued: bool

    def __post_init__(self) -> None:
        if not isinstance(self.key, AttributeKey):
            raise TypeError("key must be an AttributeKey")

        for name in (
            "required",
            "has_evidence",
            "has_invalid_observations",
            "has_unknown_evidence",
            "has_ambiguous_evidence",
            "has_conflict",
            "is_multi_valued",
        ):
            if not isinstance(getattr(self, name), bool):
                raise TypeError(f"{name} must be a bool")

        try:
            state = ValueState(self.state)
        except ValueError as exc:
            raise ValueError(f"unknown value state: {self.state!r}") from exc
        object.__setattr__(self, "state", state)

        if self.selected_value is not None and not isinstance(
            self.selected_value, AttributeValue
        ):
            raise TypeError("selected_value must be an AttributeValue or None")

        if self.has_conflict != (state is ValueState.CONFLICTING):
            raise ValueError("has_conflict must match a CONFLICTING state")

        if self.selected_value is None:
            if state in _CONCRETE_STATES:
                raise ValueError("a concrete state requires a selected value")
        elif state not in _SELECTABLE_STATES:
            raise ValueError("a selected value requires a selectable state")

        if not self.has_evidence:
            if state is not ValueState.MISSING or self.selected_value is not None:
                raise ValueError("no evidence means MISSING with no value")
            if (
                self.has_invalid_observations
                or self.has_unknown_evidence
                or self.has_ambiguous_evidence
                or self.has_conflict
            ):
                raise ValueError("no evidence cannot carry evidence flags")
        elif state is ValueState.MISSING:
            raise ValueError("MISSING requires no evidence")

    @property
    def is_required_complete(self) -> bool:
        if not self.required:
            return True
        return (
            self.selected_value is not None
            and self.state in _CONCRETE_STATES
            and not self.has_invalid_observations
            and not self.has_unknown_evidence
            and not self.has_ambiguous_evidence
            and not self.has_conflict
        )


@dataclass(frozen=True, slots=True)
class CompletenessReport:
    """Immutable snapshot of attribute completeness.

    Categories are independent: one key may be present, invalid and
    conflicting at the same time.
    """

    required_keys: tuple[AttributeKey, ...]
    diagnostics: tuple[AttributeDiagnostics, ...]
    is_complete: bool

    def __post_init__(self) -> None:
        try:
            required = tuple(self.required_keys)
        except TypeError as exc:
            raise TypeError("required_keys must be an iterable") from exc
        for key in required:
            if not isinstance(key, AttributeKey):
                raise TypeError("required_keys must contain AttributeKey")
        if len(set(required)) != len(required):
            raise ValueError("required_keys must be unique")
        required = tuple(sorted(required, key=lambda key: key.value))
        object.__setattr__(self, "required_keys", required)

        try:
            diagnostics = tuple(self.diagnostics)
        except TypeError as exc:
            raise TypeError("diagnostics must be an iterable") from exc
        for diagnostic in diagnostics:
            if not isinstance(diagnostic, AttributeDiagnostics):
                raise TypeError("diagnostics must contain AttributeDiagnostics")
        keys = [diagnostic.key for diagnostic in diagnostics]
        if len(set(keys)) != len(keys):
            raise ValueError("diagnostics must have unique keys")
        diagnostics = tuple(sorted(diagnostics, key=lambda item: item.key.value))
        object.__setattr__(self, "diagnostics", diagnostics)

        if not set(required) <= set(keys):
            raise ValueError("every required key needs a diagnostic")

        required_set = set(required)
        for diagnostic in diagnostics:
            if diagnostic.required != (diagnostic.key in required_set):
                raise ValueError("diagnostic required flag must match required_keys")

        if not isinstance(self.is_complete, bool):
            raise TypeError("is_complete must be a bool")
        if self.is_complete != all(
            diagnostic.is_required_complete
            for diagnostic in diagnostics
            if diagnostic.required
        ):
            raise ValueError("is_complete does not match the diagnostics")

    @property
    def present_valid(self) -> tuple[AttributeKey, ...]:
        return tuple(
            diagnostic.key
            for diagnostic in self.diagnostics
            if diagnostic.selected_value is not None
        )

    @property
    def missing(self) -> tuple[AttributeKey, ...]:
        return tuple(
            diagnostic.key
            for diagnostic in self.diagnostics
            if diagnostic.required and not diagnostic.has_evidence
        )

    @property
    def invalid(self) -> tuple[AttributeKey, ...]:
        return tuple(
            diagnostic.key
            for diagnostic in self.diagnostics
            if diagnostic.has_invalid_observations
        )

    @property
    def unknown(self) -> tuple[AttributeKey, ...]:
        return tuple(
            diagnostic.key
            for diagnostic in self.diagnostics
            if diagnostic.has_unknown_evidence
        )

    @property
    def ambiguous(self) -> tuple[AttributeKey, ...]:
        return tuple(
            diagnostic.key
            for diagnostic in self.diagnostics
            if diagnostic.has_ambiguous_evidence
        )

    @property
    def conflicting(self) -> tuple[AttributeKey, ...]:
        return tuple(
            diagnostic.key for diagnostic in self.diagnostics if diagnostic.has_conflict
        )

    @property
    def optional_missing(self) -> tuple[AttributeKey, ...]:
        return tuple(
            diagnostic.key
            for diagnostic in self.diagnostics
            if not diagnostic.required and not diagnostic.has_evidence
        )

    @property
    def multi_valued(self) -> tuple[AttributeKey, ...]:
        return tuple(
            diagnostic.key
            for diagnostic in self.diagnostics
            if diagnostic.is_multi_valued
        )


def build_completeness_report(
    attributes: AttributeSet,
    policy: CompletenessPolicy | None = None,
) -> CompletenessReport:
    """Derive a completeness report from an ``AttributeSet``."""
    if not isinstance(attributes, AttributeSet):
        raise TypeError("attributes must be an AttributeSet")
    if policy is None:
        policy = CompletenessPolicy()
    if not isinstance(policy, CompletenessPolicy):
        raise TypeError("policy must be a CompletenessPolicy")

    registry = attributes.registry
    for key in policy.additional_required_keys:
        if registry.get(key) is None:
            raise ValueError(f"required key not registered: {key.value}")

    if policy.ignore_registry_required:
        required = policy.additional_required_keys
    else:
        required = (
            tuple(
                definition.key
                for definition in registry.definitions
                if definition.required_for_completeness
            )
            + policy.additional_required_keys
        )
    required = tuple(sorted(set(required), key=lambda key: key.value))
    required_set = set(required)

    diagnostics: list[AttributeDiagnostics] = []
    for definition in registry.definitions:
        key = definition.key
        resolution = attributes.get(key)

        if resolution is None:
            diagnostics.append(
                AttributeDiagnostics(
                    key=key,
                    required=key in required_set,
                    has_evidence=False,
                    state=ValueState.MISSING,
                    selected_value=None,
                    has_invalid_observations=False,
                    has_unknown_evidence=False,
                    has_ambiguous_evidence=False,
                    has_conflict=False,
                    is_multi_valued=definition.allows_multiple_values,
                )
            )
            continue

        evidence = resolution.evidence
        selected = (
            resolution.value if isinstance(resolution.value, AttributeValue) else None
        )

        diagnostics.append(
            AttributeDiagnostics(
                key=key,
                required=key in required_set,
                has_evidence=bool(evidence),
                state=resolution.state,
                selected_value=selected,
                has_invalid_observations=any(
                    isinstance(item.value, InvalidAttributeValue) for item in evidence
                ),
                has_unknown_evidence=any(
                    item.state is ValueState.UNKNOWN for item in evidence
                ),
                has_ambiguous_evidence=any(
                    item.state is ValueState.AMBIGUOUS for item in evidence
                ),
                has_conflict=resolution.state is ValueState.CONFLICTING,
                is_multi_valued=definition.allows_multiple_values,
            )
        )

    return CompletenessReport(
        required_keys=required,
        diagnostics=tuple(diagnostics),
        is_complete=all(
            diagnostic.is_required_complete
            for diagnostic in diagnostics
            if diagnostic.required
        ),
    )
