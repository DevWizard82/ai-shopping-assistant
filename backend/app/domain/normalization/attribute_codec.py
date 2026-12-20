"""Versioned, deterministic codec for attribute persistence payloads.

Encodes the closed ``AttributeScalar`` union into JSON-compatible tagged
objects and back. It is independent of SQLAlchemy and database access.

Decimals are stored with ``str(Decimal)`` and restored with
``Decimal(string)``, which is lossless (scale and exponent included).
"""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation

from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeMeasure,
    AttributeScalar,
    AttributeUnit,
    AttributeValue,
    CategoricalValue,
    DisplayResolution,
    InvalidAttributeValue,
    OperatingSystem,
    OperatingSystemFamily,
    Version,
)
from app.domain.normalization.identifiers import Gtin, GtinFormat, Mpn
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit

__all__ = [
    "CODEC_VERSION",
    "SUPPORTED_CODEC_VERSIONS",
    "canonical_json",
    "decode_attribute_value",
    "decode_invalid_attribute_value",
    "decode_scalar",
    "decode_scalars",
    "encode_attribute_value",
    "encode_invalid_attribute_value",
    "encode_scalar",
    "encode_scalars",
]

CODEC_VERSION = "1"
SUPPORTED_CODEC_VERSIONS = frozenset({CODEC_VERSION})


def _require_version(codec_version: str) -> None:
    if codec_version not in SUPPORTED_CODEC_VERSIONS:
        raise ValueError(f"unsupported attribute codec version: {codec_version!r}")


def _encode_decimal(value: Decimal) -> str:
    if not isinstance(value, Decimal):
        raise TypeError(f"expected Decimal, got {type(value).__name__}")
    if not value.is_finite():
        raise ValueError(f"cannot encode non-finite Decimal: {value!r}")
    return str(value)


def _decode_decimal(value: object) -> Decimal:
    if not isinstance(value, str):
        raise TypeError("encoded Decimal must be a string")
    try:
        decoded = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"invalid encoded Decimal: {value!r}") from exc
    if not decoded.is_finite():
        raise ValueError(f"decoded Decimal must be finite: {decoded!r}")
    return decoded


def encode_scalar(scalar: AttributeScalar) -> dict:
    """Encode one scalar with an explicit type tag."""
    if isinstance(scalar, NormalizedText):
        return {
            "kind": "normalized_text",
            "original": scalar.original,
            "display": scalar.display,
            "match_key": scalar.match_key,
        }

    if isinstance(scalar, Quantity):
        return {
            "kind": "quantity",
            "unit": scalar.unit.value,
            "amount": _encode_decimal(scalar.amount),
            "original_unit": scalar.original_unit,
        }

    if isinstance(scalar, AttributeMeasure):
        return {
            "kind": "attribute_measure",
            "unit": scalar.unit.value,
            "amount": _encode_decimal(scalar.amount),
            "original_unit": scalar.original_unit,
        }

    if isinstance(scalar, bool):
        return {"kind": "boolean", "value": scalar}

    if isinstance(scalar, CategoricalValue):
        return {
            "kind": "categorical",
            "vocabulary": scalar.vocabulary,
            "canonical": scalar.canonical,
            "original": scalar.original,
        }

    if isinstance(scalar, DisplayResolution):
        return {
            "kind": "display_resolution",
            "short_side_px": scalar.short_side_px,
            "long_side_px": scalar.long_side_px,
            "original": scalar.original,
        }

    if isinstance(scalar, Gtin):
        return {
            "kind": "gtin",
            "canonical": scalar.canonical,
            "original": scalar.original,
            "source_format": scalar.source_format.value,
        }

    if isinstance(scalar, Mpn):
        return {
            "kind": "mpn",
            "original": scalar.original,
            "manufacturer_key": scalar.manufacturer_key,
            "normalized": scalar.normalized,
        }

    if isinstance(scalar, Version):
        return {
            "kind": "version",
            "major": scalar.major,
            "minor": scalar.minor,
            "patch": scalar.patch,
        }

    if isinstance(scalar, OperatingSystem):
        return {
            "kind": "operating_system",
            "family": scalar.family.value,
            "version": encode_scalar(scalar.version) if scalar.version else None,
            "original": scalar.original,
        }

    raise TypeError(f"unsupported attribute scalar: {type(scalar).__name__}")


