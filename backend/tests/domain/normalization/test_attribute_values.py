from dataclasses import FrozenInstanceError
from decimal import Decimal, Inexact, Rounded, getcontext, localcontext
from typing import get_args

import pytest

from app.domain.normalization.attribute_values import (
    AttributeDimensionMismatchError,
    AttributeKey,
    AttributeMeasure,
    AttributeObservation,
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
from app.domain.normalization.identifiers import Gtin, Mpn
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit
from app.domain.normalization.values import (
    Evidence,
    Provenanced,
    SourceKind,
    SourceRef,
    ValueState,
)


def make_source(field: str = "title") -> SourceRef:
    return SourceRef(kind=SourceKind.LISTING_TITLE, field=field)


KEY = AttributeKey("test.attribute")


# --- AttributeKey ---------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    ["storage", "display.refresh_rate", "a1_b.c2", "x"],
)
def test_attribute_key_accepts_dotted_lowercase_segments(value):
    assert AttributeKey(value).value == value


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "Storage",
        " storage",
        "storage ",
        "storage.",
        ".storage",
        "storage..x",
        "1storage",
        "storage-x",
        "storage x",
        None,
        5,
    ],
)
def test_attribute_key_rejects_invalid_values(value):
    with pytest.raises((TypeError, ValueError)):
        AttributeKey(value)


# --- Version --------------------------------------------------------------


def test_version_trailing_zeros_are_canonical():
    five = Version(5)

    assert five == Version(5, 0) == Version(5, 0, 0)
    assert hash(five) == hash(Version(5, 0, 0))
    assert Version(5, 0, 0).minor is None
    assert Version(5, 0, 0).patch is None


def test_version_keeps_non_trailing_components():
    assert Version(5, 1, 0) == Version(5, 1)
    assert Version(5, 0, 1) != Version(5, 1)
    assert str(Version(5, 0, 1)) == "5.0.1"


@pytest.mark.parametrize(
    ("major", "minor", "patch"),
    [(0, None, None), (-1, None, None), (5, -1, None), (5, -1, 0)],
)
def test_version_rejects_invalid_numbers(major, minor, patch):
    with pytest.raises(ValueError):
        Version(major, minor, patch)


def test_version_rejects_patch_without_minor():
    with pytest.raises(ValueError, match="patch requires minor"):
        Version(5, None, 1)


@pytest.mark.parametrize(
    ("major", "minor", "patch"),
    [(True, None, None), (5, False, None), (5, 1, 1.5), (1.5, None, None)],
)
def test_version_rejects_non_integer_components(major, minor, patch):
    with pytest.raises(TypeError):
        Version(major, minor, patch)


# --- OperatingSystem ------------------------------------------------------


def test_operating_system_equality_ignores_original():
    first = OperatingSystem("android", Version(15), "Android 15")
    second = OperatingSystem(
        OperatingSystemFamily.ANDROID,
        Version(15, 0),
        "android 15.0",
    )

    assert first == second
    assert hash(first) == hash(second)
    assert first.original == "Android 15"


def test_operating_system_differences_are_meaningful():
    assert OperatingSystem("android") != OperatingSystem("ios")
    assert OperatingSystem("android", Version(15)) != OperatingSystem(
        "android", Version(16)
    )


@pytest.mark.parametrize("family", ["Android", "windows", "", None])
def test_operating_system_rejects_invalid_family(family):
    with pytest.raises((TypeError, ValueError)):
        OperatingSystem(family)


def test_operating_system_rejects_invalid_version_and_original():
    with pytest.raises(TypeError, match="Version"):
        OperatingSystem("android", "15")

    with pytest.raises(TypeError, match="original"):
        OperatingSystem("android", None, 5)


# --- DisplayResolution ----------------------------------------------------


def test_display_resolution_is_orientation_independent():
    portrait = DisplayResolution.from_axes(1080, 2400, "1080 x 2400")
    landscape = DisplayResolution.from_axes(2400, 1080, "2400×1080")

    assert portrait == landscape
    assert hash(portrait) == hash(landscape)
    assert (portrait.short_side_px, portrait.long_side_px) == (1080, 2400)
    assert portrait.original == "1080 x 2400"
    assert landscape.original == "2400×1080"


