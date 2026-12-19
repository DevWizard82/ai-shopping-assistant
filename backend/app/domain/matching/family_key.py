"""Diagnostic family fingerprints built from IDENTITY attributes.

A FamilyKey is never a persisted identity or primary key. GTIN and MPN are
deliberately excluded; they remain separate matching signals.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeMeasure,
    AttributeUnit,
    AttributeValue,
    CategoricalValue,
    DisplayResolution,
    OperatingSystem,
    Version,
)
from app.domain.normalization.attributes import AttributeRegistry, AttributeRole
from app.domain.normalization.identifiers import Gtin, Mpn
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit
from app.domain.normalization.values import ValueState

__all__ = [
    "FamilyKey",
    "FamilyKeyComparison",
    "FamilyKeyRelation",
    "build_family_key",
    "compare_family_keys",
    "same_resolved_components",
]

_CONCRETE_STATES = frozenset(
    {ValueState.EXPLICIT, ValueState.EXTRACTED, ValueState.MANUAL}
)


class FamilyKeyRelation(StrEnum):
    IDENTICAL = "identical"
    SUPPORTING = "supporting"
    INCOMPARABLE = "incomparable"
    NO_SHARED_COMPONENTS = "no_shared_components"
    CONTRADICTORY = "contradictory"


def _family_token(scalar, definition) -> str | None:
    if isinstance(scalar, NormalizedText):
        return f"text:{scalar.match_key}" if scalar.match_key else None

    if isinstance(scalar, CategoricalValue):
        return f"categorical:{scalar.vocabulary}:{scalar.canonical}"

    if isinstance(scalar, Quantity):
        canonical = definition.canonical_unit
        if not isinstance(canonical, Unit):
            return None
        try:
            amount = scalar.to(canonical).quantity.amount
        except ValueError:
            return None
        return f"quantity:{canonical.value}:{amount}"

    if isinstance(scalar, AttributeMeasure):
        canonical = definition.canonical_unit
        if not isinstance(canonical, AttributeUnit):
            return None
        try:
            amount = scalar.to(canonical).amount
        except ValueError:
            return None
        return f"measure:{canonical.value}:{amount}"

    if isinstance(scalar, bool):
        return f"boolean:{str(scalar).lower()}"

    if isinstance(scalar, DisplayResolution):
        return f"resolution:{scalar.short_side_px}x{scalar.long_side_px}"

    if isinstance(scalar, Version):
        return f"version:{scalar}"

    if isinstance(scalar, OperatingSystem):
        version = str(scalar.version) if scalar.version is not None else ""
        return f"os:{scalar.family.value}:{version}"

    return None


@dataclass(frozen=True, slots=True)
class FamilyKey:
    """Identity-attribute fingerprint for one candidate.

    ``registry`` participates in equality and hashing: a component is only
    meaningful together with its definitions. ``components`` values are sorted
    canonical token tuples, never delimiter-joined strings.
    """

    category: str
    components: tuple[tuple[str, tuple[str, ...]], ...]
    registry: AttributeRegistry
    unresolved: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.category, str) or not self.category.strip():
            raise ValueError("category must be a non-empty string")
        if not isinstance(self.registry, AttributeRegistry):
            raise TypeError("registry must be an AttributeRegistry")
        if self.registry.category != self.category:
            raise ValueError("category must match the registry category")

        try:
            components = tuple(tuple(item) for item in self.components)
        except TypeError as exc:
            raise TypeError("components must be an iterable of pairs") from exc

        seen: set[str] = set()
        normalized: list[tuple[str, tuple[str, ...]]] = []
        for item in components:
            if len(item) != 2:
                raise ValueError("each component must be a (key, tokens) pair")
            key, tokens = item
            if not isinstance(key, str) or not key.strip():
                raise TypeError("component keys must be non-empty strings")
            if key in seen:
                raise ValueError(f"duplicate component key: {key}")
            seen.add(key)

            try:
                tokens = tuple(tokens)
            except TypeError as exc:
                raise TypeError("component tokens must be iterable") from exc
            for token in tokens:
                if not isinstance(token, str) or not token:
                    raise TypeError("component tokens must be non-empty strings")
            if not tokens:
                raise ValueError(f"component {key} has no tokens")

            normalized.append((key, tuple(sorted(set(tokens)))))

        try:
            unresolved = tuple(self.unresolved)
        except TypeError as exc:
            raise TypeError("unresolved must be iterable") from exc
        for key in unresolved:
            if not isinstance(key, str) or not key:
                raise TypeError("unresolved entries must be non-empty strings")
        unresolved = tuple(sorted(set(unresolved)))
        if set(unresolved) & seen:
            raise ValueError("a key cannot be both resolved and unresolved")

        object.__setattr__(
            self,
            "components",
            tuple(sorted(normalized, key=lambda item: item[0])),
        )
        object.__setattr__(self, "unresolved", unresolved)

    @property
    def is_complete(self) -> bool:
        return bool(self.components) and not self.unresolved

    def __str__(self) -> str:
        parts = [f"{key}=[{','.join(tokens)}]" for key, tokens in self.components]
        if self.unresolved:
            parts.append(f"unresolved=[{','.join(self.unresolved)}]")
        return f"{self.category}:" + "|".join(parts)


def build_family_key(attributes: AttributeSet) -> FamilyKey:
    """Build a diagnostic fingerprint from one set's IDENTITY attributes."""
    if not isinstance(attributes, AttributeSet):
        raise TypeError("attributes must be an AttributeSet")

    registry = attributes.registry
    components: list[tuple[str, tuple[str, ...]]] = []
    unresolved: list[str] = []

    for definition in registry.definitions:
        if definition.role is not AttributeRole.IDENTITY:
            continue

        key = definition.key
        if any(
            issubclass(scalar_type, (Gtin, Mpn))
            for scalar_type in definition.allowed_scalar_types
        ):
            # Identifier-like identity attributes never enter the fingerprint.
            unresolved.append(key.value)
            continue

        resolution = attributes.get(key)
        if (
            resolution is None
            or resolution.state not in _CONCRETE_STATES
            or not isinstance(resolution.value, AttributeValue)
        ):
            unresolved.append(key.value)
            continue

        tokens: list[str] = []
        for scalar in resolution.value.values:
            token = _family_token(scalar, definition)
            if token is None:
                tokens = []
                break
            tokens.append(token)

        if not tokens:
            unresolved.append(key.value)
            continue

        components.append((key.value, tuple(tokens)))

    return FamilyKey(
        category=registry.category,
        components=tuple(components),
        registry=registry,
        unresolved=tuple(unresolved),
    )


