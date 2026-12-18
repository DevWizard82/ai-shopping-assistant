from dataclasses import FrozenInstanceError, fields
from decimal import Decimal, Inexact, Rounded, getcontext, localcontext
from fractions import Fraction

import pytest

from app.domain.normalization.units import (
    MAX_CONVERSION_PRECISION,
    ConversionResult,
    Dimension,
    DimensionMismatchError,
    InexactConversionError,
    Quantity,
    RoundingMode,
    Unit,
    UnknownUnit,
    _round_fraction,
    parse_unit,
)
from app.domain.normalization.values import (
    Evidence,
    SourceKind,
    SourceRef,
    ValueState,
)


def make_source() -> SourceRef:
    return SourceRef(kind=SourceKind.LISTING_TITLE, field="title")


# --- Exact unit factors ---------------------------------------------------


@pytest.mark.parametrize(
    ("unit", "expected"),
    [
        (Unit.B, Decimal(1)),
        (Unit.KB, Decimal(1000)),
        (Unit.MB, Decimal(1000000)),
        (Unit.GB, Decimal(1000000000)),
        (Unit.TB, Decimal(1000000000000)),
        (Unit.KiB, Decimal(1024)),
        (Unit.MiB, Decimal(1048576)),
        (Unit.GiB, Decimal(1073741824)),
        (Unit.TiB, Decimal(1099511627776)),
    ],
)
def test_every_data_unit_has_its_exact_byte_factor(unit, expected):
    result = Quantity(Decimal(1), unit).to(Unit.B)

    assert result.exact is True
    assert result.quantity.amount == expected
    assert result.quantity.unit is Unit.B
    assert result.precision is None
    assert result.rounding is None


@pytest.mark.parametrize(
    ("unit", "expected"),
    [
        (Unit.MM, Decimal(1)),
        (Unit.CM, Decimal(10)),
        (Unit.M, Decimal(1000)),
        (Unit.INCH, Decimal("25.4")),
    ],
)
def test_every_length_unit_has_its_exact_millimetre_factor(unit, expected):
    result = Quantity(Decimal(1), unit).to(Unit.MM)

    assert result.exact is True
    assert result.quantity.amount == expected


# --- Aliases --------------------------------------------------------------


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("B", Unit.B),
        ("o", Unit.B),
        ("KB", Unit.KB),
        ("MB", Unit.MB),
        ("GB", Unit.GB),
        ("TB", Unit.TB),
        ("KiB", Unit.KiB),
        ("MiB", Unit.MiB),
        ("GiB", Unit.GiB),
        ("TiB", Unit.TiB),
        ("Ko", Unit.KB),
        ("Mo", Unit.MB),
        ("Go", Unit.GB),
        ("To", Unit.TB),
        ("Kio", Unit.KiB),
        ("Mio", Unit.MiB),
        ("Gio", Unit.GiB),
        ("Tio", Unit.TiB),
        ("ko", Unit.KB),
        ("mo", Unit.MB),
        ("go", Unit.GB),
        ("to", Unit.TB),
        ("kio", Unit.KiB),
        ("mio", Unit.MiB),
        ("gio", Unit.GiB),
        ("tio", Unit.TiB),
        ("mm", Unit.MM),
        ("cm", Unit.CM),
        ("m", Unit.M),
        ("in", Unit.INCH),
        ("inch", Unit.INCH),
    ],
)
def test_parse_unit_supports_every_approved_alias(token, expected):
    assert parse_unit(token) is expected


def test_parse_unit_trims_surrounding_whitespace():
    assert parse_unit("  GB  ") is Unit.GB


@pytest.mark.parametrize("symbol", ['"', "″"])
def test_inch_symbols_require_an_explicit_length_dimension(symbol):
    unknown = parse_unit(symbol)

    assert isinstance(unknown, UnknownUnit)
    assert unknown.reason == "ambiguous_symbol_requires_dimension"
    assert parse_unit(symbol, dimension=Dimension.LENGTH) is Unit.INCH


def test_feet_symbol_is_never_interpreted():
    unknown = parse_unit("'")

    assert isinstance(unknown, UnknownUnit)
    assert unknown.reason == "feet_not_supported"


