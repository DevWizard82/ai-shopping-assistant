from dataclasses import FrozenInstanceError
from decimal import (
    ROUND_DOWN,
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
    ROUND_UP,
    Decimal,
    getcontext,
    localcontext,
)

import pytest

from app.domain.money import CurrencyMismatchError, Money


def test_construct_from_decimal_preserves_amount_and_currency():
    money = Money(Decimal("19.99"), "MAD")

    assert money.amount == Decimal("19.99")
    assert money.currency == "MAD"
    assert isinstance(money.amount, Decimal)


def test_construct_from_integer():
    money = Money(42, "MAD")

    assert money.amount == Decimal(42)
    assert isinstance(money.amount, Decimal)


def test_construct_from_decimal_string():
    money = Money("  1234.500  ", "EUR")

    assert money.amount == Decimal("1234.500")
    assert money.amount.as_tuple().exponent == -3


@pytest.mark.parametrize("amount", [1.5, 0.1, -2.25])
def test_float_input_is_rejected(amount):
    with pytest.raises(TypeError, match="float"):
        Money(amount, "MAD")


def test_bool_input_is_rejected():
    with pytest.raises(TypeError, match="bool"):
        Money(True, "MAD")


@pytest.mark.parametrize(
    "amount",
    [
        Decimal("NaN"),
        Decimal("sNaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
        "NaN",
        "Infinity",
    ],
)
def test_non_finite_amounts_are_rejected(amount):
    with pytest.raises(ValueError, match="finite"):
        Money(amount, "MAD")


@pytest.mark.parametrize("amount", ["", "abc", "1,5", "--1"])
def test_invalid_decimal_strings_are_rejected(amount):
    with pytest.raises(ValueError):
        Money(amount, "MAD")


@pytest.mark.parametrize("amount", [None, [], {}, object()])
def test_unsupported_amount_types_are_rejected(amount):
    with pytest.raises(TypeError):
        Money(amount, "MAD")


@pytest.mark.parametrize("currency", ["mad", "Mad", "MA", "MADD", "M4D", "M A", ""])
def test_invalid_currency_syntax_is_rejected(currency):
    with pytest.raises(ValueError, match="uppercase ASCII"):
        Money(Decimal(1), currency)


def test_non_ascii_currency_letters_are_rejected():
    # Full-width letters look like "MAD" but are not ASCII.
    with pytest.raises(ValueError, match="uppercase ASCII"):
        Money(Decimal(1), "ＭＡＤ")


@pytest.mark.parametrize("currency", [None, 123, b"MAD"])
def test_non_string_currency_is_rejected(currency):
    with pytest.raises(TypeError, match="currency must be a string"):
        Money(Decimal(1), currency)


def test_currency_syntax_check_does_not_claim_iso_membership():
    # "ZZZ" is syntactically valid but is not an assigned ISO 4217 code;
    # Money only validates syntax, so it is accepted here.
    money = Money(Decimal(1), "ZZZ")

    assert money.currency == "ZZZ"


def test_money_is_immutable():
    money = Money(Decimal(10), "MAD")

    with pytest.raises(FrozenInstanceError):
        money.amount = Decimal(20)

    with pytest.raises(FrozenInstanceError):
        money.currency = "EUR"


def test_equality_is_numeric_and_currency_aware():
    assert Money(Decimal("1.0"), "MAD") == Money(Decimal("1.00"), "MAD")
    assert Money(Decimal(1), "MAD") != Money(Decimal(1), "EUR")
    assert Money(Decimal(1), "MAD") != Money(Decimal(2), "MAD")
    assert hash(Money(Decimal("1.0"), "MAD")) == hash(Money(Decimal("1.00"), "MAD"))


def test_repr_and_str_are_predictable():
    money = Money(Decimal("10.50"), "MAD")

    assert repr(money) == "Money(amount=Decimal('10.50'), currency='MAD')"
    assert str(money) == "10.50 MAD"


def test_addition_with_matching_currencies():
    result = Money(Decimal("10.10"), "MAD") + Money(Decimal("0.20"), "MAD")

    assert result == Money(Decimal("10.30"), "MAD")
    assert result.amount == Decimal("10.30")


def test_subtraction_with_matching_currencies():
    result = Money(Decimal("10.00"), "MAD") - Money(Decimal("3.25"), "MAD")

    assert result == Money(Decimal("6.75"), "MAD")


def test_mixed_currency_addition_is_rejected():
    with pytest.raises(CurrencyMismatchError, match="MAD and EUR"):
        Money(Decimal(10), "MAD") + Money(Decimal(10), "EUR")


def test_mixed_currency_subtraction_is_rejected():
    with pytest.raises(CurrencyMismatchError, match="cannot subtract"):
        Money(Decimal(10), "EUR") - Money(Decimal(10), "MAD")


@pytest.mark.parametrize("other", [1, 1.5, "10 MAD", None])
def test_arithmetic_with_non_money_is_a_type_error(other):
    money = Money(Decimal(10), "MAD")

    with pytest.raises(TypeError):
        money + other

    with pytest.raises(TypeError):
        money - other


def test_conversion_with_a_valid_rate_preserves_precision():
    eur = Money(Decimal("10.00"), "EUR")

    converted = eur.convert(Decimal("10.8123"), "MAD")

    assert converted == Money(Decimal("108.1230"), "MAD")
    assert converted.currency == "MAD"
    # No rounding: the exact product keeps all its digits.
    assert converted.amount == Decimal("108.1230")


@pytest.mark.parametrize(
    "rate",
    [Decimal(0), Decimal(-1), Decimal("-0.0001")],
)
def test_zero_and_negative_rates_are_rejected(rate):
    with pytest.raises(ValueError, match="positive"):
        Money(Decimal(10), "EUR").convert(rate, "MAD")


@pytest.mark.parametrize("rate", [Decimal("NaN"), Decimal("Infinity")])
def test_non_finite_rates_are_rejected(rate):
    with pytest.raises(ValueError, match="finite"):
        Money(Decimal(10), "EUR").convert(rate, "MAD")


@pytest.mark.parametrize("rate", [10.5, 1])
def test_non_decimal_rates_are_rejected(rate):
    with pytest.raises(TypeError, match="FX rate must be a Decimal"):
        Money(Decimal(10), "EUR").convert(rate, "MAD")


@pytest.mark.parametrize("target", ["mad", "MA", "MADD", "M4D", ""])
def test_conversion_rejects_invalid_target_currency(target):
    with pytest.raises(ValueError, match="uppercase ASCII"):
        Money(Decimal(10), "EUR").convert(Decimal("10.8"), target)


def test_quantize_with_round_half_up():
    assert Money(Decimal("1.005"), "MAD").quantize(2) == Money(Decimal("1.01"), "MAD")
    assert Money(Decimal("1.004"), "MAD").quantize(2) == Money(Decimal("1.00"), "MAD")


def test_quantize_with_round_half_even():
    # The digit before the rounding position is even (0), so 1.005 -> 1.00.
    assert Money(Decimal("1.005"), "MAD").quantize(
        2, rounding=ROUND_HALF_EVEN
    ) == Money(Decimal("1.00"), "MAD")
    # ... and odd (1) for 1.015, so it rounds up to 1.02.
    assert Money(Decimal("1.015"), "MAD").quantize(
        2, rounding=ROUND_HALF_EVEN
    ) == Money(Decimal("1.02"), "MAD")


def test_quantize_with_other_rounding_modes():
    money = Money(Decimal("2.999"), "MAD")

    assert money.quantize(2, rounding=ROUND_DOWN) == Money(Decimal("2.99"), "MAD")
    assert money.quantize(2, rounding=ROUND_UP) == Money(Decimal("3.00"), "MAD")
    assert money.quantize(0, rounding=ROUND_HALF_UP) == Money(Decimal(3), "MAD")


@pytest.mark.parametrize("scale", [-1, 1.5, "2", True])
def test_quantize_rejects_invalid_scale(scale):
    with pytest.raises((TypeError, ValueError)):
        Money(Decimal("1.00"), "MAD").quantize(scale)


def test_quantize_rejects_unknown_rounding_mode():
    with pytest.raises(ValueError, match="rounding mode"):
        Money(Decimal("1.00"), "MAD").quantize(2, rounding="ROUND_SIDEWAYS")


def test_precision_is_preserved_until_explicit_quantization():
    total = Money(Decimal("0.1"), "MAD") + Money(Decimal("0.2"), "MAD")

    assert total.amount == Decimal("0.3")
    assert total.quantize(2).amount == Decimal("0.30")

    converted = Money(Decimal(1), "EUR").convert(Decimal("10.123456789"), "MAD")
    assert converted.amount == Decimal("10.123456789")
    assert converted.quantize(4).amount == Decimal("10.1235")


def test_negative_amounts_are_supported():
    money = Money(Decimal("-15.50"), "MAD")

    assert (money + Money(Decimal("5.50"), "MAD")).amount == Decimal("-10.00")
    assert (money - Money(Decimal("4.50"), "MAD")).amount == Decimal("-20.00")
    assert money.quantize(0).amount == Decimal(-16)
    assert money.convert(Decimal(2), "EUR").amount == Decimal("-31.00")


def test_addition_is_exact_beyond_default_context_precision():
    # 10**28 + 1 needs 29 significant digits; the default context (28)
    # would round the trailing 1 away.
    left = Decimal("1" + "0" * 28)
    right = Decimal(1)

    result = Money(left, "MAD") + Money(right, "MAD")

    assert result.amount == Decimal("1" + "0" * 27 + "1")
    assert len(result.amount.as_tuple().digits) == 29


def test_subtraction_is_exact_beyond_default_context_precision():
    left = Decimal(12345678901234567890123456789)  # 29 digits
    right = Decimal(1)

    result = Money(left, "MAD") - Money(right, "MAD")

    assert result.amount == Decimal(12345678901234567890123456788)
    assert len(result.amount.as_tuple().digits) == 29


def test_conversion_is_exact_beyond_default_context_precision():
    amount = Decimal("9" * 28)  # 28 digits
    rate = Decimal(9)

    result = Money(amount, "EUR").convert(rate, "MAD")

    # 28 nines * 9 = 29 digits; the default context would round this.
    assert result.amount == Decimal(int("9" * 28) * 9)
    assert len(result.amount.as_tuple().digits) == 29


def test_operations_are_exact_under_a_reduced_ambient_context():
    with localcontext() as context:
        context.prec = 6

        total = Money(Decimal("123456789.123"), "MAD") + Money(Decimal("0.877"), "MAD")
        difference = Money(Decimal("123456789.123"), "MAD") - Money(
            Decimal("0.877"), "MAD"
        )
        converted = Money(Decimal("123456789.123"), "EUR").convert(Decimal(2), "MAD")

        assert total.amount == Decimal("123456790.000")
        assert difference.amount == Decimal("123456788.246")
        assert converted.amount == Decimal("246913578.246")
        # The operation did not raise or lower the ambient precision.
        assert getcontext().prec == 6


def test_operations_leave_the_caller_decimal_context_unchanged():
    context = getcontext()
    before = (
        context.prec,
        context.rounding,
        context.traps.copy(),
        context.flags.copy(),
    )

    Money(Decimal("1" + "0" * 28), "MAD") + Money(Decimal(1), "MAD")
    Money(Decimal("1" + "0" * 28), "MAD") - Money(Decimal(1), "MAD")
    Money(Decimal("9" * 28), "EUR").convert(Decimal(9), "MAD")

    after = (
        context.prec,
        context.rounding,
        context.traps.copy(),
        context.flags.copy(),
    )
    assert after == before