@dataclass(frozen=True, slots=True)
class FamilyKeyComparison:
    """Compatibility-aware comparison of two fingerprints."""

    relation: FamilyKeyRelation
    shared_keys: tuple[str, ...]
    comparable_keys: tuple[str, ...]
    incomparable_keys: tuple[str, ...]
    left_only_keys: tuple[str, ...]
    right_only_keys: tuple[str, ...]

    def __post_init__(self) -> None:
        relation = FamilyKeyRelation(self.relation)
        object.__setattr__(self, "relation", relation)

        for name in (
            "shared_keys",
            "comparable_keys",
            "incomparable_keys",
            "left_only_keys",
            "right_only_keys",
        ):
            try:
                items = tuple(getattr(self, name))
            except TypeError as exc:
                raise TypeError(f"{name} must be iterable") from exc
            for item in items:
                if not isinstance(item, str) or not item:
                    raise TypeError(f"{name} must contain non-empty strings")
            object.__setattr__(self, name, tuple(sorted(set(items))))

        if set(self.comparable_keys) | set(self.incomparable_keys) != set(
            self.shared_keys
        ):
            raise ValueError("shared keys must be classified as comparable or not")
        if set(self.comparable_keys) & set(self.incomparable_keys):
            raise ValueError("a shared key cannot be both comparable and incomparable")


def compare_family_keys(left: FamilyKey, right: FamilyKey) -> FamilyKeyComparison:
    """Compare fingerprints using both registries for definition compatibility."""
    if not isinstance(left, FamilyKey) or not isinstance(right, FamilyKey):
        raise TypeError("compare_family_keys requires FamilyKey values")
    if left.category != right.category:
        raise ValueError("family keys from different categories are not comparable")

    left_map = dict(left.components)
    right_map = dict(right.components)
    shared = tuple(sorted(set(left_map) & set(right_map)))

    comparable: list[str] = []
    incomparable: list[str] = []
    for key in shared:
        attribute_key = AttributeKey(key)
        left_definition = left.registry.get(attribute_key)
        right_definition = right.registry.get(attribute_key)
        if (
            left_definition is not None
            and right_definition is not None
            and left_definition == right_definition
        ):
            comparable.append(key)
        else:
            incomparable.append(key)

    if any(left_map[key] != right_map[key] for key in comparable):
        relation = FamilyKeyRelation.CONTRADICTORY
    elif not shared:
        relation = FamilyKeyRelation.NO_SHARED_COMPONENTS
    elif not comparable:
        relation = FamilyKeyRelation.INCOMPARABLE
    elif (
        left_map == right_map
        and left.is_complete
        and right.is_complete
        and not incomparable
    ):
        relation = FamilyKeyRelation.IDENTICAL
    else:
        relation = FamilyKeyRelation.SUPPORTING

    return FamilyKeyComparison(
        relation=relation,
        shared_keys=shared,
        comparable_keys=tuple(comparable),
        incomparable_keys=tuple(incomparable),
        left_only_keys=tuple(set(left_map) - set(right_map)),
        right_only_keys=tuple(set(right_map) - set(left_map)),
    )


def same_resolved_components(left: FamilyKey, right: FamilyKey) -> bool:
    return compare_family_keys(left, right).relation in {
        FamilyKeyRelation.IDENTICAL,
        FamilyKeyRelation.SUPPORTING,
    }
