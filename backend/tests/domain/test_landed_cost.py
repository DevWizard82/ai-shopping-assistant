from decimal import (
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
    Decimal,
    getcontext,
    localcontext,
)

import pytest

from app.domain.landed_cost import (
    CostComponent,
    CostDirective,
    CostLine,
    CostStatus,
    EstimateStatus,
    ExchangeRate,
    ExchangeRates,
    LandedCostCalculator,
    MissingExchangeRateError,
    RoundingPolicy,
    RuleReference,
)
from app.domain.money import Money


def mad(value: str) -> Money:
    return Money(Decimal(value), "MAD")


def eur(value: str) -> Money:
    return Money(Decimal(value), "EUR")


EUR_MAD = ExchangeRate("EUR", "MAD", Decimal("10.8500"), source="test")
USD_MAD = ExchangeRate("USD", "MAD", Decimal("9.2000"), source="test")


def calculator(*rates: ExchangeRate) -> LandedCostCalculator:
    return LandedCostCalculator(ExchangeRates(tuple(rates)))


def test_illustrative_regression_total_is_1511_40_mad():
    # Test fixtures only: these are not Moroccan customs or VAT rates.
    result = calculator(EUR_MAD).calculate(
        eur("100.00"),
        (
            CostDirective(
                CostComponent.INTERNATIONAL_SHIPPING,
                amount=mad("50.00"),
                explanation="test shipping",
            ),
            CostDirective(
                CostComponent.INSURANCE,
                amount=mad("10.00"),
                explanation="test insurance",
            ),
            CostDirective(
                CostComponent.CUSTOMS_DUTY,
                rate=Decimal("0.10"),
                basis=(
                    CostComponent.ITEM,
                    CostComponent.INTERNATIONAL_SHIPPING,
                    CostComponent.INSURANCE,
                ),
                explanation="illustrative 10% duty",
            ),
            CostDirective(
                CostComponent.IMPORT_VAT,
                rate=Decimal("0.20"),
                basis=(
                    CostComponent.ITEM,
                    CostComponent.INTERNATIONAL_SHIPPING,
                    CostComponent.INSURANCE,
                    CostComponent.CUSTOMS_DUTY,
                ),
                explanation="illustrative 20% VAT",
            ),
        ),
    )

    assert result.status is EstimateStatus.COMPLETE
    assert result.is_complete is True
    assert result.exact_total == mad("1511.40")
    assert result.total == mad("1511.40")
    assert result.missing == ()
    duty = next(line for line in result.lines if line.component is CostComponent.CUSTOMS_DUTY)
    vat = next(line for line in result.lines if line.component is CostComponent.IMPORT_VAT)
    assert duty.basis == mad("1145.00")
    assert duty.amount == mad("114.50")
    assert vat.basis == mad("1259.50")
    assert vat.amount == mad("251.90")


def test_rounding_boundary_half_up_and_half_even():
    assert RoundingPolicy(2, ROUND_HALF_UP).apply(mad("10.005")) == mad("10.01")
    assert RoundingPolicy(2, ROUND_HALF_EVEN).apply(mad("10.005")) == mad("10.00")


def test_rounding_handles_positive_exponents_under_hostile_context():
    with localcontext() as hostile:
        hostile.prec = 2
        rounded = RoundingPolicy(2, ROUND_HALF_UP).apply(
            Money(Decimal("1E+30"), "MAD")
        )

    assert rounded.amount == Decimal("1" + "0" * 30 + ".00")


def test_item_already_in_display_currency_needs_no_rate():
    result = calculator().calculate(mad("100.00"))

    item = result.lines[0]
    assert item.exchange_rate is None
    assert result.total == mad("100.00")
    assert result.status is EstimateStatus.COMPLETE


def test_multiple_currencies_convert_independently():
    result = calculator(EUR_MAD, USD_MAD).calculate(
        eur("10.00"),
        (
            CostDirective(
                CostComponent.INTERNATIONAL_SHIPPING,
                amount=Money(Decimal("5.00"), "USD"),
            ),
            CostDirective(CostComponent.INSURANCE, amount=mad("2.00")),
            CostDirective(CostComponent.DOMESTIC_DELIVERY, amount=mad("3.00")),
        ),
    )

    assert result.status is EstimateStatus.COMPLETE
    assert result.lines[0].amount == mad("108.50")
    assert result.lines[1].amount == mad("46.00")
    assert result.total == mad("159.50")


