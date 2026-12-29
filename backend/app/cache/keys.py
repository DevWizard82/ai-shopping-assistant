"""Cache key builders.

Keys are namespaced by resource and versioned so a response-shape change can be
invalidated by bumping ``KEY_VERSION``. They never contain user data: ids are
canonical UUIDs and search queries are normalized and hashed.
"""

from __future__ import annotations

import hashlib
import json
from uuid import UUID

KEY_VERSION = "v1"
MAX_KEY_LENGTH = 200
MAX_SEARCH_QUERY_LENGTH = 200
SEARCH_HASH_LENGTH = 16

# TTLs (seconds) for cached product reads.
PRODUCT_ITEM_TTL_SECONDS = 300
PRODUCT_LIST_TTL_SECONDS = 60

# TTLs (seconds) for cached listing reads.
LISTING_ITEM_TTL_SECONDS = 120
LISTING_LIST_TTL_SECONDS = 60
LISTING_PRODUCT_TTL_SECONDS = 60
LISTING_SEARCH_TTL_SECONDS = 60
LISTING_DISCOVERY_TTL_SECONDS = 30

# TTL (seconds) for cached retailer reads.
RETAILER_LIST_TTL_SECONDS = 300

PRODUCT_PREFIX = f"{KEY_VERSION}:products"
PRODUCT_ITEM_PREFIX = f"{PRODUCT_PREFIX}:item"
PRODUCT_LIST_PREFIX = f"{PRODUCT_PREFIX}:list"

LISTING_PREFIX = f"{KEY_VERSION}:listings"
LISTING_ITEM_PREFIX = f"{LISTING_PREFIX}:item"
LISTING_LIST_PREFIX = f"{LISTING_PREFIX}:list"
LISTING_PRODUCT_PREFIX = f"{LISTING_PREFIX}:product"
LISTING_SEARCH_PREFIX = f"{LISTING_PREFIX}:search"
LISTING_DISCOVERY_PREFIX = f"{LISTING_PREFIX}:discovery"

RETAILER_PREFIX = f"{KEY_VERSION}:retailers"
RETAILER_ITEM_PREFIX = f"{RETAILER_PREFIX}:item"
RETAILER_LIST_PREFIX = f"{RETAILER_PREFIX}:list"

GOOGLE_AUTH_RATE_LIMIT_PREFIX = f"{KEY_VERSION}:rate_limit:auth_google"


def _canonical_id(value: UUID | str) -> str:
    try:
        return str(UUID(str(value)))
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError(f"invalid cache key id: {value!r}") from exc


def _int_param(name: str, value: int, *, minimum: int = 0) -> str:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return f"{name}={value}"


def normalize_search_query(query: str) -> str:
    """Lowercase, collapse whitespace and bound a search query before hashing."""
    if not isinstance(query, str):
        raise TypeError("search query must be a string")

    normalized = " ".join(query.strip().lower().split())
    if not normalized:
        raise ValueError("search query must not be empty")

    return normalized[:MAX_SEARCH_QUERY_LENGTH]


def _search_digest(query: str) -> str:
    normalized = normalize_search_query(query)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:SEARCH_HASH_LENGTH]


def product_item(product_id: UUID | str) -> str:
    return f"{PRODUCT_ITEM_PREFIX}:{_canonical_id(product_id)}"


def product_list(*, skip: int = 0, limit: int = 20) -> str:
    return (
        f"{PRODUCT_LIST_PREFIX}:{_int_param('skip', skip)}:"
        f"{_int_param('limit', limit, minimum=1)}"
    )


def listing_item(listing_id: UUID | str) -> str:
    return f"{LISTING_ITEM_PREFIX}:{_canonical_id(listing_id)}"


def listing_list(*, skip: int = 0, limit: int = 20) -> str:
    return (
        f"{LISTING_LIST_PREFIX}:{_int_param('skip', skip)}:"
        f"{_int_param('limit', limit, minimum=1)}"
    )


def listing_product(product_id: UUID | str) -> str:
    return f"{LISTING_PRODUCT_PREFIX}:{_canonical_id(product_id)}"


def listing_search(query: str, *, limit: int = 20) -> str:
    return (
        f"{LISTING_SEARCH_PREFIX}:q={_search_digest(query)}:"
        f"{_int_param('limit', limit, minimum=1)}"
    )


def listing_discovery(
    *,
    skip: int = 0,
    limit: int = 20,
    q: str | None = None,
    category: str | None = None,
    brand: str | None = None,
    retailer_id: UUID | str | None = None,
    min_price: str | None = None,
    max_price: str | None = None,
    in_stock: bool | None = None,
    sort: str = "newest",
) -> str:
    filters = {
        "q": normalize_search_query(q) if q and q.strip() else None,
        "category": category.strip().casefold() if category else None,
        "brand": brand.strip().casefold() if brand else None,
        "retailer_id": str(retailer_id) if retailer_id else None,
        "min_price": min_price,
        "max_price": max_price,
        "in_stock": in_stock,
        "sort": sort,
    }
    digest = hashlib.sha256(
        json.dumps(filters, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:SEARCH_HASH_LENGTH]
    return (
        f"{LISTING_DISCOVERY_PREFIX}:f={digest}:"
        f"{_int_param('skip', skip)}:{_int_param('limit', limit, minimum=1)}"
    )


def retailer_item(retailer_id: UUID | str) -> str:
    return f"{RETAILER_ITEM_PREFIX}:{_canonical_id(retailer_id)}"


def retailer_list(
    *,
    skip: int = 0,
    limit: int = 20,
    active_only: bool = True,
) -> str:
    active = 1 if active_only else 0
    return (
        f"{RETAILER_LIST_PREFIX}:active={active}:{_int_param('skip', skip)}:"
        f"{_int_param('limit', limit, minimum=1)}"
    )


def google_auth_rate_limit(ip_hash: str) -> str:
    if not ip_hash or not ip_hash.strip():
        raise ValueError("ip_hash must not be empty")
    return f"{GOOGLE_AUTH_RATE_LIMIT_PREFIX}:{ip_hash.strip()}"


__all__ = [
    "GOOGLE_AUTH_RATE_LIMIT_PREFIX",
    "KEY_VERSION",
    "LISTING_ITEM_PREFIX",
    "LISTING_ITEM_TTL_SECONDS",
    "LISTING_DISCOVERY_PREFIX",
    "LISTING_DISCOVERY_TTL_SECONDS",
    "LISTING_LIST_PREFIX",
    "LISTING_LIST_TTL_SECONDS",
    "LISTING_PREFIX",
    "LISTING_PRODUCT_PREFIX",
    "LISTING_PRODUCT_TTL_SECONDS",
    "LISTING_SEARCH_PREFIX",
    "LISTING_SEARCH_TTL_SECONDS",
    "MAX_KEY_LENGTH",
    "MAX_SEARCH_QUERY_LENGTH",
    "PRODUCT_ITEM_PREFIX",
    "PRODUCT_ITEM_TTL_SECONDS",
    "PRODUCT_LIST_PREFIX",
    "PRODUCT_LIST_TTL_SECONDS",
    "PRODUCT_PREFIX",
    "RETAILER_ITEM_PREFIX",
    "RETAILER_LIST_PREFIX",
    "RETAILER_LIST_TTL_SECONDS",
    "RETAILER_PREFIX",
    "google_auth_rate_limit",
    "listing_item",
    "listing_discovery",
    "listing_list",
    "listing_product",
    "listing_search",
    "normalize_search_query",
    "product_item",
    "product_list",
    "retailer_item",
    "retailer_list",
]
