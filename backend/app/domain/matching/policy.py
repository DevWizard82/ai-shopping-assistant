"""Immutable matching policy with explicit registry binding.

Policy objects carry configuration only. Registry-dependent checks happen when
a policy is bound to an ``AttributeRegistry``; nothing here compares products.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import AttributeKey
from app.domain.normalization.attributes import AttributeRegistry, AttributeRole
from app.domain.normalization.identifiers import Gtin, Mpn

__all__ = [
    "BoundDiscriminatorPolicy",
    "MatchPolicy",
    "MpnLevel",
    "RegistryCompatibility",
    "VariantDiscriminatorPolicy",
    "identifier_like_identity_keys",
    "shared_mpn_level",
]


class MpnLevel(StrEnum):
    """How much identity an MPN is trusted to carry."""

    UNKNOWN = "unknown"
    FAMILY = "family"
    VARIANT = "variant"


class RegistryCompatibility(StrEnum):
    IDENTICAL = "identical"
    SAME_CATEGORY_DIFFERENT_DEFINITIONS = "same_category_different_definitions"
    DIFFERENT_CATEGORY = "different_category"


_MPN_LEVEL_RANK = {MpnLevel.UNKNOWN: 0, MpnLevel.FAMILY: 1, MpnLevel.VARIANT: 2}


def shared_mpn_level(left: MpnLevel, right: MpnLevel) -> tuple[MpnLevel, bool]:
    """Return the conservative shared level and whether the inputs differed."""
    left_level = MpnLevel(left)
    right_level = MpnLevel(right)
    shared = min((left_level, right_level), key=lambda level: _MPN_LEVEL_RANK[level])
    return shared, left_level is not right_level


def identifier_like_identity_keys(
    registry: AttributeRegistry,
) -> tuple[AttributeKey, ...]:
    """IDENTITY attributes that accept Gtin or Mpn scalar types."""
    if not isinstance(registry, AttributeRegistry):
        raise TypeError("registry must be an AttributeRegistry")

    return tuple(
        definition.key
        for definition in registry.definitions
        if definition.role is AttributeRole.IDENTITY
        and any(
            issubclass(scalar_type, (Gtin, Mpn))
            for scalar_type in definition.allowed_scalar_types
        )
    )


def _require_key_tuple(value: object, name: str) -> tuple[AttributeKey, ...]:
    try:
        keys = tuple(value)  # type: ignore[arg-type]
    except TypeError as exc:
        raise TypeError(f"{name} must be an iterable of AttributeKey") from exc

    for key in keys:
        if not isinstance(key, AttributeKey):
            raise TypeError(f"{name} must contain AttributeKey values")
    if len(set(keys)) != len(keys):
        raise ValueError(f"{name} must be unique")

    return tuple(sorted(keys, key=lambda key: key.value))


@dataclass(frozen=True, slots=True)
class VariantDiscriminatorPolicy:
    """Unbound discriminator configuration.

    ``mandatory_keys=None`` means the registry's VARIANT_DEFINING defaults;
    an empty tuple explicitly means no mandatory discriminator.
    """

    mandatory_keys: tuple[AttributeKey, ...] | None = None
    optional_keys: tuple[AttributeKey, ...] = ()
    min_resolved_mandatory: int | None = None

    def __post_init__(self) -> None:
        if self.mandatory_keys is not None:
            object.__setattr__(
                self,
                "mandatory_keys",
                _require_key_tuple(self.mandatory_keys, "mandatory_keys"),
            )
        object.__setattr__(
            self,
            "optional_keys",
            _require_key_tuple(self.optional_keys, "optional_keys"),
        )

        mandatory = self.mandatory_keys or ()
        overlap = set(mandatory) & set(self.optional_keys)
        if overlap:
            raise ValueError("mandatory and optional keys must not overlap")

        threshold = self.min_resolved_mandatory
        if threshold is not None:
            if isinstance(threshold, bool) or not isinstance(threshold, int):
                raise TypeError("min_resolved_mandatory must be an int or None")
            if threshold < 0:
                raise ValueError("min_resolved_mandatory must be non-negative")
            if self.mandatory_keys is not None and threshold > len(mandatory):
                raise ValueError("min_resolved_mandatory exceeds the mandatory set")

    def bind(self, registry: AttributeRegistry) -> BoundDiscriminatorPolicy:
        if not isinstance(registry, AttributeRegistry):
            raise TypeError("registry must be an AttributeRegistry")

        if self.mandatory_keys is None:
            mandatory = tuple(
                definition.key
                for definition in registry.definitions
                if definition.role is AttributeRole.VARIANT_DEFINING
            )
        else:
            mandatory = self.mandatory_keys

        for key in mandatory + self.optional_keys:
            definition = registry.get(key)
            if definition is None:
                raise ValueError(f"discriminator key not registered: {key.value}")
            if definition.role is not AttributeRole.VARIANT_DEFINING:
                raise ValueError(
                    f"discriminator key is not VARIANT_DEFINING: {key.value}"
                )

        threshold = self.min_resolved_mandatory
        if threshold is None:
            effective = len(mandatory)
        elif threshold == 0:
            effective = 1 if mandatory else 0
        else:
            effective = threshold

        if effective > len(mandatory):
            raise ValueError("min_resolved_mandatory exceeds the mandatory set")

        return BoundDiscriminatorPolicy(
            mandatory_keys=mandatory,
            optional_keys=self.optional_keys,
            threshold=effective,
        )


@dataclass(frozen=True, slots=True)
class BoundDiscriminatorPolicy:
    """Registry-validated discriminator configuration."""

    mandatory_keys: tuple[AttributeKey, ...]
    optional_keys: tuple[AttributeKey, ...]
    threshold: int

    def __post_init__(self) -> None:
        mandatory = _require_key_tuple(self.mandatory_keys, "mandatory_keys")
        optional = _require_key_tuple(self.optional_keys, "optional_keys")
        if set(mandatory) & set(optional):
            raise ValueError("mandatory and optional keys must not overlap")

        if isinstance(self.threshold, bool) or not isinstance(self.threshold, int):
            raise TypeError("threshold must be an int")
        if self.threshold < 0:
            raise ValueError("threshold must be non-negative")
        if self.threshold > len(mandatory):
            raise ValueError("threshold exceeds the mandatory set")
        if mandatory and self.threshold == 0:
            raise ValueError("a non-empty mandatory set requires a positive threshold")

        object.__setattr__(self, "mandatory_keys", mandatory)
        object.__setattr__(self, "optional_keys", optional)

    @property
    def has_mandatory(self) -> bool:
        return bool(self.mandatory_keys)


@dataclass(frozen=True, slots=True)
class MatchPolicy:
    """All configurable matching behavior, category-agnostic."""

    mpn_level: MpnLevel = MpnLevel.UNKNOWN
    variant: VariantDiscriminatorPolicy = VariantDiscriminatorPolicy()
    category_aliases: tuple[tuple[str, str], ...] = ()
    brand_keys: tuple[AttributeKey, ...] = ()
    model_name_keys: tuple[AttributeKey, ...] = ()
    model_number_keys: tuple[AttributeKey, ...] = ()
    brand_mismatch_is_decisive: bool = True
    model_mismatch_is_decisive: bool = False
    allow_partial_registry_comparison: bool = False
    strict_configuration: bool = False

    def __post_init__(self) -> None:
        try:
            level = MpnLevel(self.mpn_level)
        except ValueError as exc:
            raise ValueError(f"unknown MPN level: {self.mpn_level!r}") from exc
        object.__setattr__(self, "mpn_level", level)

        if not isinstance(self.variant, VariantDiscriminatorPolicy):
            raise TypeError("variant must be a VariantDiscriminatorPolicy")

        for name in ("brand_keys", "model_name_keys", "model_number_keys"):
            object.__setattr__(
                self, name, _require_key_tuple(getattr(self, name), name)
            )

        try:
            aliases = tuple(tuple(pair) for pair in self.category_aliases)
        except TypeError as exc:
            raise TypeError("category_aliases must be an iterable of pairs") from exc
        alias_map: dict[str, str] = {}
        for pair in aliases:
            if len(pair) != 2:
                raise ValueError("each category alias must be a pair")
            alias, canonical = pair
            if not isinstance(alias, str) or not isinstance(canonical, str):
                raise TypeError("category aliases must be strings")
            alias, canonical = alias.strip(), canonical.strip()
            if not alias or not canonical:
                raise ValueError("category aliases must not be empty")
            if alias in alias_map:
                raise ValueError(f"duplicate category alias: {alias}")
            alias_map[alias] = canonical
        object.__setattr__(self, "category_aliases", tuple(sorted(aliases)))

        for name in (
            "brand_mismatch_is_decisive",
            "model_mismatch_is_decisive",
            "allow_partial_registry_comparison",
            "strict_configuration",
        ):
            if not isinstance(getattr(self, name), bool):
                raise TypeError(f"{name} must be a bool")

    def bound_discriminators(
        self, registry: AttributeRegistry
    ) -> BoundDiscriminatorPolicy:
        return self.variant.bind(registry)

    def validate_registry(self, registry: AttributeRegistry) -> None:
        """Validate every registry-dependent policy field.

        Discriminator keys must be registered ``VARIANT_DEFINING`` attributes;
        brand/model key groups must be registered ``IDENTITY`` attributes and
        must not overlap each other.
        """
        if not isinstance(registry, AttributeRegistry):
            raise TypeError("registry must be an AttributeRegistry")

        self.variant.bind(registry)

        seen: set[AttributeKey] = set()
        for name in ("brand_keys", "model_name_keys", "model_number_keys"):
            for key in getattr(self, name):
                definition = registry.get(key)
                if definition is None:
                    raise ValueError(f"{name} key not registered: {key.value}")
                if definition.role is not AttributeRole.IDENTITY:
                    raise ValueError(f"{name} key is not IDENTITY: {key.value}")
                if key in seen:
                    raise ValueError(
                        f"key appears in multiple identity groups: {key.value}"
                    )
                seen.add(key)

        identifier_keys = identifier_like_identity_keys(registry)
        if identifier_keys and self.strict_configuration:
            names = ",".join(key.value for key in identifier_keys)
            raise ValueError(
                f"IDENTITY attributes must not accept Gtin or Mpn: {names}"
            )

    def resolved_category(self, category: str) -> str:
        if not isinstance(category, str) or not category.strip():
            raise ValueError("category must be a non-empty string")

        alias_map = dict(self.category_aliases)
        current = category
        seen: set[str] = set()
        while current in alias_map:
            if current in seen:
                raise ValueError(f"category alias cycle at {current!r}")
            seen.add(current)
            current = alias_map[current]
        return current

    def registry_compatibility(
        self,
        left: AttributeSet,
        right: AttributeSet,
    ) -> RegistryCompatibility:
        if not isinstance(left, AttributeSet) or not isinstance(right, AttributeSet):
            raise TypeError("registry compatibility requires AttributeSet values")

        if left.registry == right.registry:
            return RegistryCompatibility.IDENTICAL

        if self.resolved_category(left.registry.category) == self.resolved_category(
            right.registry.category
        ):
            return RegistryCompatibility.SAME_CATEGORY_DIFFERENT_DEFINITIONS

        return RegistryCompatibility.DIFFERENT_CATEGORY