@pytest.mark.parametrize(
    "token", ["b", "Kb", "Mb", "Gb", "Tb", "kb", "mb", "gb", "kib"]
)
def test_bit_like_tokens_are_never_interpreted_as_bytes(token):
    unknown = parse_unit(token)

    assert isinstance(unknown, UnknownUnit)
    assert unknown.reason == "bit_units_not_supported"


@pytest.mark.parametrize("token", ["K", "M", "G", "T"])
def test_bare_scale_letters_remain_ambiguous(token):
    unknown = parse_unit(token)

    assert isinstance(unknown, UnknownUnit)
    assert unknown.reason == "ambiguous_unit"


def test_non_unit_words_ending_in_b_are_not_reported_as_bit_units():
    unknown = parse_unit("club")

    assert isinstance(unknown, UnknownUnit)
    assert unknown.reason == "unsupported_unit"


def test_byte_symbols_are_not_mistaken_for_bits():
    assert parse_unit("B") is Unit.B
    assert parse_unit("MB") is Unit.MB
    assert parse_unit("KiB") is Unit.KiB


@pytest.mark.parametrize("token", ["xyz", "GO", "MO", "O", "kB"])
def test_unrecognized_tokens_are_reported_not_guessed(token):
    unknown = parse_unit(token)

    assert isinstance(unknown, UnknownUnit)
    assert unknown.reason == "unsupported_unit"
    assert unknown.original_unit == token


@pytest.mark.parametrize("token", ["", "   ", None, 5])
def test_parse_unit_rejects_invalid_tokens(token):
    with pytest.raises((TypeError, ValueError)):
        parse_unit(token)


def test_parse_unit_passes_amount_text_to_unknown_unit():
    unknown = parse_unit("Mb", amount_text="512")

    assert unknown.amount_text == "512"


def test_unknown_unit_owns_no_source_reference():
    assert "source" not in {item.name for item in fields(UnknownUnit)}


@pytest.mark.parametrize(
    ("amount_text", "original_unit", "reason"),
    [
        ("1", "", "unsupported_unit"),
        ("1", "Go", ""),
        (5, "Go", "unsupported_unit"),
        ("1", 5, "unsupported_unit"),
    ],
)
def test_unknown_unit_validates_its_fields(amount_text, original_unit, reason):
    with pytest.raises((TypeError, ValueError)):
        UnknownUnit(amount_text, original_unit, reason)


# --- Decimal / binary and length conversions ------------------------------


def test_gb_to_gib_is_exact():
    result = Quantity(Decimal(1), Unit.GB).to(Unit.GiB)

    assert result.exact is True
    assert result.quantity.amount == Decimal("0.931322574615478515625")
    assert result.precision is None
    assert result.rounding is None


def test_gib_to_gb_is_exact():
    result = Quantity(Decimal(1), Unit.GiB).to(Unit.GB)

    assert result.exact is True
    assert result.quantity.amount == Decimal("1.073741824")


def test_tb_to_tib_is_exact():
    result = Quantity(Decimal(1), Unit.TB).to(Unit.TiB)

    assert result.exact is True
    assert result.quantity.to(Unit.B).quantity.amount == Decimal(10**12)


def test_gb_and_gib_are_distinct_units():
    assert Quantity(Decimal(1), Unit.GB) != Quantity(Decimal(1), Unit.GiB)


def test_inch_to_millimetre_is_exact():
    result = Quantity(Decimal(1), Unit.INCH).to(Unit.MM)

    assert result.exact is True
    assert result.quantity.amount == Decimal("25.4")


def test_mm_to_inch_is_inexact_and_raises_without_precision():
    with pytest.raises(InexactConversionError):
        Quantity(Decimal(1), Unit.MM).to(Unit.INCH)


def test_mm_to_inch_rounds_once_with_explicit_precision():
    result = Quantity(Decimal(1), Unit.MM).to(Unit.INCH, precision=6)

    assert result.exact is False
    assert result.quantity.amount == Decimal("0.039370")
    assert result.quantity.unit is Unit.INCH
    assert result.precision == 6
    assert result.rounding is RoundingMode.HALF_UP


def test_conversion_drops_source_notation():
    result = Quantity(Decimal(1), Unit.GB, "Go").to(Unit.MB)

    assert result.quantity.original_unit is None


