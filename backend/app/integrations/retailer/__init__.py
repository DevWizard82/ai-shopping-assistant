"""Retailer adapter contracts. No concrete production adapter is defined."""

from app.integrations.retailer.base import RetailerAdapter
from app.integrations.retailer.registry import (
    DEFAULT_ADAPTER_REGISTRY,
    AdapterRegistry,
    UnsupportedRetailerError,
    resolve_adapter,
)

__all__ = [
    "DEFAULT_ADAPTER_REGISTRY",
    "AdapterRegistry",
    "RetailerAdapter",
    "UnsupportedRetailerError",
    "resolve_adapter",
]
