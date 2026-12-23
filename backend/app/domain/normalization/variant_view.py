"""Read-only variant-signature projection of an AttributeSet.

The view groups registered attributes by their existing ``AttributeRole`` and
exposes resolution state and retained evidence. It never compares variants,
decides sufficiency, merges evidence or applies category-specific rules.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeObservation,
    AttributeScalar,
    AttributeValue,
    InvalidAttributeValue,
)
from app.domain.normalization.attributes import AttributeRole
from app.domain.normalization.values import Provenanced, ValueState

__all__ = [
    "VariantAttribute",
    "VariantSignatureView",
    "build_variant_signature_view",
]

_CONCRETE_STATES = frozenset(
    {ValueState.EXPLICIT, ValueState.EXTRACTED, ValueState.MANUAL}
)
_UNRESOLVED_STATES = frozenset(
    {
        ValueState.MISSING,
        ValueState.UNKNOWN,
        ValueState.AMBIGUOUS,
        ValueState.CONFLICTING,
    }
)


@dataclass(frozen=True, slots=True)
class VariantAttribute:
    """One registered attribute as seen by the variant-signature view.

    ``resolution`` is the original immutable Provenanced record, so all
    evidence and its SourceRefs remain available.
    """

    key: AttributeKey
    role: AttributeRole
    resolution: Provenanced[AttributeObservation] | None
    value: AttributeValue | None = field(init=False)
    state: ValueState = field(init=False)
    has_invalid_observations: bool = field(init=False)
    has_unknown_evidence: bool = field(init=False)
    has_ambiguous_evidence: bool = field(init=False)
    has_conflict: bool = field(init=False)
    evidence_count: int = field(init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.key, AttributeKey):
            raise TypeError("key must be an AttributeKey")

        try:
            role = AttributeRole(self.role)
        except ValueError as exc:
            raise ValueError(f"unknown attribute role: {self.role!r}") from exc
        object.__setattr__(self, "role", role)

        if self.resolution is None:
            object.__setattr__(self, "value", None)
            object.__setattr__(self, "state", ValueState.MISSING)
            object.__setattr__(self, "has_invalid_observations", False)
            object.__setattr__(self, "has_unknown_evidence", False)
            object.__setattr__(self, "has_ambiguous_evidence", False)
            object.__setattr__(self, "has_conflict", False)
            object.__setattr__(self, "evidence_count", 0)
            return

        if not isinstance(self.resolution, Provenanced):
            raise TypeError("resolution must be a Provenanced value or None")

        evidence = self.resolution.evidence
        state = self.resolution.state
        value = (
            self.resolution.value
            if isinstance(self.resolution.value, AttributeValue)
            else None
        )

        object.__setattr__(self, "value", value)
        object.__setattr__(self, "state", state)
        object.__setattr__(
            self,
            "has_invalid_observations",
            any(isinstance(item.value, InvalidAttributeValue) for item in evidence),
        )
        object.__setattr__(
            self,
            "has_unknown_evidence",
            any(item.state is ValueState.UNKNOWN for item in evidence),
        )
        object.__setattr__(
            self,
            "has_ambiguous_evidence",
            any(item.state is ValueState.AMBIGUOUS for item in evidence),
        )
        object.__setattr__(self, "has_conflict", state is ValueState.CONFLICTING)
        object.__setattr__(self, "evidence_count", len(evidence))

    @property
    def is_resolved(self) -> bool:
        return self.value is not None and self.state in _CONCRETE_STATES


@dataclass(frozen=True, slots=True)
class VariantSignatureView:
    """Role-grouped attributes for inspection by a later matching stage."""

    category: str
    identity: tuple[VariantAttribute, ...]
    variant_defining: tuple[VariantAttribute, ...]
    descriptive: tuple[VariantAttribute, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.category, str) or not self.category.strip():
            raise ValueError("category must be a non-empty string")

        seen: set[AttributeKey] = set()
        for group_name, expected_role in (
            ("identity", AttributeRole.IDENTITY),
            ("variant_defining", AttributeRole.VARIANT_DEFINING),
            ("descriptive", AttributeRole.DESCRIPTIVE),
        ):
            try:
                group = tuple(getattr(self, group_name))
            except TypeError as exc:
                raise TypeError(f"{group_name} must be an iterable") from exc

            for item in group:
                if not isinstance(item, VariantAttribute):
                    raise TypeError(
                        f"{group_name} must contain VariantAttribute records"
                    )
                if item.role is not expected_role:
                    raise ValueError(
                        f"{group_name} contains {item.key.value} with role "
                        f"{item.role.value}"
                    )
                if item.key in seen:
                    raise ValueError(f"duplicate attribute key: {item.key.value}")
                seen.add(item.key)

            object.__setattr__(
                self,
                group_name,
                tuple(sorted(group, key=lambda record: record.key.value)),
            )

    def keys(self) -> tuple[AttributeKey, ...]:
        return tuple(
            record.key
            for group in (
                self.identity,
                self.variant_defining,
                self.descriptive,
            )
            for record in group
        )

    def get(self, key: AttributeKey) -> VariantAttribute | None:
        if not isinstance(key, AttributeKey):
            raise TypeError("key must be an AttributeKey")

        for group in (self.identity, self.variant_defining, self.descriptive):
            for record in group:
                if record.key == key:
                    return record
        return None

    @property
    def resolved_components(
        self,
    ) -> tuple[tuple[AttributeKey, tuple[AttributeScalar, ...]], ...]:
        """Resolved identity and variant-defining values, in key order."""
        return tuple(
            (record.key, record.value.values)
            for record in self.identity + self.variant_defining
            if record.is_resolved and record.value is not None
        )

    @property
    def unresolved_variant_defining(self) -> tuple[AttributeKey, ...]:
        return tuple(
            record.key
            for record in self.variant_defining
            if record.state in _UNRESOLVED_STATES or record.value is None
        )

    @property
    def conflicting_variant_defining(self) -> tuple[AttributeKey, ...]:
        return tuple(
            record.key for record in self.variant_defining if record.has_conflict
        )


def build_variant_signature_view(attributes: AttributeSet) -> VariantSignatureView:
    """Project an AttributeSet by role without modifying it."""
    if not isinstance(attributes, AttributeSet):
        raise TypeError("attributes must be an AttributeSet")

    groups: dict[AttributeRole, list[VariantAttribute]] = {
        role: [] for role in AttributeRole
    }

    for definition in attributes.registry.definitions:
        groups[definition.role].append(
            VariantAttribute(
                key=definition.key,
                role=definition.role,
                resolution=attributes.get(definition.key),
            )
        )

    return VariantSignatureView(
        category=attributes.registry.category,
        identity=tuple(groups[AttributeRole.IDENTITY]),
        variant_defining=tuple(groups[AttributeRole.VARIANT_DEFINING]),
        descriptive=tuple(groups[AttributeRole.DESCRIPTIVE]),
    )
