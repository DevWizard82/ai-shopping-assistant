"""Immutable exchange-rate snapshots for reproducible calculations."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.domain.landed_cost.exchange import ExchangeRate


def _require_aware(value: datetime | None, name: str) -> None:
    if value is None:
        return
    if not isinstance(value, datetime):
        raise TypeError(f"{name} must be a datetime or None")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")


@dataclass(frozen=True, slots=True)
class ExchangeRateSnapshot:
    """The exact directed FX information used by one calculation."""

    base: str
    quote: str
    rate: Decimal
    source: str | None
    observed_at: datetime | None
    captured_at: datetime
    provider_id: str | None = None
    metadata: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        # ExchangeRate owns currency syntax, direction and positive-rate rules.
        ExchangeRate(
            self.base,
            self.quote,
            self.rate,
            as_of=self.observed_at,
            source=self.source,
        )
        _require_aware(self.observed_at, "observed_at")
        if not isinstance(self.captured_at, datetime):
            raise TypeError("captured_at must be a datetime")
        if self.captured_at.tzinfo is None or self.captured_at.utcoffset() is None:
            raise ValueError("captured_at must be timezone-aware")
        if self.source is not None and (
            not isinstance(self.source, str) or not self.source.strip()
        ):
            raise ValueError("source must be a non-empty string or None")
        if self.provider_id is not None and (
            not isinstance(self.provider_id, str) or not self.provider_id.strip()
        ):
            raise ValueError("provider_id must be a non-empty string or None")
        if not isinstance(self.metadata, tuple):
            raise TypeError("metadata must be a tuple of key/value pairs")

        seen: set[str] = set()
        for pair in self.metadata:
            if not isinstance(pair, tuple) or len(pair) != 2:
                raise TypeError("metadata entries must be (key, value) tuples")
            key, value = pair
            if not isinstance(key, str) or not key.strip():
                raise ValueError("metadata keys must be non-empty strings")
            if not isinstance(value, str):
                raise TypeError("metadata values must be strings")
            if key in seen:
                raise ValueError(f"duplicate metadata key: {key!r}")
            seen.add(key)

    @classmethod
    def from_rate(
        cls,
        rate: ExchangeRate,
        *,
        captured_at: datetime,
        provider_id: str | None = None,
        metadata: tuple[tuple[str, str], ...] = (),
    ) -> ExchangeRateSnapshot:
        if not isinstance(rate, ExchangeRate):
            raise TypeError("rate must be an ExchangeRate")
        return cls(
            base=rate.base,
            quote=rate.quote,
            rate=rate.rate,
            source=rate.source,
            observed_at=rate.as_of,
            captured_at=captured_at,
            provider_id=provider_id,
            metadata=metadata,
        )

    def to_exchange_rate(self) -> ExchangeRate:
        """Reconstruct the directed A3.2 rate without the original provider."""

        return ExchangeRate(
            self.base,
            self.quote,
            self.rate,
            as_of=self.observed_at,
            source=self.source,
        )

    def to_dict(self) -> dict[str, object]:
        """Deterministic, JSON-safe representation preserving Decimal text."""

        return {
            "base": self.base,
            "quote": self.quote,
            "rate": str(self.rate),
            "source": self.source,
            "observed_at": (
                self.observed_at.isoformat() if self.observed_at is not None else None
            ),
            "captured_at": self.captured_at.isoformat(),
            "provider_id": self.provider_id,
            "metadata": dict(self.metadata),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