def test_rate_direction_is_explicit_and_never_inverted():
    rates = ExchangeRates((EUR_MAD,))

    with pytest.raises(MissingExchangeRateError, match="MAD->EUR"):
        rates.convert(mad("10.00"), "EUR")

    result = calculator(EUR_MAD).calculate(
        mad("10.00"),
        (
            CostDirective(
                CostComponent.INTERNATIONAL_SHIPPING,
                amount=Money(Decimal("1.00"), "USD"),
            ),
        ),
    )
    shipping = result.lines[1]
    assert shipping.status is CostStatus.UNKNOWN
    assert shipping.amount is None
    assert result.status is EstimateStatus.PARTIAL


def test_large_amounts_are_exact_beyond_default_context_precision():
    huge = Money(Decimal("1" + "0" * 28), "MAD")
    result = calculator().calculate(huge, (CostDirective(CostComponent.INSURANCE, amount=mad("1")),))

    assert result.exact_total == Money(Decimal("1" + "0" * 27 + "1"), "MAD")


def test_very_small_amounts_are_preserved():
    result = calculator().calculate(
        mad("0.0000001"),
        (CostDirective(CostComponent.INSURANCE, amount=mad("0.0000002")),),
    )

    assert result.exact_total == mad("0.0000003")


def test_zero_amount_is_meaningful_and_complete():
    result = calculator().calculate(
        mad("10.00"),
        (CostDirective(CostComponent.INTERNATIONAL_SHIPPING, amount=mad("0")),),
    )

    assert result.lines[1].amount == mad("0")
    assert result.status is EstimateStatus.COMPLETE
    assert result.total == mad("10.00")


def test_zero_item_price_is_allowed():
    result = calculator().calculate(mad("0"))
    assert result.status is EstimateStatus.COMPLETE
    assert result.total == mad("0.00")


def test_negative_amounts_are_rejected():
    with pytest.raises(ValueError, match="negative"):
        CostDirective(CostComponent.INSURANCE, amount=mad("-1"))

    with pytest.raises(ValueError, match="negative"):
        calculator().calculate(mad("-1"))


@pytest.mark.parametrize("rate", [0.1, 1, "0.1", True])
def test_non_decimal_percentage_rates_are_rejected(rate):
    with pytest.raises(TypeError, match="Decimal"):
        CostDirective(
            CostComponent.CUSTOMS_DUTY,
            rate=rate,
            basis=(CostComponent.ITEM,),
        )


@pytest.mark.parametrize("rate", [Decimal("NaN"), Decimal("Infinity"), Decimal("-0.1")])
def test_non_finite_or_negative_percentage_rates_are_rejected(rate):
    with pytest.raises(ValueError):
        CostDirective(
            CostComponent.CUSTOMS_DUTY,
            rate=rate,
            basis=(CostComponent.ITEM,),
        )


def test_unknown_component_never_becomes_zero():
    result = calculator().calculate(
        mad("100.00"),
        (
            CostDirective(
                CostComponent.INTERNATIONAL_SHIPPING,
                status=CostStatus.UNKNOWN,
                explanation="no shipping quote",
            ),
        ),
    )

    shipping = result.lines[1]
    assert shipping.status is CostStatus.UNKNOWN
    assert shipping.amount is None
    assert result.status is EstimateStatus.PARTIAL
    assert result.is_complete is False
    assert result.total == mad("100.00")
    assert result.missing[0].component is CostComponent.INTERNATIONAL_SHIPPING
    assert result.missing[0].reason == "no shipping quote"


def test_estimated_component_is_reported_separately_and_makes_result_partial():
    result = calculator().calculate(
        mad("100.00"),
        (
            CostDirective(
                CostComponent.INTERNATIONAL_SHIPPING,
                status=CostStatus.ESTIMATED,
                amount=mad("20.00"),
                explanation="carrier estimate",
            ),
        ),
    )

    assert result.status is EstimateStatus.PARTIAL
    assert result.known_subtotal == mad("100.00")
    assert result.estimated_subtotal == mad("20.00")
    assert result.total == mad("120.00")
    assert result.is_complete is False


