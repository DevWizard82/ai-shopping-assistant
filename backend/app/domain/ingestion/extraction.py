"""Retailer extraction value object."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from types import MappingProxyType

from app.domain.ingestion.fields import FieldExtraction, FieldStatus
from app.domain.ingestion.urls import canonicalize_url
from app.domain.money import Money

__all__ = ["RetailerExtraction"]


def _freeze_json(value: object) -> object:
    """Recursively freeze JSON-like payloads; reject unsupported values."""
    if isinstance(value, Mapping):
        frozen: dict[str, object] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("payload mapping keys must be strings")
            frozen[key] = _freeze_json(item)
        return MappingProxyType(dict(sorted(frozen.items())))
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_json(item) for item in value)
    if value is None or isinstance(value, (str, int, float, bool, Decimal)):
        return value
    raise TypeError(f"unsupported payload value: {type(value).__name__}")


def _validate_currency(value: object) -> str:
    # Money is the single currency-syntax contract; reuse it rather than
    # duplicating the three-uppercase-ASCII rule.
    if not isinstance(value, str):
        raise TypeError("currency must be a string")
    Money(Decimal(0), value)
    return value


def _require_field(value: object, name: str) -> FieldExtraction:
    if not isinstance(value, FieldExtraction):
        raise TypeError(f"{name} must be a FieldExtraction")
    return value


def _require_present_text(
    field: FieldExtraction,
    name: str,
) -> None:
    if field.status is FieldStatus.PRESENT and (
        not isinstance(field.value, str) or not field.value.strip()
    ):
        raise ValueError(f"{name} must be a non-empty string when PRESENT")


@dataclass(frozen=True, slots=True)
class RetailerExtraction:
    """One structured extraction from a retailer source.

    Prices stay in their source currency; no conversion happens here.
    ``observed_at`` must be timezone-aware. ``raw_payload`` is recursively
    frozen and sorted.
    """

    source_url: str
    retailer_sku: str | None
    title: FieldExtraction[str]
    description: FieldExtraction[str]
    brand: FieldExtraction[str]
    gtin: FieldExtraction[str]
    mpn: FieldExtraction[str]
    model_attributes: Mapping[str, FieldExtraction[str]]
    price: FieldExtraction[Money]
    currency: FieldExtraction[str]
    availability: FieldExtraction[str]
    images: FieldExtraction[tuple[str, ...]]
    observed_at: datetime
    raw_payload: Mapping[str, object]

    def __post_init__(self) -> None:
        if not isinstance(self.source_url, str):
            raise TypeError("source_url must be a string")
        canonicalize_url(self.source_url)

        if self.retailer_sku is not None:
            if not isinstance(self.retailer_sku, str) or not self.retailer_sku.strip():
                raise ValueError("retailer_sku must be a non-empty string or None")
            object.__setattr__(self, "retailer_sku", self.retailer_sku.strip())

        for name in (
            "title",
            "description",
            "brand",
            "gtin",
            "mpn",
            "price",
            "currency",
            "availability",
            "images",
        ):
            _require_field(getattr(self, name), name)

        for name in ("title", "description", "brand", "gtin", "mpn", "availability"):
            _require_present_text(getattr(self, name), name)

        if self.price.status is FieldStatus.PRESENT:
            if not isinstance(self.price.value, Money):
                raise TypeError("price must be Money when PRESENT")
            if self.currency.status is not FieldStatus.PRESENT:
                raise ValueError("a present price requires a present currency")
            if self.currency.value != self.price.value.currency:
                raise ValueError("currency must match the price currency")
        elif self.price.value is not None:
            raise ValueError("non-PRESENT price must not carry a value")

        if self.currency.status is FieldStatus.PRESENT:
            _validate_currency(self.currency.value)

        if self.images.status is FieldStatus.PRESENT:
            images = self.images.value
            if not isinstance(images, tuple):
                raise TypeError("images must be a tuple when PRESENT")
            for image in images:
                if not isinstance(image, str) or not image.strip():
                    raise ValueError("image URLs must be non-empty strings")

        try:
            model_attributes = dict(self.model_attributes)
        except TypeError as exc:
            raise TypeError("model_attributes must be a mapping") from exc
        for key, field in model_attributes.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError("model attribute keys must be non-empty strings")
            _require_field(field, f"model_attributes[{key}]")
            _require_present_text(field, f"model_attributes[{key}]")
        object.__setattr__(
            self,
            "model_attributes",
            MappingProxyType(dict(sorted(model_attributes.items()))),
        )

        if not isinstance(self.observed_at, datetime):
            raise TypeError("observed_at must be a datetime")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")

        if not isinstance(self.raw_payload, Mapping):
            raise TypeError("raw_payload must be a mapping")
        object.__setattr__(
            self,
            "raw_payload",
            _freeze_json(self.raw_payload),
        )
