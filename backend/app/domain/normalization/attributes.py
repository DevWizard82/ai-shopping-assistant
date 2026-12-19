"""Attribute definitions, immutable registries and pure validation.

The generic engine is category-agnostic: it knows value kinds and scalar types,
but never a category name. Category registries are separate immutable objects
(for example ``smartphone.SMARTPHONE_REGISTRY``).

Definitions are registry entries, not evidence values. They may hold Python
types and vocabularies; ``AttributeValue`` remains the only payload carried by
``Evidence``.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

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
from app.domain.normalization.identifiers import Gtin, Mpn
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import (
    DimensionMismatchError,
    InexactConversionError,
    Quantity,
    Unit,
)

__all__ = [
    "AttributeDefinition",
    "AttributeRegistry",
    "AttributeRole",
    "AttributeValidation",
    "AttributeValueKind",
    "Vocabulary",
    "validate_attribute",
]


class AttributeRole(StrEnum):
    """How an attribute participates in product identity."""

    IDENTITY = "identity"
    VARIANT_DEFINING = "variant_defining"
    DESCRIPTIVE = "descriptive"


class AttributeValueKind(StrEnum):
    """The shape of values an attribute accepts.

    ``MEASUREMENT`` covers both A2.3 ``Quantity`` (convertible DATA/LENGTH) and
    A2.4 ``AttributeMeasure`` (mass, frequency, charge, power).
    """

    TEXT = "text"
    MEASUREMENT = "measurement"
    BOOLEAN = "boolean"
    CATEGORICAL = "categorical"
    STRUCTURED = "structured"
    IDENTIFIER = "identifier"


def _require_str(value: object, name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string, got {type(value).__name__}")
    return value


def _require_non_empty_str(value: object, name: str) -> str:
    text = _require_str(value, name)
    if not text.strip():
        raise ValueError(f"{name} must not be empty")
    return text


def _require_int(value: object, name: str, *, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an int, got {type(value).__name__}")
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}")
    return value


def _coerce_enum(enum_type, value: object, name: str):
    try:
        return enum_type(value)
    except ValueError as exc:
        raise ValueError(f"unknown {name}: {value!r}") from exc


def _optional_decimal(value: object, name: str) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, (bool, float)):
        raise TypeError(f"{name} must be a Decimal, not {type(value).__name__}")
    if not isinstance(value, Decimal):
        raise TypeError(f"{name} must be a Decimal, got {type(value).__name__}")
    if not value.is_finite():
        raise ValueError(f"{name} must be finite, got {value!r}")
    return value


_KIND_SCALAR_TYPES: dict[AttributeValueKind, tuple[type, ...]] = {
    AttributeValueKind.TEXT: (NormalizedText,),
    AttributeValueKind.MEASUREMENT: (Quantity, AttributeMeasure),
    AttributeValueKind.BOOLEAN: (bool,),
    AttributeValueKind.CATEGORICAL: (CategoricalValue,),
    AttributeValueKind.STRUCTURED: (DisplayResolution, Version, OperatingSystem),
    AttributeValueKind.IDENTIFIER: (Gtin, Mpn),
}


@dataclass(frozen=True, slots=True)
class Vocabulary:
    """An immutable controlled vocabulary.

    A closed vocabulary requires terms. An open vocabulary records the name
    only: membership is deliberately deferred until real data is reviewed.
    Aliases are explicit pairs; nothing is mapped implicitly.
    """

    name: str
    terms: tuple[str, ...] = ()
    aliases: tuple[tuple[str, str], ...] = ()
    is_open: bool = False

    def __post_init__(self) -> None:
        name = _require_non_empty_str(self.name, "name")

        try:
            terms = tuple(self.terms)
        except TypeError as exc:
            raise TypeError("terms must be an iterable") from exc
        for term in terms:
            _require_non_empty_str(term, "term")
            if term != term.casefold():
                raise ValueError("vocabulary terms must be lowercase")
        if len(set(terms)) != len(terms):
            raise ValueError("vocabulary terms must be unique")
        if not terms and not self.is_open:
            raise ValueError("a closed vocabulary requires at least one term")

        try:
            aliases = tuple(tuple(pair) for pair in self.aliases)
        except TypeError as exc:
            raise TypeError("aliases must be an iterable of pairs") from exc
        for pair in aliases:
            if len(pair) != 2:
                raise ValueError("each alias must be an (alias, term) pair")
            alias, canonical = pair
            _require_non_empty_str(alias, "alias")
            _require_non_empty_str(canonical, "alias target")
            if alias != alias.casefold():
                raise ValueError("aliases must be lowercase")
            if canonical not in terms:
                raise ValueError(f"alias target {canonical!r} is not a term")
        if len({alias for alias, _ in aliases}) != len(aliases):
            raise ValueError("alias names must be unique")

        if not isinstance(self.is_open, bool):
            raise TypeError("is_open must be a bool")

        object.__setattr__(self, "name", name)
        object.__setattr__(self, "terms", tuple(sorted(terms)))
        object.__setattr__(self, "aliases", tuple(sorted(aliases)))

    def resolve(self, token: str) -> str | None:
        """Return a canonical term for ``token``, or ``None`` if not resolvable."""
        normalized = _require_non_empty_str(token, "token").strip().casefold()

        if normalized in self.terms:
            return normalized
        for alias, canonical in self.aliases:
            if alias.casefold() == normalized:
                return canonical

        return normalized if self.is_open else None


@dataclass(frozen=True, slots=True)
class AttributeDefinition:
    """Declarative constraints for one attribute key.

    ``allowed_scalar_types`` must match the declared ``kind``. ``allowed_units``
    is only meaningful for measurements, where ``canonical_unit`` must be one of
    them. ``vocabulary`` is required for categorical attributes and forbidden
    elsewhere. Numeric bounds, when present, are expressed in the canonical unit
    and only apply to measurements.
    """

    key: AttributeKey
    kind: AttributeValueKind
    role: AttributeRole
    allowed_scalar_types: tuple[type, ...]
    allowed_units: tuple[Unit | AttributeUnit, ...] = ()
    canonical_unit: Unit | AttributeUnit | None = None
    vocabulary: Vocabulary | None = None
    min_values: int = 1
    max_values: int = 1
    required_for_completeness: bool = False
    numeric_minimum: Decimal | None = None
    numeric_maximum: Decimal | None = None
    minimum_inclusive: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.key, AttributeKey):
            raise TypeError("key must be an AttributeKey")

        kind = _coerce_enum(AttributeValueKind, self.kind, "attribute value kind")
        role = _coerce_enum(AttributeRole, self.role, "attribute role")
        object.__setattr__(self, "kind", kind)
        object.__setattr__(self, "role", role)

        try:
            scalar_types = tuple(self.allowed_scalar_types)
        except TypeError as exc:
            raise TypeError("allowed_scalar_types must be an iterable") from exc
        if not scalar_types:
            raise ValueError("allowed_scalar_types must not be empty")
        for scalar_type in scalar_types:
            if not isinstance(scalar_type, type):
                raise TypeError("allowed_scalar_types must contain types")
            if scalar_type not in _KIND_SCALAR_TYPES[kind]:
                raise ValueError(
                    f"{scalar_type.__name__} is not valid for kind {kind.value}"
                )
        if len(set(scalar_types)) != len(scalar_types):
            raise ValueError("allowed_scalar_types must be unique")
        object.__setattr__(self, "allowed_scalar_types", scalar_types)

        min_values = _require_int(self.min_values, "min_values", minimum=1)
        max_values = _require_int(self.max_values, "max_values", minimum=1)
        if max_values < min_values:
            raise ValueError("max_values must be >= min_values")
        object.__setattr__(self, "min_values", min_values)
        object.__setattr__(self, "max_values", max_values)

        if not isinstance(self.required_for_completeness, bool):
            raise TypeError("required_for_completeness must be a bool")

        self._validate_units()
        self._validate_vocabulary()
        self._validate_numeric_bounds()

    def _validate_units(self) -> None:
        try:
            units = tuple(self.allowed_units)
        except TypeError as exc:
            raise TypeError("allowed_units must be an iterable") from exc
        for unit in units:
            if not isinstance(unit, (Unit, AttributeUnit)):
                raise TypeError("allowed_units must contain Unit or AttributeUnit")
        object.__setattr__(self, "allowed_units", units)

        canonical = self.canonical_unit
        if canonical is not None and not isinstance(canonical, (Unit, AttributeUnit)):
            raise TypeError("canonical_unit must be a Unit or AttributeUnit")

        if self.kind is not AttributeValueKind.MEASUREMENT:
            if units:
                raise ValueError("allowed_units is only valid for measurements")
            if canonical is not None:
                raise ValueError("canonical_unit is only valid for measurements")
            return

        if not units:
            raise ValueError("measurement attributes require allowed_units")
        if canonical is None:
            raise ValueError("measurement attributes require canonical_unit")
        if not any(unit is canonical for unit in units):
            raise ValueError("canonical_unit must be one of allowed_units")

        all_quantity = all(isinstance(unit, Unit) for unit in units)
        all_attribute = all(isinstance(unit, AttributeUnit) for unit in units)
        if not (all_quantity or all_attribute):
            raise ValueError("allowed_units must not mix Unit and AttributeUnit")

    def _validate_vocabulary(self) -> None:
        if self.kind is AttributeValueKind.CATEGORICAL:
            if not isinstance(self.vocabulary, Vocabulary):
                raise ValueError("categorical attributes require a Vocabulary")
            return

        if self.vocabulary is not None:
            raise ValueError("vocabulary is only valid for categorical attributes")

    def _validate_numeric_bounds(self) -> None:
        minimum = _optional_decimal(self.numeric_minimum, "numeric_minimum")
        maximum = _optional_decimal(self.numeric_maximum, "numeric_maximum")

        if self.kind is not AttributeValueKind.MEASUREMENT and (
            minimum is not None or maximum is not None
        ):
            raise ValueError("numeric bounds are only valid for measurements")

        if not isinstance(self.minimum_inclusive, bool):
            raise TypeError("minimum_inclusive must be a bool")

        if minimum is not None and maximum is not None:
            if minimum > maximum:
                raise ValueError("numeric_minimum must be <= numeric_maximum")
            if minimum == maximum and not self.minimum_inclusive:
                raise ValueError("an exclusive empty numeric range is invalid")

        object.__setattr__(self, "numeric_minimum", minimum)
        object.__setattr__(self, "numeric_maximum", maximum)

    @property
    def allows_multiple_values(self) -> bool:
        return self.max_values > 1


@dataclass(frozen=True, slots=True)
class AttributeRegistry:
    """An immutable set of definitions for one category."""

    category: str
    definitions: tuple[AttributeDefinition, ...]

    def __post_init__(self) -> None:
        category = _require_non_empty_str(self.category, "category")
        object.__setattr__(self, "category", category)

        try:
            definitions = tuple(self.definitions)
        except TypeError as exc:
            raise TypeError("definitions must be an iterable") from exc

        for definition in definitions:
            if not isinstance(definition, AttributeDefinition):
                raise TypeError("definitions must contain AttributeDefinition")

        keys = [definition.key for definition in definitions]
        if len(set(keys)) != len(keys):
            raise ValueError("duplicate attribute key in registry")

        object.__setattr__(
            self,
            "definitions",
            tuple(sorted(definitions, key=lambda definition: definition.key.value)),
        )

    def get(self, key: AttributeKey) -> AttributeDefinition | None:
        if not isinstance(key, AttributeKey):
            raise TypeError("key must be an AttributeKey")

        for definition in self.definitions:
            if definition.key == key:
                return definition
        return None

    def require(self, key: AttributeKey) -> AttributeDefinition:
        definition = self.get(key)
        if definition is None:
            raise LookupError(f"attribute key not registered: {key.value}")
        return definition

    def keys(self) -> tuple[AttributeKey, ...]:
        return tuple(definition.key for definition in self.definitions)


@dataclass(frozen=True, slots=True)
class AttributeValidation:
    """Result of validating one value against one definition."""

    is_valid: bool
    reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.is_valid, bool):
            raise TypeError("is_valid must be a bool")
        if self.is_valid:
            if self.reason is not None:
                raise ValueError("a valid result must not carry a reason")
        else:
            if self.reason is None:
                raise ValueError("an invalid result must carry a reason")
            _require_non_empty_str(self.reason, "reason")

    def __bool__(self) -> bool:
        return self.is_valid


def _invalid(reason: str) -> AttributeValidation:
    return AttributeValidation(is_valid=False, reason=reason)


def validate_attribute(
    value: AttributeValue,
    definition: AttributeDefinition,
) -> AttributeValidation:
    """Check a value against its definition.

    Returns an invalid result for bad external data. Raises ``TypeError`` only
    when the caller passes the wrong Python types.
    """
    if not isinstance(value, AttributeValue):
        raise TypeError("value must be an AttributeValue")
    if not isinstance(definition, AttributeDefinition):
        raise TypeError("definition must be an AttributeDefinition")

    if value.key != definition.key:
        return _invalid("key_mismatch")

    count = len(value.values)
    if count < definition.min_values or count > definition.max_values:
        return _invalid(
            f"cardinality:{count} not in "
            f"[{definition.min_values},{definition.max_values}]"
        )

    for scalar in value.values:
        if not any(
            isinstance(scalar, scalar_type)
            for scalar_type in definition.allowed_scalar_types
        ):
            return _invalid(f"scalar_type:{type(scalar).__name__}")

        if isinstance(scalar, CategoricalValue):
            invalid_reason = _validate_vocabulary_value(scalar, definition)
            if invalid_reason is not None:
                return _invalid(invalid_reason)

        if isinstance(scalar, (Quantity, AttributeMeasure)):
            invalid_reason = _validate_measurement(scalar, definition)
            if invalid_reason is not None:
                return _invalid(invalid_reason)

    return AttributeValidation(is_valid=True)


def _validate_vocabulary_value(
    value: CategoricalValue,
    definition: AttributeDefinition,
) -> str | None:
    vocabulary = definition.vocabulary
    if vocabulary is None:
        return "vocabulary:missing definition"

    if value.vocabulary != vocabulary.name:
        return f"vocabulary_name:{value.vocabulary}"

    if not vocabulary.is_open and value.canonical not in vocabulary.terms:
        return f"vocabulary_term:{value.canonical}"

    return None


def _validate_measurement(
    value: Quantity | AttributeMeasure,
    definition: AttributeDefinition,
) -> str | None:
    canonical = definition.canonical_unit
    if canonical is None:
        return "unit:missing canonical unit"

    if isinstance(value, Quantity):
        if not any(
            isinstance(unit, Unit) and unit is value.unit
            for unit in definition.allowed_units
        ):
            return f"unit_not_allowed:{value.unit.value}"
        if not isinstance(canonical, Unit):
            return "unit:canonical family mismatch"
        try:
            amount = value.to(canonical).quantity.amount
        except (DimensionMismatchError, InexactConversionError):
            return "unit:not convertible to canonical"
    else:
        if not any(
            isinstance(unit, AttributeUnit) and unit is value.unit
            for unit in definition.allowed_units
        ):
            return f"unit_not_allowed:{value.unit.value}"
        if not isinstance(canonical, AttributeUnit):
            return "unit:canonical family mismatch"
        try:
            amount = value.to(canonical).amount
        except (
            AttributeDimensionMismatchError,
            InexactAttributeMeasurementError,
        ):
            return "unit:not convertible to canonical"

    if definition.numeric_minimum is not None:
        minimum = definition.numeric_minimum
        if definition.minimum_inclusive:
            if amount < minimum:
                return f"numeric_minimum:{amount}"
        elif amount <= minimum:
            return f"numeric_minimum_exclusive:{amount}"

    if definition.numeric_maximum is not None and amount > definition.numeric_maximum:
        return f"numeric_maximum:{amount}"

    return None