def test_display_resolution_different_panels_are_not_equal():
    assert DisplayResolution.from_axes(1080, 2400) != DisplayResolution.from_axes(
        1080, 1920
    )


@pytest.mark.parametrize(
    ("first", "second"),
    [(0, 100), (-1, 100), (True, 100), (1.5, 100), (100, 50)],
)
def test_display_resolution_rejects_invalid_dimensions(first, second):
    with pytest.raises((TypeError, ValueError)):
        DisplayResolution(first, second)


# --- CategoricalValue -----------------------------------------------------


def test_categorical_value_equality_ignores_original():
    first = CategoricalValue("color", "black", "Noir")
    second = CategoricalValue("color", "black", "Black")

    assert first == second
    assert hash(first) == hash(second)
    assert first.original == "Noir"


def test_categorical_value_distinguishes_vocabulary_and_term():
    assert CategoricalValue("color", "black") != CategoricalValue("color", "white")
    assert CategoricalValue("color", "black") != CategoricalValue("finish", "black")


@pytest.mark.parametrize(
    ("vocabulary", "canonical"),
    [("", "black"), ("color", ""), ("   ", "black")],
)
def test_categorical_value_rejects_empty_terms(vocabulary, canonical):
    with pytest.raises(ValueError):
        CategoricalValue(vocabulary, canonical)


# --- AttributeMeasure -----------------------------------------------------


@pytest.mark.parametrize(
    ("amount", "unit", "target", "expected"),
    [
        (Decimal(1), AttributeUnit.KG, AttributeUnit.G, Decimal(1000)),
        (Decimal("0.2"), AttributeUnit.KG, AttributeUnit.G, Decimal(200)),
        (Decimal("0.1"), AttributeUnit.KG, AttributeUnit.G, Decimal(100)),
        (Decimal("2.4"), AttributeUnit.GHZ, AttributeUnit.MHZ, Decimal(2400)),
        (Decimal(2400), AttributeUnit.MHZ, AttributeUnit.GHZ, Decimal("2.4")),
        (Decimal(5000), AttributeUnit.MAH, AttributeUnit.AH, Decimal(5)),
        (Decimal(1), AttributeUnit.KW, AttributeUnit.W, Decimal(1000)),
    ],
)
def test_attribute_measure_converts_exactly(amount, unit, target, expected):
    result = AttributeMeasure(amount, unit).to(target)

    assert result.amount == expected
    assert result.unit is target


def test_attribute_measure_original_unit_is_metadata():
    first = AttributeMeasure(Decimal(1), AttributeUnit.G, "gramme")
    second = AttributeMeasure(Decimal(1), AttributeUnit.G, "g")

    assert first == second
    assert hash(first) == hash(second)
    assert first.original_unit == "gramme"


def test_attribute_measure_rejects_cross_dimension_conversion():
    with pytest.raises(AttributeDimensionMismatchError):
        AttributeMeasure(Decimal(1), AttributeUnit.G).to(AttributeUnit.HZ)


@pytest.mark.parametrize(
    "amount",
    [
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
        1.0,
        True,
        1,
    ],
)
def test_attribute_measure_rejects_invalid_amounts(amount):
    with pytest.raises((TypeError, ValueError)):
        AttributeMeasure(amount, AttributeUnit.G)


def test_attribute_measure_rejects_data_and_length_units():
    with pytest.raises(ValueError, match="attribute unit"):
        AttributeMeasure(Decimal(1), "GB")

    with pytest.raises(ValueError, match="attribute unit"):
        AttributeMeasure(Decimal(1), "mm")


def test_attribute_measure_and_quantity_units_are_disjoint():
    attribute_symbols = {unit.value for unit in AttributeUnit}
    quantity_symbols = {unit.value for unit in Unit}

    assert attribute_symbols.isdisjoint(quantity_symbols)


def test_attribute_measure_allows_zero_and_negative_amounts():
    assert AttributeMeasure(Decimal(0), AttributeUnit.G).amount == Decimal(0)
    assert AttributeMeasure(Decimal(-1), AttributeUnit.G).amount == Decimal(-1)