def test_exemption_is_explicit_zero_and_complete():
    result = calculator().calculate(
        mad("100.00"),
        (
            CostDirective(
                CostComponent.CUSTOMS_DUTY,
                status=CostStatus.EXEMPT,
                explanation="preferential origin fixture",
                rule=RuleReference("fixture.duty", "1", "test"),
            ),
        ),
    )

    duty = result.lines[1]
    assert duty.status is CostStatus.EXEMPT
    assert duty.amount == mad("0")
    assert result.status is EstimateStatus.COMPLETE
    assert result.total == mad("100.00")


def test_not_applicable_is_explicit_zero_and_complete():
    result = calculator().calculate(
        mad("100.00"),
        (
            CostDirective(
                CostComponent.INSURANCE,
                status=CostStatus.NOT_APPLICABLE,
                explanation="no insurance for this fixture",
            ),
        ),
    )

    assert result.lines[1].status is CostStatus.NOT_APPLICABLE
    assert result.status is EstimateStatus.COMPLETE


def test_unavailable_when_item_currency_cannot_be_converted():
    result = calculator().calculate(eur("100.00"))

    assert result.status is EstimateStatus.UNAVAILABLE
    assert result.total is None
    assert result.exact_total is None
    assert result.lines[0].status is CostStatus.UNKNOWN
    assert result.missing[0].component is CostComponent.ITEM


def test_missing_exchange_rate_for_charge_makes_only_that_line_unknown():
    result = calculator(EUR_MAD).calculate(
        eur("10.00"),
        (
            CostDirective(
                CostComponent.INTERNATIONAL_SHIPPING,
                amount=Money(Decimal("5.00"), "USD"),
            ),
        ),
    )

    assert result.lines[0].status is CostStatus.KNOWN
    assert result.lines[1].status is CostStatus.UNKNOWN
    assert result.status is EstimateStatus.PARTIAL
    assert result.total == mad("108.50")


def test_missing_basis_instruction_makes_percentage_line_unknown():
    result = calculator().calculate(
        mad("100.00"),
        (
            CostDirective(
                CostComponent.CUSTOMS_DUTY,
                rate=Decimal("0.10"),
                basis=(CostComponent.INTERNATIONAL_SHIPPING,),
            ),
        ),
    )

    assert result.lines[1].status is CostStatus.UNKNOWN
    assert result.status is EstimateStatus.PARTIAL
    assert "basis component not calculated" in result.missing[0].reason


def test_unknown_basis_propagates_to_percentage_line():
    result = calculator().calculate(
        mad("100.00"),
        (
            CostDirective(
                CostComponent.INTERNATIONAL_SHIPPING,
                status=CostStatus.UNKNOWN,
                explanation="missing quote",
            ),
            CostDirective(
                CostComponent.CUSTOMS_DUTY,
                rate=Decimal("0.10"),
                basis=(CostComponent.ITEM, CostComponent.INTERNATIONAL_SHIPPING),
            ),
        ),
    )

    assert result.lines[2].status is CostStatus.UNKNOWN
    assert "basis unavailable" in result.missing[-1].reason


def test_estimated_basis_propagates_to_percentage_line():
    result = calculator().calculate(
        mad("100.00"),
        (
            CostDirective(
                CostComponent.INTERNATIONAL_SHIPPING,
                status=CostStatus.ESTIMATED,
                amount=mad("20.00"),
            ),
            CostDirective(
                CostComponent.CUSTOMS_DUTY,
                rate=Decimal("0.10"),
                basis=(CostComponent.ITEM, CostComponent.INTERNATIONAL_SHIPPING),
            ),
        ),
    )

    assert result.lines[2].status is CostStatus.ESTIMATED
    assert result.lines[2].amount == mad("12.00")
    assert result.status is EstimateStatus.PARTIAL


def test_zero_percentage_rate_is_known_zero():
    result = calculator().calculate(
        mad("100.00"),
        (
            CostDirective(
                CostComponent.CUSTOMS_DUTY,
                rate=Decimal(0),
                basis=(CostComponent.ITEM,),
            ),
        ),
    )

    assert result.lines[1].status is CostStatus.KNOWN
    assert result.lines[1].amount == mad("0")
    assert result.status is EstimateStatus.COMPLETE


def test_rule_reference_is_preserved_on_the_line():
    rule = RuleReference("test.duty", "2026.1", "fixture")
    result = calculator().calculate(
        mad("100.00"),
        (
            CostDirective(
                CostComponent.CUSTOMS_DUTY,
                rate=Decimal("0.10"),
                basis=(CostComponent.ITEM,),
                rule=rule,
            ),
        ),
    )

    assert result.lines[1].rule is rule


