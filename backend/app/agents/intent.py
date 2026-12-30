"""Server-side classification of shopping requests before external discovery."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum


class ShoppingIntent(StrEnum):
    """The kind of work authorized by the user's current request."""

    DISCOVERY = "discovery"
    CATALOGUE = "catalogue"
    INFORMATIONAL = "informational"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class ShoppingRequest:
    """Normalized product-search details derived only from user input."""

    intent: ShoppingIntent
    category: str | None
    requested_retailers: tuple[str, ...]
    source_query: str
    query: str
    maximum_price: Decimal | None
    currency: str | None


_CATEGORY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "electronics.peripherals",
        re.compile(
            r"\b(?:mouse|mice|keyboards?|headsets?|headphones?|webcams?|"
            r"speakers?|controllers?|computer peripherals?)\b",
            re.IGNORECASE,
        ),
    ),
    ("electronics.ssd", re.compile(r"\b(?:ssds?|nvmes?)\b", re.IGNORECASE)),
    ("electronics.hdd", re.compile(r"\b(?:hdds?|hard drives?)\b", re.IGNORECASE)),
    ("electronics.ram", re.compile(r"\b(?:ram|memory)\b", re.IGNORECASE)),
    ("electronics.cpu", re.compile(r"\b(?:cpus?|processors?)\b", re.IGNORECASE)),
    ("electronics.gpu", re.compile(r"\b(?:gpus?|graphics cards?)\b", re.IGNORECASE)),
    ("electronics.motherboard", re.compile(r"\bmotherboards?\b", re.IGNORECASE)),
    ("electronics.laptop", re.compile(r"\b(?:laptops?|notebooks?)\b", re.IGNORECASE)),
    ("electronics.desktop", re.compile(r"\b(?:desktop(?:\s+pcs?)?|computers?|towers?)\b", re.IGNORECASE)),
    ("electronics.monitor", re.compile(r"\bmonitors?\b", re.IGNORECASE)),
    ("electronics.networking", re.compile(r"\b(?:routers?|networking equipment)\b", re.IGNORECASE)),
    ("home.furniture", re.compile(r"\b(?:chairs?|sofas?|couches?|beds?|desks?|storage|lighting|decoration)\b", re.IGNORECASE)),
)

_CATALOGUE_ONLY = re.compile(
    r"\b(?:my\s+(?:saved\s+)?catalog(?:ue)?|existing\s+catalog(?:ue)?|"
    r"catalog(?:ue)?\s+only|my\s+wishlist|already\s+in\s+my\s+wishlist|"
    r"saved\s+products|tracked\s+catalog(?:ue)?|only\s+my\s+existing\s+catalog(?:ue)?)\b",
    re.IGNORECASE,
)
_INFORMATIONAL = re.compile(
    r"^\s*(?:what\s+(?:is|are|does)|explain|define|how\s+(?:does|do|is)|why\s+does)\b",
    re.IGNORECASE,
)
_DISCOVERY_ACTION = re.compile(
    r"\b(?:find|search|look\s+for|looking\s+for|need|recommend|suggest|"
    r"show\s+me|available|options?|buy|purchase|shop\s+for|best|cheapest)\b",
    re.IGNORECASE,
)
_BUDGET = re.compile(
    r"\b(?:under|below|less\s+than|up\s+to|maximum|max(?:imum)?|"
    r"within|budget(?:\s+of)?)\s*[:=]?\s*"
    r"(?P<amount>\d{1,3}(?:[ ,]\d{3})+|\d+)(?:[.,]\d{1,2})?"
    r"\s*(?P<currency>MAD|DHs?|dirhams?|EUR|USD|€|\$)?",
    re.IGNORECASE,
)
_CURRENCY = re.compile(r"\b(MAD|DHs?|dirhams?|EUR|USD)\b|([€$])", re.IGNORECASE)
_RETAILER_ALIASES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ultrapc", re.compile(r"\bultra\s*pc\b", re.IGNORECASE)),
    ("nextlevelpc", re.compile(r"\bnext\s*level\s*pc\b", re.IGNORECASE)),
    ("ikea", re.compile(r"\bikea\b", re.IGNORECASE)),
)


def _requested_retailers(query: str) -> tuple[str, ...]:
    """Return recognized retailer slugs explicitly named in the request."""
    return tuple(
        slug for slug, pattern in _RETAILER_ALIASES if pattern.search(query)
    )


def _currency_code(value: str | None) -> str | None:
    """Normalize supported currency spellings without converting amounts."""
    if not value:
        return None
    normalized = value.upper()
    if normalized in {"MAD", "DH", "DHS", "DIRHAM", "DIRHAMS"}:
        return "MAD"
    if normalized in {"€", "EUR"}:
        return "EUR"
    if normalized in {"$", "USD"}:
        return "USD"
    return None


def _budget(query: str) -> tuple[Decimal | None, str | None]:
    """Parse a single upper price bound and its explicitly named currency."""
    match = _BUDGET.search(query)
    if match is None:
        return None, None

    amount = match.group("amount").replace(" ", "").replace(",", "")
    tail = query[match.end("amount") :]
    decimal_match = re.match(r"[.,](\d{1,2})", tail)
    if decimal_match:
        amount = f"{amount}.{decimal_match.group(1)}"
    try:
        maximum = Decimal(amount)
    except InvalidOperation:
        return None, None

    currency_match = _CURRENCY.search(query[match.end("amount") : match.end()])
    currency = _currency_code(currency_match.group(0)) if currency_match else None
    return maximum, currency


def _search_query(query: str) -> str:
    """Remove a parsed spending ceiling while retaining product descriptors."""
    cleaned = _BUDGET.sub(" ", query, count=1)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.-")
    return cleaned or query.strip()


def classify_shopping_request(
    query: str,
    *,
    default_currency: str | None = None,
) -> ShoppingRequest:
    """Classify user intent and extract bounded product constraints.

    Catalogue-only and informational phrasing takes precedence. Product
    categories and explicit shopping constraints then authorize discovery
    without requiring a retailer name; the model cannot set this result.
    """
    if not isinstance(query, str):
        raise TypeError("query must be a string")

    category = next(
        (name for name, pattern in _CATEGORY_PATTERNS if pattern.search(query)),
        None,
    )
    requested_retailers = _requested_retailers(query)
    maximum_price, currency = _budget(query)
    if (
        maximum_price is not None
        and currency is None
        and isinstance(default_currency, str)
        and len(default_currency) == 3
        and default_currency.isascii()
        and default_currency.isalpha()
    ):
        currency = default_currency.upper()

    if _CATALOGUE_ONLY.search(query):
        intent = ShoppingIntent.CATALOGUE
    elif (
        _INFORMATIONAL.search(query)
        and not _DISCOVERY_ACTION.search(query)
        and maximum_price is None
        and not requested_retailers
    ):
        intent = ShoppingIntent.INFORMATIONAL
    elif (
        category is not None
        or _DISCOVERY_ACTION.search(query)
        or (maximum_price is not None and requested_retailers)
    ) and not (
        _INFORMATIONAL.search(query)
        and not _DISCOVERY_ACTION.search(query)
        and maximum_price is None
    ):
        intent = ShoppingIntent.DISCOVERY
    else:
        intent = ShoppingIntent.OTHER

    return ShoppingRequest(
        intent=intent,
        category=category,
        requested_retailers=requested_retailers,
        source_query=query,
        query=_search_query(query),
        maximum_price=maximum_price,
        currency=currency,
    )