def test_attribute_measure_is_context_independent():
    outer_precision = getcontext().prec

    with localcontext() as context:
        context.prec = 3
        context.traps[Inexact] = True
        context.traps[Rounded] = True
        before = (context.prec, context.flags.copy())

        result = AttributeMeasure(Decimal("2.4"), AttributeUnit.GHZ).to(
            AttributeUnit.MHZ
        )

        after = (context.prec, context.flags.copy())

    assert result.amount == Decimal(2400)
    assert after == before
    assert getcontext().prec == outer_precision


# --- AttributeValue -------------------------------------------------------

_SCALARS = [
    NormalizedText("256 GB"),
    Quantity(Decimal(256), Unit.GB),
    AttributeMeasure(Decimal(2400), AttributeUnit.MHZ),
    True,
    CategoricalValue("color", "black", "Noir"),
    DisplayResolution.from_axes(1080, 2400, "1080x2400"),
    Gtin.parse("4006381333931"),
    Mpn("SM-S938B", "samsung"),
    Version(5, 3),
    OperatingSystem("android", Version(15), "Android 15"),
]


@pytest.mark.parametrize("scalar", _SCALARS)
def test_attribute_value_accepts_every_scalar(scalar):
    value = AttributeValue(KEY, (scalar,))

    assert value.values == (scalar,)


@pytest.mark.parametrize(
    "scalar",
    ["text", 5, 1.5, Decimal(1), None, ["x"], {"a": 1}, object()],
)
def test_attribute_value_rejects_unsupported_scalars(scalar):
    with pytest.raises(TypeError, match="attribute scalar"):
        AttributeValue(KEY, (scalar,))


def test_attribute_value_rejects_empty_values():
    with pytest.raises(ValueError, match="empty"):
        AttributeValue(KEY, ())


def test_attribute_value_requires_an_attribute_key():
    with pytest.raises(TypeError, match="AttributeKey"):
        AttributeValue("storage", (Version(5),))


def test_attribute_value_deduplicates_equal_scalars():
    value = AttributeValue(KEY, (Version(5), Version(5, 0), Version(6)))

    assert value.values == (Version(5), Version(6))


def test_attribute_value_raw_text_and_completeness_are_metadata():
    first = AttributeValue(
        KEY,
        (Version(5),),
        raw_text=["5.0", "five"],
        is_complete=True,
    )
    second = AttributeValue(KEY, (Version(5),), raw_text=("other",))

    assert first.raw_text == ("5.0", "five")
    assert first == second
    assert hash(first) == hash(second)


def test_attribute_value_rejects_invalid_metadata():
    with pytest.raises(TypeError, match="raw_text"):
        AttributeValue(KEY, (Version(5),), raw_text=(5,))

    with pytest.raises(TypeError, match="is_complete"):
        AttributeValue(KEY, (Version(5),), is_complete=1)


def test_attribute_value_is_frozen_and_slotted():
    value = AttributeValue(KEY, (Version(5),))

    with pytest.raises(FrozenInstanceError):
        value.key = AttributeKey("other")

    with pytest.raises((AttributeError, TypeError)):
        value.extra = "nope"


# --- InvalidAttributeValue and observation union --------------------------


def test_invalid_attribute_value_preserves_input_and_reason():
    invalid = InvalidAttributeValue(KEY, "256 XB", "unknown_unit")

    assert invalid.key == KEY
    assert invalid.raw_text == "256 XB"
    assert invalid.reason == "unknown_unit"


@pytest.mark.parametrize(
    ("key", "raw_text", "reason"),
    [
        ("storage", "x", "unknown_unit"),
        (KEY, 5, "unknown_unit"),
        (KEY, "x", ""),
        (KEY, "x", "   "),
    ],
)
def test_invalid_attribute_value_rejects_invalid_fields(key, raw_text, reason):
    with pytest.raises((TypeError, ValueError)):
        InvalidAttributeValue(key, raw_text, reason)


def test_observation_alias_covers_valid_and_invalid_values():
    members = set(get_args(AttributeObservation.__value__))

    assert members == {AttributeValue, InvalidAttributeValue}


def test_scalar_alias_excludes_plain_text_and_integers():
    members = set(get_args(AttributeScalar.__value__))

    assert bool in members
    assert NormalizedText in members
    assert str not in members
    assert int not in members