def test_result_is_deterministic_for_identical_inputs():
    directives = (
        CostDirective(CostComponent.INSURANCE, amount=mad("5.00")),
        CostDirective(
            CostComponent.CUSTOMS_DUTY,
            rate=Decimal("0.10"),
            basis=(CostComponent.ITEM, CostComponent.INSURANCE),
        ),
    )
    calc = calculator()
    assert calc.calculate(mad("10.00"), directives) == calc.calculate(
        mad("10.00"), directives
    )


def test_calculation_is_exact_under_hostile_decimal_context():
    context = getcontext()
    before = (context.prec, context.rounding)
    with localcontext() as hostile:
        hostile.prec = 3
        hostile.rounding = ROUND_HALF_EVEN
        result = calculator(EUR_MAD).calculate(
            eur("100.00"),
            (
                CostDirective(
                    CostComponent.INTERNATIONAL_SHIPPING, amount=mad("50.00")
                ),
                CostDirective(CostComponent.INSURANCE, amount=mad("10.00")),
                CostDirective(
                    CostComponent.CUSTOMS_DUTY,
                    rate=Decimal("0.10"),
                    basis=(
                        CostComponent.ITEM,
                        CostComponent.INTERNATIONAL_SHIPPING,
                        CostComponent.INSURANCE,
                    ),
                ),
                CostDirective(
                    CostComponent.IMPORT_VAT,
                    rate=Decimal("0.20"),
                    basis=(
                        CostComponent.ITEM,
                        CostComponent.INTERNATIONAL_SHIPPING,
                        CostComponent.INSURANCE,
                        CostComponent.CUSTOMS_DUTY,
                    ),
                ),
            ),
        )
        assert result.total == mad("1511.40")
        assert (hostile.prec, hostile.rounding) == (3, ROUND_HALF_EVEN)
    assert (context.prec, context.rounding) == before


@pytest.mark.parametrize(
    "kwargs",
    [
        {
            "component": CostComponent.INSURANCE,
            "amount": mad("1"),
            "rate": Decimal("0.1"),
            "basis": (CostComponent.ITEM,),
        },
        {
            "component": CostComponent.CUSTOMS_DUTY,
            "rate": Decimal("0.1"),
            "basis": (),
        },
        {
            "component": CostComponent.CUSTOMS_DUTY,
            "rate": Decimal("0.1"),
            "basis": (CostComponent.ITEM, CostComponent.ITEM),
        },
        {
            "component": CostComponent.CUSTOMS_DUTY,
            "rate": Decimal("0.1"),
            "basis": (CostComponent.CUSTOMS_DUTY,),
        },
        {
            "component": CostComponent.INSURANCE,
            "status": CostStatus.UNKNOWN,
            "amount": mad("1"),
            "explanation": "x",
        },
        {
            "component": CostComponent.INSURANCE,
            "status": CostStatus.EXEMPT,
            "amount": mad("1"),
            "explanation": "x",
        },
        {
            "component": CostComponent.INSURANCE,
            "status": CostStatus.NOT_APPLICABLE,
            "explanation": "",
        },
    ],
)
def test_invalid_directive_combinations_are_rejected(kwargs):
    with pytest.raises(ValueError):
        CostDirective(**kwargs)


def test_unknown_cost_line_must_not_carry_an_amount():
    with pytest.raises(ValueError, match="unknown"):
        CostLine(CostComponent.INSURANCE, CostStatus.UNKNOWN, amount=mad("1"))


def test_known_cost_line_requires_an_amount():
    with pytest.raises(ValueError, match="require an amount"):
        CostLine(CostComponent.INSURANCE, CostStatus.KNOWN)


def test_exchange_rate_requires_distinct_currencies_and_positive_decimal():
    with pytest.raises(ValueError, match="differ"):
        ExchangeRate("MAD", "MAD", Decimal(1))
    with pytest.raises(ValueError, match="positive"):
        ExchangeRate("EUR", "MAD", Decimal(0))
    with pytest.raises(TypeError, match="Decimal"):
        ExchangeRate("EUR", "MAD", 10.85)


def test_duplicate_exchange_rate_direction_is_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        ExchangeRates((EUR_MAD, EUR_MAD))


def test_invalid_rounding_policy_is_rejected():
    with pytest.raises(ValueError):
        RoundingPolicy(-1)
    with pytest.raises(ValueError):
        RoundingPolicy(2, "not-a-rounding-mode")
