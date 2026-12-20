"""Diagnostic variant fingerprint built from VARIANT_DEFINING attributes.

``VariantKey`` is a read model, not an identifier registry: it stores no GTIN,
MPN, ASIN, retailer SKU or listing data, and it never decides variant identity.
Its embedded ``FamilyKey`` supplies family scope and registry identity.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.matching.family_key import FamilyKey, build_family_key
from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import (
    AttributeDimensionMismatchError,
    AttributeKey,
    AttributeMeasure,
    AttributeUnit,
    AttributeValue,
    CategoricalValue,
    DisplayResolution,
    InexactAttributeMeasurementError,
    OperatingSystem,
    Version,
)
from app.domain.normalization.attributes import AttributeRegistry, AttributeRole
from app.domain.normalization.identifiers import Gtin, Mpn
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import (
    DimensionMismatchError,
    InexactConversionError,
    Quantity,
    Unit,
)
from app.domain.normalization.values import ValueState

__all__ = ["VariantKey", "build_variant_key"]

_CONCRETE_STATES = frozenset(
    {ValueState.EXPLICIT, ValueState.EXTRACTED, ValueState.MANUAL}
)


def _variant_token(scalar, definition) -> str | None:
    """Canonical token for one variant-defining scalar.

    Mirrors the canonical projection used by matching fingerprints while
    delegating all text, unit and measurement normalization to A2.2-A2.4.
    Identifier scalars return ``None``: identifiers never enter VariantKey.
    """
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
        except (DimensionMismatchError, InexactConversionError):
            return None
        return f"quantity:{canonical.value}:{amount}"

    if isinstance(scalar, AttributeMeasure):
        canonical = definition.canonical_unit
        if not isinstance(canonical, AttributeUnit):
            return None
        try:
            amount = scalar.to(canonical).amount
        except (
            AttributeDimensionMismatchError,
            InexactAttributeMeasurementError,
        ):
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


def _is_identifier_definition(definition) -> bool:
    return any(
        issubclass(scalar_type, (Gtin, Mpn))
        for scalar_type in definition.allowed_scalar_types
    )


@dataclass(frozen=True, slots=True)
class VariantKey:
    """Immutable, family-scoped fingerprint of a variant configuration.

    ``components`` and ``unresolved`` use domain ``AttributeKey`` values and
    are deduplicated and sorted. ``is_complete`` is structural only; it makes
    no claim about identity sufficiency.
    """

    family: FamilyKey
    components: tuple[tuple[AttributeKey, tuple[str, ...]], ...]
    unresolved: tuple[AttributeKey, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.family, FamilyKey):
            raise TypeError("family must be a FamilyKey")

        expected = {
            definition.key
            for definition in self.family.registry.definitions
            if definition.role is AttributeRole.VARIANT_DEFINING
        }

        try:
            components = tuple(tuple(item) for item in self.components)
        except TypeError as exc:
            raise TypeError("components must be an iterable of pairs") from exc

        seen: set[AttributeKey] = set()
        normalized: list[tuple[AttributeKey, tuple[str, ...]]] = []
        for item in components:
            if len(item) != 2:
                raise ValueError("each component must be a (key, tokens) pair")
            key, tokens = item
            if not isinstance(key, AttributeKey):
                raise TypeError("component keys must be AttributeKey values")
            if key not in expected:
                raise ValueError(f"component key is not VARIANT_DEFINING: {key.value}")
            if key in seen:
                raise ValueError(f"duplicate component key: {key.value}")
            seen.add(key)

            try:
                tokens = tuple(tokens)
            except TypeError as exc:
                raise TypeError("component tokens must be iterable") from exc
            for token in tokens:
                if not isinstance(token, str) or not token:
                    raise TypeError("component tokens must be non-empty strings")
            if not tokens:
                raise ValueError(f"component {key.value} has no tokens")

            normalized.append((key, tuple(sorted(set(tokens)))))

        try:
            unresolved = tuple(self.unresolved)
        except TypeError as exc:
            raise TypeError("unresolved must be iterable") from exc
        for key in unresolved:
            if not isinstance(key, AttributeKey):
                raise TypeError("unresolved entries must be AttributeKey values")
            if key not in expected:
                raise ValueError(f"unresolved key is not VARIANT_DEFINING: {key.value}")

        unresolved = tuple(sorted(set(unresolved), key=lambda key: key.value))
        if set(unresolved) & seen:
            raise ValueError("a key cannot be both resolved and unresolved")

        object.__setattr__(
            self,
            "components",
            tuple(sorted(normalized, key=lambda item: item[0].value)),
        )
        object.__setattr__(self, "unresolved", unresolved)

    @property
    def registry(self) -> AttributeRegistry:
        return self.family.registry

    @property
    def expected_keys(self) -> tuple[AttributeKey, ...]:
        return tuple(
            definition.key
            for definition in self.registry.definitions
            if definition.role is AttributeRole.VARIANT_DEFINING
        )

    @property
    def is_complete(self) -> bool:
        resolved = {key for key, _ in self.components}
        return set(self.expected_keys) <= resolved and not self.unresolved


def build_variant_key(
    attributes: AttributeSet,
    family_key: FamilyKey,
) -> VariantKey:
    """Project one candidate's variant-defining attributes into a VariantKey.

    The supplied family key must be the one built from these attributes; a stale
    or swapped key is rejected before any component is produced.
    """
    if not isinstance(attributes, AttributeSet):
        raise TypeError("attributes must be an AttributeSet")
    if not isinstance(family_key, FamilyKey):
        raise TypeError("family_key must be a FamilyKey")

    if family_key != build_family_key(attributes):
        raise ValueError("family_key does not correspond to the attributes")

    components: list[tuple[AttributeKey, tuple[str, ...]]] = []
    unresolved: list[AttributeKey] = []

    for definition in attributes.registry.definitions:
        if definition.role is not AttributeRole.VARIANT_DEFINING:
            continue

        key = definition.key
        if _is_identifier_definition(definition):
            unresolved.append(key)
            continue

        resolution = attributes.get(key)
        if (
            resolution is None
            or resolution.state not in _CONCRETE_STATES
            or not isinstance(resolution.value, AttributeValue)
        ):
            unresolved.append(key)
            continue

        tokens: list[str] = []
        for scalar in resolution.value.values:
            token = _variant_token(scalar, definition)
            if token is None:
                tokens = []
                break
            tokens.append(token)

        if not tokens:
            unresolved.append(key)
            continue

        components.append((key, tuple(tokens)))

    return VariantKey(
        family=family_key,
        components=tuple(components),
        unresolved=tuple(unresolved),
    )
