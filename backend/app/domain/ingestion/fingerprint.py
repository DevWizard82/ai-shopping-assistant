"""Deterministic content fingerprint for retailer extractions.

The fingerprint covers extracted content only. It deliberately excludes
``source_url``, ``observed_at`` and ``raw_payload``: the first is listing
identity, the second is volatile observation time, and the third is transport
payload. The raw observation hash is a separate concern.

Included fields: ``retailer_sku``, ``title``, ``description``, ``brand``,
``gtin``, ``mpn``, ``model_attributes``, ``price``, ``currency``,
``availability`` and ``images``, including each field's status and error.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from collections.abc import Mapping
from decimal import Decimal
from enum import Enum

from app.domain.ingestion.extraction import RetailerExtraction
from app.domain.ingestion.fields import FieldExtraction
from app.domain.money import Money

__all__ = [
    "FINGERPRINT_FIELDS",
    "content_fingerprint",
    "extraction_content_document",
]

FINGERPRINT_FIELDS = (
    "retailer_sku",
    "title",
    "description",
    "brand",
    "gtin",
    "mpn",
    "model_attributes",
    "price",
    "currency",
    "availability",
    "images",
)


def _tagged(value: object) -> object:
    """Encode a supported value unambiguously; reject everything else."""
    if value is None:
        return None

    if isinstance(value, FieldExtraction):
        return {
            "type": "field",
            "status": value.status.value,
            "value": _tagged(value.value),
            "error": value.error,
        }

    if isinstance(value, Money):
        numerator, denominator = value.amount.as_integer_ratio()
        return {
            "type": "money",
            "amount": [numerator, denominator],
            "currency": value.currency,
        }

    if isinstance(value, Decimal):
        numerator, denominator = value.as_integer_ratio()
        return {"type": "decimal", "amount": [numerator, denominator]}

    if isinstance(value, bool):
        return {"type": "bool", "value": value}

    if isinstance(value, int):
        return {"type": "int", "value": value}

    if isinstance(value, str):
        return {
            "type": "str",
            "value": unicodedata.normalize("NFC", value),
        }

    if isinstance(value, Enum):
        return {"type": "enum", "value": str(value.value)}

    if isinstance(value, Mapping):
        items = []
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("mapping keys must be strings")
            items.append((unicodedata.normalize("NFC", key), _tagged(item)))
        return {"type": "mapping", "items": sorted(items)}

    if isinstance(value, (tuple, list)):
        return {"type": "sequence", "items": [_tagged(item) for item in value]}

    raise TypeError(f"unsupported fingerprint value: {type(value).__name__}")


def extraction_content_document(extraction: RetailerExtraction) -> dict:
    """Canonical document of the fingerprint-participating fields."""
    if not isinstance(extraction, RetailerExtraction):
        raise TypeError("extraction must be a RetailerExtraction")

    return {name: _tagged(getattr(extraction, name)) for name in FINGERPRINT_FIELDS}


def content_fingerprint(extraction: RetailerExtraction) -> str:
    """SHA-256 of the canonical extraction content document."""
    document = extraction_content_document(extraction)
    encoded = json.dumps(
        document,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
