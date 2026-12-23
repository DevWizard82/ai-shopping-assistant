from decimal import Decimal

import pytest

from app.domain.normalization.attribute_codec import (
    CODEC_VERSION,
    canonical_json,
    decode_attribute_value,
    decode_invalid_attribute_value,
    decode_scalar,
    decode_scalars,
    encode_attribute_value,
    encode_invalid_attribute_value,
    encode_scalar,
    encode_scalars,
)
from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeMeasure,
    AttributeUnit,
    AttributeValue,
    CategoricalValue,
    DisplayResolution,
    InvalidAttributeValue,
    OperatingSystem,
    Version,
)
from app.domain.normalization.identifiers import Gtin, Mpn
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit

KEY = AttributeKey("test.value")

SCALARS = [
    NormalizedText("  iPhone 15+ "),
    Quantity(Decimal("256.00"), Unit.GB, "Go"),
    AttributeMeasure(Decimal("2.4"), AttributeUnit.GHZ, "GHz"),
    True,
    False,
    CategoricalValue("color", "black", "Noir"),
    DisplayResolution.from_axes(2400, 1080, "2400 x 1080"),
    Gtin.parse("4006381333931"),
    Mpn("sm-s938b", "Samsung"),
    Version(5, 3),
    OperatingSystem("android", Version(15), "Android 15"),
]


@pytest.mark.parametrize("scalar", SCALARS)
def test_every_supported_scalar_round_trips(scalar):
    assert decode_scalar(encode_scalar(scalar)) == scalar


def test_decimal_scale_is_preserved_losslessly():
    one = Quantity(Decimal(1), Unit.GB)
    one_point_zero = Quantity(Decimal("1.0"), Unit.GB)
    one_point_zero_zero = Quantity(Decimal("1.00"), Unit.GB)

    encoded = [
        encode_scalar(value)["amount"]
        for value in (one, one_point_zero, one_point_zero_zero)
    ]
    assert encoded == ["1", "1.0", "1.00"]

    decoded = [
        decode_scalar(encode_scalar(value)).amount
        for value in (one, one_point_zero, one_point_zero_zero)
    ]
    assert [value.as_tuple().exponent for value in decoded] == [0, -1, -2]
    assert decoded[0] == decoded[1] == decoded[2]


def test_exponent_notation_round_trips():
    value = Quantity(Decimal("1E+3"), Unit.MB)
    assert decode_scalar(encode_scalar(value)).amount == Decimal("1E+3")


def test_attribute_value_round_trips_all_fields():
    value = AttributeValue(
        KEY,
        (NormalizedText("Black"), Version(5, 0, 0)),
        raw_text=("Noir", "Black"),
        is_complete=True,
    )

    decoded = decode_attribute_value(KEY, encode_attribute_value(value))

    assert decoded == value
    assert decoded.raw_text == ("Noir", "Black")
    assert decoded.is_complete is True


def test_invalid_attribute_value_round_trips_single_raw_string():
    value = InvalidAttributeValue(KEY, "256 XB", "unknown_unit")

    payload = encode_invalid_attribute_value(value)
    assert payload == {"raw_text": "256 XB", "reason": "unknown_unit"}
    assert decode_invalid_attribute_value(KEY, payload) == value


def test_scalar_list_round_trip_and_version_check():
    payload = encode_scalars(tuple(SCALARS))

    assert decode_scalars(payload, codec_version=CODEC_VERSION) == tuple(SCALARS)

    with pytest.raises(ValueError, match="unsupported"):
        decode_scalars(payload, codec_version="999")


def test_unknown_kind_is_rejected():
    with pytest.raises(ValueError, match="unknown attribute codec kind"):
        decode_scalar({"kind": "martian_unit"})


@pytest.mark.parametrize(
    "payload",
    [
        None,
        "text",
        [],
        {},
        {"kind": "boolean", "value": "true"},
        {"kind": "normalized_text", "original": "x"},
        {"kind": "version", "major": True},
    ],
)
def test_malformed_payloads_are_rejected(payload):
    with pytest.raises((KeyError, TypeError, ValueError)):
        decode_scalar(payload)


def test_mpn_normalized_mismatch_is_rejected():
    payload = encode_scalar(Mpn("SM-S938B", "samsung"))
    payload["normalized"] = "WRONG"

    with pytest.raises(ValueError, match="inconsistent"):
        decode_scalar(payload)


def test_encoding_is_deterministic():
    scalar = Quantity(Decimal("1.0"), Unit.GiB, "Gio")

    assert canonical_json(encode_scalar(scalar)) == canonical_json(
        encode_scalar(scalar)
    )
    assert canonical_json({"b": 1, "a": 2}) == '{"a":2,"b":1}'
