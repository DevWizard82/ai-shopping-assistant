"""Minimal search value objects for retailer adapters."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.ingestion.urls import canonicalize_url
from app.domain.normalization.text import NormalizedText

__all__ = [
    "MAX_SEARCH_LIMIT",
    "SearchCriteria",
    "SearchHit",
    "validate_search_limit",
]

MAX_SEARCH_LIMIT = 100


@dataclass(frozen=True, slots=True)
class SearchCriteria:
    """Normalized user text plus optional category and brand constraints."""

    query: NormalizedText
    category: str | None = None
    brand: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.query, NormalizedText):
            raise TypeError("query must be a NormalizedText")
        if not self.query.match_key:
            raise ValueError("query must not be empty")

        for name in ("category", "brand"):
            value = getattr(self, name)
            if value is None:
                continue
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string or None")
            object.__setattr__(self, name, value.strip())


@dataclass(frozen=True, slots=True)
class SearchHit:
    """A retailer search result: URL plus an optional stable retailer SKU."""

    url: str
    retailer_sku: str | None = None

    def __post_init__(self) -> None:
        canonicalize_url(self.url)

        if self.retailer_sku is not None:
            if not isinstance(self.retailer_sku, str) or not self.retailer_sku.strip():
                raise ValueError("retailer_sku must be a non-empty string or None")
            object.__setattr__(self, "retailer_sku", self.retailer_sku.strip())


def validate_search_limit(limit: int) -> int:
    """Validate a result limit at the adapter boundary."""
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise TypeError("limit must be an int")
    if not 1 <= limit <= MAX_SEARCH_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_SEARCH_LIMIT}")
    return limit