# --- Provenance integration ----------------------------------------------


def test_valid_and_invalid_observations_coexist():
    valid = AttributeValue(KEY, (Quantity(Decimal(256), Unit.GB),))
    invalid = InvalidAttributeValue(KEY, "256 XB", "unknown_unit")

    resolution = Provenanced(
        evidence=(
            Evidence(
                value=invalid,
                state=ValueState.UNKNOWN,
                source=make_source("title"),
            ),
            Evidence(
                value=valid,
                state=ValueState.EXTRACTED,
                source=make_source("description"),
            ),
        )
    )

    assert resolution.value == valid
    assert resolution.state is ValueState.EXTRACTED
    assert len(resolution.evidence) == 2


def test_only_invalid_observations_resolve_unknown():
    invalid = InvalidAttributeValue(KEY, "256 XB", "unknown_unit")

    resolution = Provenanced(
        evidence=(
            Evidence(
                value=invalid,
                state=ValueState.UNKNOWN,
                source=make_source(),
            ),
        )
    )

    assert resolution.value is None
    assert resolution.state is ValueState.UNKNOWN


def test_manual_observation_wins_but_conflict_is_retained():
    manual = AttributeValue(KEY, (Version(5),))
    extracted = AttributeValue(KEY, (Version(6),))

    resolution = Provenanced(
        evidence=(
            Evidence(
                value=extracted,
                state=ValueState.EXTRACTED,
                source=make_source("title"),
            ),
            Evidence(
                value=manual,
                state=ValueState.MANUAL,
                source=make_source("manual"),
            ),
        )
    )

    assert resolution.value == manual
    assert resolution.state is ValueState.CONFLICTING
    assert resolution.disagreements[0].value == extracted


def test_same_priority_valid_disagreement_has_no_winner():
    first = AttributeValue(KEY, (Version(5),))
    second = AttributeValue(KEY, (Version(6),))

    resolution = Provenanced(
        evidence=(
            Evidence(
                value=first,
                state=ValueState.EXPLICIT,
                source=make_source("a"),
            ),
            Evidence(
                value=second,
                state=ValueState.EXPLICIT,
                source=make_source("b"),
            ),
        )
    )

    assert resolution.value is None
    assert resolution.state is ValueState.CONFLICTING


# --- Deep immutability ----------------------------------------------------


def _immutability_samples():
    return [
        AttributeKey("storage"),
        Version(5, 3),
        OperatingSystem("android", Version(15), "Android 15"),
        CategoricalValue("color", "black", "Noir"),
        DisplayResolution.from_axes(1080, 2400, "1080x2400"),
        AttributeMeasure(Decimal("2.4"), AttributeUnit.GHZ, "GHz"),
        AttributeValue(KEY, (Version(5),), raw_text=("5.0",), is_complete=True),
        InvalidAttributeValue(KEY, "256 XB", "unknown_unit"),
    ]


@pytest.mark.parametrize("value", _immutability_samples())
def test_attribute_values_satisfy_the_a22_immutability_contract(value):
    evidence = Evidence(
        value=value,
        state=ValueState.EXPLICIT,
        source=make_source(),
    )

    assert evidence.value is value


@pytest.mark.parametrize(
    ("value", "attribute"),
    [
        (Version(5, 3), "minor"),
        (OperatingSystem("android"), "version"),
        (CategoricalValue("color", "black"), "canonical"),
        (DisplayResolution.from_axes(1080, 2400), "short_side_px"),
        (AttributeMeasure(Decimal(1), AttributeUnit.G), "unit"),
        (AttributeValue(KEY, (Version(5),)), "key"),
        (InvalidAttributeValue(KEY, "x", "reason"), "reason"),
    ],
)
def test_attribute_values_are_frozen(value, attribute):
    with pytest.raises(FrozenInstanceError):
        setattr(value, attribute, None)


@pytest.mark.parametrize(
    "value",
    [
        Version(5, 3),
        OperatingSystem("android"),
        AttributeMeasure(Decimal(1), AttributeUnit.G),
        AttributeValue(KEY, (Version(5),)),
    ],
)
def test_attribute_values_are_slotted(value):
    with pytest.raises((AttributeError, TypeError)):
        value.extra = "nope"