# --- Rounding -------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "precision", "rounding", "expected"),
    [
        (Fraction(1, 2), 0, RoundingMode.HALF_UP, Decimal(1)),
        (Fraction(1, 2), 0, RoundingMode.HALF_EVEN, Decimal(0)),
        (Fraction(1, 2), 0, RoundingMode.DOWN, Decimal(0)),
        (Fraction(1, 2), 0, RoundingMode.UP, Decimal(1)),
        (Fraction(3, 2), 0, RoundingMode.HALF_EVEN, Decimal(2)),
        (Fraction(5, 2), 0, RoundingMode.HALF_EVEN, Decimal(2)),
        (Fraction(-1, 2), 0, RoundingMode.HALF_UP, Decimal(-1)),
        (Fraction(-1, 2), 0, RoundingMode.HALF_EVEN, Decimal(0)),
        (Fraction(-1, 2), 0, RoundingMode.DOWN, Decimal(0)),
        (Fraction(-1, 2), 0, RoundingMode.UP, Decimal(-1)),
        (Fraction(-3, 2), 0, RoundingMode.HALF_EVEN, Decimal(-2)),
        (Fraction(-5, 2), 0, RoundingMode.HALF_EVEN, Decimal(-2)),
        (Fraction(1, 8), 2, RoundingMode.HALF_UP, Decimal("0.13")),
        (Fraction(1, 8), 2, RoundingMode.HALF_EVEN, Decimal("0.12")),
        (Fraction(1234, 1000), 2, RoundingMode.UP, Decimal("1.24")),
    ],
)
def test_round_fraction_halfway_and_direction_cases(
    value, precision, rounding, expected
):
    assert _round_fraction(value, precision, rounding) == expected


@pytest.mark.parametrize(
    ("rounding", "positive", "negative"),
    [
        (RoundingMode.HALF_UP, "0.039370", "-0.039370"),
        (RoundingMode.HALF_EVEN, "0.039370", "-0.039370"),
        (RoundingMode.DOWN, "0.039370", "-0.039370"),
        (RoundingMode.UP, "0.039371", "-0.039371"),
    ],
)
def test_rounding_modes_on_a_public_inexact_conversion(rounding, positive, negative):
    positive_result = Quantity(Decimal(1), Unit.MM).to(
        Unit.INCH, precision=6, rounding=rounding
    )
    negative_result = Quantity(Decimal(-1), Unit.MM).to(
        Unit.INCH, precision=6, rounding=rounding
    )

    assert positive_result.quantity.amount == Decimal(positive)
    assert negative_result.quantity.amount == Decimal(negative)
    assert positive_result.rounding is rounding
    assert negative_result.rounding is rounding


# --- Precision validation -------------------------------------------------


@pytest.mark.parametrize("precision", [0, MAX_CONVERSION_PRECISION])
def test_precision_boundaries_are_accepted(precision):
    result = Quantity(Decimal(1), Unit.MM).to(Unit.INCH, precision=precision)

    assert result.exact is False
    assert result.precision == precision


@pytest.mark.parametrize("precision", [-1, MAX_CONVERSION_PRECISION + 1])
def test_precision_outside_the_range_is_rejected(precision):
    with pytest.raises(ValueError, match="precision"):
        Quantity(Decimal(1), Unit.MM).to(Unit.INCH, precision=precision)


@pytest.mark.parametrize("precision", [True, False, 1.5, "2"])
def test_precision_types_are_rejected(precision):
    with pytest.raises(TypeError, match="precision"):
        Quantity(Decimal(1), Unit.MM).to(Unit.INCH, precision=precision)


def test_explicit_precision_does_not_round_an_exact_conversion():
    result = Quantity(Decimal(1), Unit.GB).to(Unit.MB, precision=0)

    assert result.exact is True
    assert result.quantity.amount == Decimal(1000)
    assert result.precision is None
    assert result.rounding is None


# --- Validation -----------------------------------------------------------


def test_dimension_mismatch_is_rejected():
    with pytest.raises(DimensionMismatchError, match="data.*length"):
        Quantity(Decimal(1), Unit.GB).to(Unit.MM)


@pytest.mark.parametrize("amount", [1.0, 0.0, 1, True])
def test_amount_must_be_a_decimal(amount):
    with pytest.raises(TypeError, match="amount"):
        Quantity(amount, Unit.GB)


