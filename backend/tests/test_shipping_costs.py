from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.domain.landed_cost import (
    CostComponent,
    CostStatus,
    ExchangeRate,
    ExchangeRates,
    LandedCostCalculator,
)
from app.domain.money import Money
from app.fx import (
    ExchangeRateSnapshot,
    FreshnessPolicy,
    FxRateResolver,
    ManualExchangeRateProvider,
)
from app.shipping import CostInput, ShipmentContext, to_cost_directives

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def mad(value: str) -> Money:
    return Money(Decimal(value), "MAD")


def eur(value: str) -> Money:
    return Money(Decimal(value), "EUR")


def shipment() -> ShipmentContext:
    return ShipmentContext(
        origin_country="FR",
        destination_country="MA",
        origin_postal_code="75001",
        destination_postal_code="20000",
        shipment_date=date(2026, 1, 15),
    )


def test_known_shipping_preserves_amount_currency_and_provenance():
    item = CostInput(
        CostComponent.INTERNATIONAL_SHIPPING,
        CostStatus.KNOWN,
        amount=eur("15.50"),
        source="DHL",
        quote_reference="Q-1",
        observed_at=NOW,
        shipment=shipment(),
        explanation="Express international shipping",
    )

    directive = item.to_cost_directive()

    assert directive.component is CostComponent.INTERNATIONAL_SHIPPING
    assert directive.status is CostStatus.KNOWN
    assert directive.amount == eur("15.50")
    assert directive.amount.currency == "EUR"
    assert directive.rate is None
    assert directive.basis == ()
    assert "DHL" in directive.provenance
    assert "Q-1" in directive.provenance
    assert item.observed_at == NOW
    assert item.shipment == shipment()


def test_estimated_insurance_stays_estimated():
    directive = CostInput(
        CostComponent.INSURANCE,
        CostStatus.ESTIMATED,
        amount=mad("5.00"),
        explanation="Estimated at 1% of item value",
    ).to_cost_directive()

    assert directive.status is CostStatus.ESTIMATED
    assert directive.amount == mad("5.00")


def test_unknown_delivery_carries_no_amount():
    item = CostInput(
        CostComponent.DOMESTIC_DELIVERY,
        CostStatus.UNKNOWN,
        explanation="No local courier quote",
    )

    directive = item.to_cost_directive()

    assert directive.status is CostStatus.UNKNOWN
    assert directive.amount is None


@pytest.mark.parametrize("status", [CostStatus.EXEMPT, CostStatus.NOT_APPLICABLE])
def test_exempt_and_not_applicable_are_explicit(status):
    directive = CostInput(
        CostComponent.INSURANCE,
        status,
        explanation="Explicit fixture reason",
    ).to_cost_directive()

    assert directive.status is status
    assert directive.amount is None


def test_zero_known_amount_is_allowed():
    directive = CostInput(
        CostComponent.DOMESTIC_DELIVERY,
        CostStatus.KNOWN,
        amount=mad("0"),
    ).to_cost_directive()

    assert directive.status is CostStatus.KNOWN
    assert directive.amount == mad("0")


def test_negative_and_non_money_amounts_are_rejected():
    with pytest.raises(ValueError, match="negative"):
        CostInput(
            CostComponent.INTERNATIONAL_SHIPPING,
            CostStatus.KNOWN,
            amount=mad("-1"),
        )
    with pytest.raises(TypeError, match="Money"):
        CostInput(
            CostComponent.INTERNATIONAL_SHIPPING,
            CostStatus.KNOWN,
            amount=10,
        )
    with pytest.raises(TypeError, match="float"):
        Money(1.5, "MAD")


def test_only_logistics_components_are_accepted():
    with pytest.raises(ValueError, match="international shipping"):
        CostInput(
            CostComponent.CUSTOMS_DUTY,
            CostStatus.KNOWN,
            amount=mad("10"),
        )


def test_status_amount_combinations_are_validated():
    with pytest.raises(ValueError, match="require an amount"):
        CostInput(CostComponent.INSURANCE, CostStatus.KNOWN)
    with pytest.raises(ValueError, match="must not carry"):
        CostInput(
            CostComponent.INSURANCE,
            CostStatus.UNKNOWN,
            amount=mad("1"),
            explanation="x",
        )
    with pytest.raises(ValueError, match="explanation"):
        CostInput(CostComponent.INSURANCE, CostStatus.EXEMPT)


def test_observed_timestamp_must_be_aware():
    with pytest.raises(ValueError, match="timezone-aware"):
        CostInput(
            CostComponent.INSURANCE,
            CostStatus.KNOWN,
            amount=mad("1"),
            observed_at=datetime(2026, 1, 1, 12, 0),
        )

    offset = datetime(2026, 1, 1, 13, 0, tzinfo=timezone(timedelta(hours=1)))
    assert (
        CostInput(
            CostComponent.INSURANCE,
            CostStatus.KNOWN,
            amount=mad("1"),
            observed_at=offset,
        ).observed_at
        == offset
    )


