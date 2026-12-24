"""Pure price-observation identity helpers."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID


class PriceSource(StrEnum):
    """Where a price observation came from."""

    LEGACY = "legacy"
    RETAILER_INGESTION = "retailer_ingestion"
    LISTING_UPDATE = "listing_update"
    MANUAL = "manual"


def build_observation_key(
    *,
    listing_id: UUID | str,
    observed_at: datetime,
    price: Decimal,
    currency: str,
    source_kind: PriceSource,
    source_reference: str | None = None,
) -> str:
    """Build a stable key for one listing price observation.

    Repeated processing of the same source observation produces the same key,
    while a different observed time, amount, currency or source does not.
    """

    if not isinstance(observed_at, datetime):
        raise TypeError("observed_at must be a datetime")
    if observed_at.tzinfo is None or observed_at.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")
    if isinstance(price, bool) or not isinstance(price, Decimal):
        raise TypeError("price must be a Decimal")
    if not price.is_finite():
        raise ValueError("price must be finite")
    if not isinstance(currency, str) or len(currency) != 3:
        raise ValueError("currency must be a three-letter code")
    if not isinstance(source_kind, PriceSource):
        raise TypeError("source_kind must be a PriceSource")
    if source_reference is not None and not isinstance(source_reference, str):
        raise TypeError("source_reference must be a string or None")

    payload = "|".join(
        (
            str(listing_id),
            observed_at.astimezone(UTC).isoformat(),
            str(price),
            currency,
            source_kind.value,
            source_reference or "",
        )
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
