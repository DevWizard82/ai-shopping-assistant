"""Shared product-category to attribute-registry resolution."""

from types import MappingProxyType

from app.domain.matching.policy import MatchPolicy
from app.domain.normalization.attribute_values import AttributeKey
from app.domain.normalization.attributes import AttributeRegistry
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY

__all__ = [
    "CATEGORY_MATCH_POLICIES",
    "CATEGORY_REGISTRIES",
    "UnsupportedCategoryError",
    "resolve_attribute_registry",
    "resolve_match_policy",
]


class UnsupportedCategoryError(LookupError):
    """Raised when no registry is configured for a product category."""


CATEGORY_REGISTRIES = MappingProxyType({"electronics.smartphone": SMARTPHONE_REGISTRY})

# Server-side matching policy per category. Clients never supply it.
CATEGORY_MATCH_POLICIES = MappingProxyType(
    {
        "electronics.smartphone": MatchPolicy(
            brand_keys=(AttributeKey("brand"),),
            model_name_keys=(AttributeKey("model"),),
            model_number_keys=(AttributeKey("model_number"),),
        )
    }
)


def resolve_attribute_registry(category: str | None) -> AttributeRegistry:
    """Map a product category to its registry, with no silent fallback."""
    if not isinstance(category, str) or not category.strip():
        raise UnsupportedCategoryError("product category is missing")

    normalized = category.strip().lower()
    registry = CATEGORY_REGISTRIES.get(normalized)
    if registry is None:
        raise UnsupportedCategoryError(
            f"no attribute registry configured for category: {normalized}"
        )
    return registry


def resolve_match_policy(category: str | None) -> MatchPolicy:
    """Return the server-side matching policy for a category.

    Unmapped categories use the generic policy; category support is enforced
    by :func:`resolve_attribute_registry`.
    """
    if not isinstance(category, str) or not category.strip():
        return MatchPolicy()
    return CATEGORY_MATCH_POLICIES.get(category.strip().lower(), MatchPolicy())
