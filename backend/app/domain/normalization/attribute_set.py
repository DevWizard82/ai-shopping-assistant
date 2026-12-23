"""Immutable attribute aggregate with deterministic evidence ordering.

``AttributeSet`` is an aggregate, not an evidence payload: it carries an
``AttributeRegistry`` (which contains Python types) and is therefore not itself
accepted by A2.2's deep-immutability guard. ``AttributeValue`` remains the
payload type.

No canonicalization happens here. Units are not converted and text is not
rewritten; the set only validates observations against their definitions.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeMeasure,
    AttributeObservation,
    AttributeScalar,
    AttributeValue,
    CategoricalValue,
    DisplayResolution,
    InvalidAttributeValue,
    OperatingSystem,
    Version,
)
from app.domain.normalization.attributes import (
    AttributeDefinition,
    AttributeRegistry,
    validate_attribute,
)
from app.domain.normalization.identifiers import Gtin, Mpn
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity
from app.domain.normalization.values import (
    CONCRETE_STATES,
    Evidence,
    Provenanced,
    ValueState,
)

__all__ = ["AttributeEntry", "AttributeSet"]

_UNCERTAIN_STATES = frozenset({ValueState.UNKNOWN, ValueState.AMBIGUOUS})
_OBSERVATION_TYPES = (AttributeValue, InvalidAttributeValue)


def _version_sort_key(version: Version | None) -> tuple[int, int, int, int]:
    """Fixed-length key; the first element records presence.

    A variable-length key would compare an ``int`` against ``original`` when an
    OperatingSystem has no version.
    """
    if version is None:
        return (0, -1, -1, -1)
    return (
        1,
        version.major,
        version.minor if version.minor is not None else -1,
        version.patch if version.patch is not None else -1,
    )


def _scalar_sort_key(scalar: AttributeScalar) -> tuple:
    """Explicit, total sort key for the closed AttributeScalar union.

    Every key starts with a type tag so tuples for different types never
    compare incompatible fields. Unknown types raise instead of falling back
    to ``repr`` or object identity.
    """
    if isinstance(scalar, NormalizedText):
        return ("normalized_text", scalar.original, scalar.display, scalar.match_key)
    if isinstance(scalar, Quantity):
        return ("quantity", scalar.unit.value, scalar.amount.as_integer_ratio())
    if isinstance(scalar, AttributeMeasure):
        return (
            "attribute_measure",
            scalar.unit.value,
            scalar.amount.as_integer_ratio(),
        )
    if isinstance(scalar, bool):
        return ("bool", scalar)
    if isinstance(scalar, CategoricalValue):
        return (
            "categorical",
            scalar.vocabulary,
            scalar.canonical,
            scalar.original,
        )
    if isinstance(scalar, DisplayResolution):
        return (
            "display_resolution",
            scalar.short_side_px,
            scalar.long_side_px,
            scalar.original,
        )
    if isinstance(scalar, Gtin):
        return ("gtin", scalar.canonical)
    if isinstance(scalar, Mpn):
        return (
            "mpn",
            scalar.normalized,
            scalar.manufacturer_key or "",
            scalar.original,
        )
    if isinstance(scalar, Version):
        return ("version", *_version_sort_key(scalar))
    if isinstance(scalar, OperatingSystem):
        return (
            "operating_system",
            scalar.family.value,
            *_version_sort_key(scalar.version),
            scalar.original,
        )

    raise TypeError(f"unsupported attribute scalar: {type(scalar).__name__}")


def _payload_sort_key(payload: AttributeObservation | None) -> tuple:
    if payload is None:
        return ("none",)

    if isinstance(payload, InvalidAttributeValue):
        return ("invalid", payload.key.value, payload.raw_text, payload.reason)

    if isinstance(payload, AttributeValue):
        return (
            "valid",
            payload.key.value,
            tuple(_scalar_sort_key(scalar) for scalar in payload.values),
            payload.raw_text,
            payload.is_complete,
        )

    raise TypeError(f"unsupported attribute observation: {type(payload).__name__}")


def _evidence_sort_key(evidence: Evidence[AttributeObservation]) -> tuple:
    source = evidence.source
    span = source.text_span or (-1, -1)
    return (
        source.kind.value,
        source.field,
        str(source.listing_id) if source.listing_id is not None else "",
        span[0],
        span[1],
        evidence.state.value,
        _payload_sort_key(evidence.value),
    )


@dataclass(frozen=True, slots=True)
class AttributeEntry:
    """One attribute key and the provenance of all its observations."""

    key: AttributeKey
    resolution: Provenanced[AttributeObservation]

    def __post_init__(self) -> None:
        if not isinstance(self.key, AttributeKey):
            raise TypeError("key must be an AttributeKey")
        if not isinstance(self.resolution, Provenanced):
            raise TypeError("resolution must be a Provenanced value")

        for evidence in self.resolution.evidence:
            payload = evidence.value
            if not isinstance(payload, _OBSERVATION_TYPES):
                raise TypeError(
                    "evidence payload must be AttributeValue or InvalidAttributeValue"
                )
            if payload.key != self.key:
                raise ValueError("evidence payload key must match the entry key")
            if isinstance(payload, InvalidAttributeValue) and (
                evidence.state not in _UNCERTAIN_STATES
            ):
                raise ValueError(
                    "InvalidAttributeValue evidence must be UNKNOWN or AMBIGUOUS"
                )


@dataclass(frozen=True, slots=True)
class AttributeSet:
    """Registry-validated, deterministically ordered attribute entries.

    ``registry`` participates in equality and hashing: an entry is only
    meaningful relative to the definitions that validated it.
    """

    registry: AttributeRegistry
    entries: tuple[AttributeEntry, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.registry, AttributeRegistry):
            raise TypeError("registry must be an AttributeRegistry")

        try:
            entries = tuple(self.entries)
        except TypeError as exc:
            raise TypeError("entries must be an iterable") from exc

        seen: set[AttributeKey] = set()
        validated: list[AttributeEntry] = []

        for entry in entries:
            if not isinstance(entry, AttributeEntry):
                raise TypeError("entries must contain AttributeEntry records")
            if entry.key in seen:
                raise ValueError(f"duplicate attribute key: {entry.key.value}")
            seen.add(entry.key)

            definition = self.registry.get(entry.key)
            if definition is None:
                raise ValueError(f"attribute key not registered: {entry.key.value}")

            self._validate_observations(entry, definition)

            ordered = tuple(sorted(entry.resolution.evidence, key=_evidence_sort_key))
            validated.append(
                AttributeEntry(
                    key=entry.key,
                    resolution=Provenanced(evidence=ordered),
                )
            )

        object.__setattr__(
            self,
            "entries",
            tuple(sorted(validated, key=lambda entry: entry.key.value)),
        )

    @staticmethod
    def _validate_observations(
        entry: AttributeEntry,
        definition: AttributeDefinition,
    ) -> None:
        for evidence in entry.resolution.evidence:
            payload = evidence.value
            if not isinstance(payload, AttributeValue):
                continue
            if evidence.state not in CONCRETE_STATES:
                # Uncertain candidates are retained but never selected.
                continue

            result = validate_attribute(payload, definition)
            if not result.is_valid:
                raise ValueError(
                    f"invalid attribute value for {entry.key.value}: {result.reason}"
                )

    @classmethod
    def from_observations(
        cls,
        registry: AttributeRegistry,
        observations: Iterable[Evidence[AttributeObservation]],
    ) -> AttributeSet:
        """Group evidence by key, resolve it, and build a validated set."""
        if not isinstance(registry, AttributeRegistry):
            raise TypeError("registry must be an AttributeRegistry")

        try:
            items = tuple(observations)
        except TypeError as exc:
            raise TypeError("observations must be an iterable") from exc

        grouped: dict[AttributeKey, list[Evidence[AttributeObservation]]] = {}
        for item in items:
            if not isinstance(item, Evidence):
                raise TypeError("observations must contain Evidence records")
            payload = item.value
            if not isinstance(payload, _OBSERVATION_TYPES):
                raise TypeError(
                    "evidence payload must be AttributeValue or InvalidAttributeValue"
                )
            grouped.setdefault(payload.key, []).append(item)

        return cls(
            registry=registry,
            entries=tuple(
                AttributeEntry(
                    key=key,
                    resolution=Provenanced(evidence=tuple(group)),
                )
                for key, group in grouped.items()
            ),
        )

    def get(self, key: AttributeKey) -> Provenanced[AttributeObservation] | None:
        if not isinstance(key, AttributeKey):
            raise TypeError("key must be an AttributeKey")

        for entry in self.entries:
            if entry.key == key:
                return entry.resolution
        return None

    def require(self, key: AttributeKey) -> Provenanced[AttributeObservation]:
        resolution = self.get(key)
        if resolution is None:
            raise LookupError(f"attribute not present: {key.value}")
        return resolution

    def keys(self) -> tuple[AttributeKey, ...]:
        return tuple(entry.key for entry in self.entries)

    @property
    def valid_values(self) -> tuple[tuple[AttributeKey, AttributeValue], ...]:
        return tuple(
            (entry.key, entry.resolution.value)
            for entry in self.entries
            if isinstance(entry.resolution.value, AttributeValue)
        )

    @property
    def invalid_observations(
        self,
    ) -> tuple[Evidence[InvalidAttributeValue], ...]:
        return tuple(
            evidence
            for entry in self.entries
            for evidence in entry.resolution.evidence
            if isinstance(evidence.value, InvalidAttributeValue)
        )