@pytest.mark.parametrize(
    "amount",
    [Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")],
)
def test_amount_must_be_finite(amount):
    with pytest.raises(ValueError, match="finite"):
        Quantity(amount, Unit.GB)


def test_quantity_validates_unit_and_original_unit():
    with pytest.raises(ValueError, match="unit"):
        Quantity(Decimal(1), "XB")

    with pytest.raises(TypeError, match="original_unit"):
        Quantity(Decimal(1), Unit.GB, 5)


def test_zero_and_negative_quantities_are_allowed():
    assert Quantity(Decimal(0), Unit.GB).amount == Decimal(0)
    assert Quantity(Decimal(-1), Unit.GB).amount == Decimal(-1)


# --- Equality and hashing -------------------------------------------------


def test_original_unit_is_excluded_from_equality_and_hash():
    first = Quantity(Decimal(512), Unit.GB, "Go")
    second = Quantity(Decimal(512), Unit.GB, "GB")

    assert first == second
    assert hash(first) == hash(second)
    assert first != Quantity(Decimal(512), Unit.GiB, "Gio")


def test_numeric_decimal_equality():
    assert Quantity(Decimal("1.0"), Unit.GB) == Quantity(Decimal("1.00"), Unit.GB)


# --- ConversionResult invariants -----------------------------------------


def test_conversion_result_invariants():
    quantity = Quantity(Decimal(1), Unit.GB)

    assert ConversionResult(quantity=quantity, exact=True).exact is True

    with pytest.raises(ValueError, match="exact result"):
        ConversionResult(quantity=quantity, exact=True, precision=2)

    with pytest.raises(ValueError, match="exact result"):
        ConversionResult(quantity=quantity, exact=True, rounding=RoundingMode.HALF_UP)

    with pytest.raises(ValueError, match="precision"):
        ConversionResult(quantity=quantity, exact=False)

    with pytest.raises(ValueError, match="rounding"):
        ConversionResult(quantity=quantity, exact=False, precision=2)

    with pytest.raises(TypeError, match="exact"):
        ConversionResult(quantity=quantity, exact=1)

    with pytest.raises(ValueError, match="original_unit"):
        ConversionResult(
            quantity=Quantity(Decimal(1), Unit.GB, "Go"),
            exact=True,
        )

    rounded = ConversionResult(
        quantity=quantity,
        exact=False,
        precision=2,
        rounding="half_up",
    )
    assert rounded.rounding is RoundingMode.HALF_UP


# --- Context independence -------------------------------------------------


def test_conversion_does_not_depend_on_the_ambient_decimal_context():
    outer_precision = getcontext().prec

    with localcontext() as context:
        context.prec = 3
        context.traps[Inexact] = True
        context.traps[Rounded] = True
        before = (context.prec, context.flags.copy())

        exact = Quantity(Decimal(1), Unit.GB).to(Unit.GiB)
        rounded = Quantity(Decimal(1), Unit.MM).to(Unit.INCH, precision=6)

        after = (context.prec, context.flags.copy())

    assert exact.quantity.amount == Decimal("0.931322574615478515625")
    assert rounded.quantity.amount == Decimal("0.039370")
    assert after == before
    assert getcontext().prec == outer_precision


# --- Immutability ---------------------------------------------------------


def _immutability_samples():
    quantity = Quantity(Decimal("1.5"), Unit.GB, "Go")
    unknown = UnknownUnit("1.5", "Go", "unsupported_unit")
    result = ConversionResult(quantity=Quantity(Decimal(1), Unit.MB), exact=True)
    return [
        quantity,
        unknown,
        result,
        Dimension.DATA,
        Unit.GB,
        RoundingMode.HALF_UP,
    ]


@pytest.mark.parametrize("value", _immutability_samples())
def test_unit_objects_satisfy_the_a22_immutability_contract(value):
    evidence = Evidence(
        value=value,
        state=ValueState.EXPLICIT,
        source=make_source(),
    )

    assert evidence.value is value


def test_quantity_is_frozen_and_slotted():
    quantity = Quantity(Decimal(1), Unit.GB)

    with pytest.raises(FrozenInstanceError):
        quantity.amount = Decimal(2)

    # A slotted frozen dataclass rejects unknown attributes (the exact
    # exception raised by the generated __setattr__ is TypeError).
    with pytest.raises((AttributeError, TypeError)):
        quantity.extra = "not allowed"
