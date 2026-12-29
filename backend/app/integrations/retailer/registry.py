"""Immutable retailer-adapter registry.

Adapters are application configuration, not database rows. The production
registry is empty until a real adapter exists; tests construct their own
registry without mutating global state.

UltraPC adapter is registered here as an experimental, low-volume
integration.  Permission to automate collection remains UNCONFIRMED.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from app.integrations.retailer.adapters.ultrapc import UltraPCAdapter
from app.integrations.retailer.adapters.nextlevelpc import NextLevelPCAdapter
from app.integrations.retailer.base import RetailerAdapter

__all__ = [
    "DEFAULT_ADAPTER_REGISTRY",
    "AdapterRegistry",
    "UnsupportedRetailerError",
    "resolve_adapter",
]


class UnsupportedRetailerError(LookupError):
    """Raised when no adapter is registered for a retailer slug."""


class AdapterRegistry:
    """A read-only slug-to-adapter mapping."""

    __slots__ = ("_adapters",)

    def __init__(self, adapters: Mapping[str, RetailerAdapter] | None = None):
        adapters = dict(adapters or {})

        for slug, adapter in adapters.items():
            if not isinstance(slug, str) or not slug.strip():
                raise ValueError("adapter slugs must be non-empty strings")
            if not isinstance(adapter, RetailerAdapter):
                raise TypeError(f"adapter {slug!r} does not satisfy RetailerAdapter")
            if adapter.slug != slug:
                raise ValueError(
                    f"adapter key {slug!r} does not match adapter slug {adapter.slug!r}"
                )

        self._adapters = MappingProxyType(dict(sorted(adapters.items())))

    @property
    def adapters(self) -> Mapping[str, RetailerAdapter]:
        return self._adapters

    def resolve(self, slug: str) -> RetailerAdapter:
        if not isinstance(slug, str) or not slug.strip():
            raise ValueError("adapter slug must be a non-empty string")

        adapter = self._adapters.get(slug.strip())
        if adapter is None:
            raise UnsupportedRetailerError(
                f"no retailer adapter registered for slug: {slug!r}"
            )
        return adapter


DEFAULT_ADAPTER_REGISTRY = AdapterRegistry({
    "ultrapc": UltraPCAdapter(),
    "nextlevelpc": NextLevelPCAdapter(),
})


def resolve_adapter(
    slug: str,
    *,
    registry: AdapterRegistry = DEFAULT_ADAPTER_REGISTRY,
) -> RetailerAdapter:
    """Resolve a slug through an explicit registry."""
    if not isinstance(registry, AdapterRegistry):
        raise TypeError("registry must be an AdapterRegistry")
    return registry.resolve(slug)