def test_shipment_context_validates_country_codes():
    with pytest.raises(ValueError, match="two-letter"):
        ShipmentContext("France", "MA")
    with pytest.raises(ValueError, match="two-letter"):
        ShipmentContext("FR", "Morocco")


def test_cost_input_is_immutable():
    item = CostInput(
        CostComponent.INSURANCE,
        CostStatus.KNOWN,
        amount=mad("1"),
    )

    with pytest.raises(FrozenInstanceError):
        item.amount = mad("2")


def test_duplicate_components_are_rejected():
    inputs = (
        CostInput(
            CostComponent.INSURANCE,
            CostStatus.KNOWN,
            amount=mad("1"),
        ),
        CostInput(
            CostComponent.INSURANCE,
            CostStatus.KNOWN,
            amount=mad("2"),
        ),
    )

    with pytest.raises(ValueError, match="duplicate"):
        to_cost_directives(inputs)


def test_known_inputs_compose_with_the_a3_2_calculator():
    directives = to_cost_directives(
        (
            CostInput(
                CostComponent.INTERNATIONAL_SHIPPING,
                CostStatus.KNOWN,
                amount=eur("10.00"),
            ),
            CostInput(
                CostComponent.INSURANCE,
                CostStatus.KNOWN,
                amount=mad("5.00"),
            ),
            CostInput(
                CostComponent.DOMESTIC_DELIVERY,
                CostStatus.KNOWN,
                amount=mad("3.00"),
            ),
        )
    )
    calculator = LandedCostCalculator(
        ExchangeRates((ExchangeRate("EUR", "MAD", Decimal("10.85")),))
    )
    result = calculator.calculate(mad("100.00"), directives)

    assert result.status.value == "complete"
    assert result.total == mad("216.50")


def test_estimated_input_makes_calculation_partial():
    directives = to_cost_directives(
        (
            CostInput(
                CostComponent.INTERNATIONAL_SHIPPING,
                CostStatus.ESTIMATED,
                amount=eur("10.00"),
            ),
            CostInput(
                CostComponent.INSURANCE,
                CostStatus.KNOWN,
                amount=mad("5.00"),
            ),
        )
    )
    calculator = LandedCostCalculator(
        ExchangeRates((ExchangeRate("EUR", "MAD", Decimal("10.85")),))
    )
    result = calculator.calculate(mad("100.00"), directives)

    assert result.status.value == "partial"
    assert result.estimated_subtotal == mad("108.50")
    assert result.known_subtotal == mad("105.00")
    assert result.total == mad("213.50")


def test_unknown_input_is_not_zero_and_keeps_calculation_partial():
    directives = to_cost_directives(
        (
            CostInput(
                CostComponent.INTERNATIONAL_SHIPPING,
                CostStatus.KNOWN,
                amount=mad("10.00"),
            ),
            CostInput(
                CostComponent.INSURANCE,
                CostStatus.UNKNOWN,
                explanation="No insurance quote",
            ),
            CostInput(
                CostComponent.DOMESTIC_DELIVERY,
                CostStatus.KNOWN,
                amount=mad("3.00"),
            ),
        )
    )
    result = LandedCostCalculator().calculate(mad("100.00"), directives)

    assert result.status.value == "partial"
    assert result.total == mad("113.00")
    assert result.missing[0].component is CostComponent.INSURANCE


def test_directives_do_not_invent_customs_or_vat_bases():
    directives = to_cost_directives(
        (
            CostInput(
                CostComponent.INTERNATIONAL_SHIPPING,
                CostStatus.KNOWN,
                amount=mad("10.00"),
            ),
            CostInput(
                CostComponent.INSURANCE,
                CostStatus.KNOWN,
                amount=mad("2.00"),
            ),
            CostInput(
                CostComponent.DOMESTIC_DELIVERY,
                CostStatus.KNOWN,
                amount=mad("3.00"),
            ),
        )
    )

    for directive in directives:
        assert directive.rate is None
        assert directive.basis == ()


async def test_fx_resolution_feeds_the_shipping_integration():
    provider = ManualExchangeRateProvider(
        (
            ExchangeRate(
                "EUR",
                "MAD",
                Decimal("10.85"),
                as_of=NOW - timedelta(minutes=5),
                source="test",
            ),
        )
    )
    resolver = FxRateResolver(
        provider,
        FreshnessPolicy(timedelta(hours=1)),
        clock=lambda: NOW,
    )
    snapshot = await resolver.resolve("EUR", "MAD")
    assert isinstance(snapshot, ExchangeRateSnapshot)

    directives = to_cost_directives(
        (
            CostInput(
                CostComponent.INTERNATIONAL_SHIPPING,
                CostStatus.KNOWN,
                amount=eur("10.00"),
            ),
        )
    )
    calculator = LandedCostCalculator(
        ExchangeRates((snapshot.to_exchange_rate(),))
    )
    result = calculator.calculate(mad("100.00"), directives)

    assert result.total == mad("208.50")