def decode_scalar(payload: object) -> AttributeScalar:
    """Decode one tagged scalar, rejecting unknown kinds and malformed fields."""
    if not isinstance(payload, dict):
        raise TypeError("encoded scalar must be an object")

    kind = payload.get("kind")

    if kind == "normalized_text":
        text = NormalizedText(payload["original"])
        if text.display != payload["display"] or text.match_key != payload["match_key"]:
            raise ValueError("encoded NormalizedText fields are inconsistent")
        return text

    if kind == "quantity":
        return Quantity(
            _decode_decimal(payload["amount"]),
            Unit(payload["unit"]),
            payload.get("original_unit"),
        )

    if kind == "attribute_measure":
        return AttributeMeasure(
            _decode_decimal(payload["amount"]),
            AttributeUnit(payload["unit"]),
            payload.get("original_unit"),
        )

    if kind == "boolean":
        value = payload.get("value")
        if not isinstance(value, bool):
            raise TypeError("encoded boolean must be a bool")
        return value

    if kind == "categorical":
        return CategoricalValue(
            payload["vocabulary"],
            payload["canonical"],
            payload.get("original", ""),
        )

    if kind == "display_resolution":
        return DisplayResolution(
            payload["short_side_px"],
            payload["long_side_px"],
            payload.get("original", ""),
        )

    if kind == "gtin":
        return Gtin(
            canonical=payload["canonical"],
            original=payload["original"],
            source_format=GtinFormat(payload["source_format"]),
        )

    if kind == "mpn":
        mpn = Mpn(payload["original"], payload.get("manufacturer_key"))
        if "normalized" in payload and payload["normalized"] != mpn.normalized:
            raise ValueError("encoded MPN normalized value is inconsistent")
        return mpn

    if kind == "version":
        return Version(
            payload["major"],
            payload.get("minor"),
            payload.get("patch"),
        )

    if kind == "operating_system":
        version_payload = payload.get("version")
        version = decode_scalar(version_payload) if version_payload else None
        if version is not None and not isinstance(version, Version):
            raise TypeError("operating system version must decode to Version")
        return OperatingSystem(
            OperatingSystemFamily(payload["family"]),
            version,
            payload.get("original", ""),
        )

    raise ValueError(f"unknown attribute codec kind: {kind!r}")


def encode_scalars(values: tuple[AttributeScalar, ...]) -> list[dict]:
    return [encode_scalar(value) for value in values]


def decode_scalars(
    payloads: object,
    *,
    codec_version: str = CODEC_VERSION,
) -> tuple[AttributeScalar, ...]:
    _require_version(codec_version)

    if not isinstance(payloads, (list, tuple)):
        raise TypeError("encoded scalars must be a list")
    return tuple(decode_scalar(payload) for payload in payloads)


def encode_attribute_value(value: AttributeValue) -> dict:
    """Encode a valid payload into its persistence fields."""
    if not isinstance(value, AttributeValue):
        raise TypeError("value must be an AttributeValue")

    return {
        "values": encode_scalars(value.values),
        "raw_text": list(value.raw_text),
        "is_complete": value.is_complete,
    }


def decode_attribute_value(
    key: AttributeKey,
    payload: object,
    *,
    codec_version: str = CODEC_VERSION,
) -> AttributeValue:
    """Reconstruct a valid payload without dropping any field."""
    if not isinstance(key, AttributeKey):
        raise TypeError("key must be an AttributeKey")
    if not isinstance(payload, dict):
        raise TypeError("encoded attribute value must be an object")

    values = decode_scalars(payload.get("values"), codec_version=codec_version)

    raw_text = payload.get("raw_text")
    if not isinstance(raw_text, (list, tuple)):
        raise TypeError("raw_text must be a list")
    for item in raw_text:
        if not isinstance(item, str):
            raise TypeError("raw_text items must be strings")

    is_complete = payload.get("is_complete")
    if not isinstance(is_complete, bool):
        raise TypeError("is_complete must be a bool")

    return AttributeValue(
        key,
        values,
        raw_text=tuple(raw_text),
        is_complete=is_complete,
    )


def encode_invalid_attribute_value(value: InvalidAttributeValue) -> dict:
    if not isinstance(value, InvalidAttributeValue):
        raise TypeError("value must be an InvalidAttributeValue")
    return {"raw_text": value.raw_text, "reason": value.reason}


def decode_invalid_attribute_value(
    key: AttributeKey,
    payload: object,
) -> InvalidAttributeValue:
    if not isinstance(key, AttributeKey):
        raise TypeError("key must be an AttributeKey")
    if not isinstance(payload, dict):
        raise TypeError("encoded invalid attribute value must be an object")

    return InvalidAttributeValue(
        key,
        payload.get("raw_text"),
        payload.get("reason"),
    )


def canonical_json(payload: object) -> str:
    """Deterministic JSON used for hashing inputs."""
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
