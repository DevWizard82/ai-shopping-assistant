"""Pure deterministic landed-cost calculator.

This module knows nothing about Morocco, customs law, HS codes or tax rates.
Percentage charges are only computed from directives supplied by a trusted
caller; a later application layer resolves approved, versioned rules.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from app.domain.landed_cost.components import (
    CostComponent,
    CostLine,
    CostStatus,
    MissingRequirement,
)
from app.domain.landed_cost.directives import CostDirective
from app.domain.landed_cost.exchange import (
    ExchangeRate,
    ExchangeRates,
    MissingExchangeRateError,
)
from app.domain.landed_cost.results import EstimateStatus, LandedCostEstimate
from app.domain.landed_cost.rounding import RoundingPolicy
from app.domain.money import Money

CALCULATOR_VERSION = "1"

__all__ = ["CALCULATOR_VERSION", "LandedCostCalculator"]


class LandedCostCalculator:
    """Compose explained cost lines and a complete/partial/unavailable result."""

    def __init__(
        self,
        exchange_rates: ExchangeRates | None = None,
        *,
        display_currency: str = "MAD",
        rounding: RoundingPolicy | None = None,
    ):
        if exchange_rates is not None and not isinstance(exchange_rates, ExchangeRates):
            raise TypeError("exchange_rates must be an ExchangeRates value")
        if rounding is not None and not isinstance(rounding, RoundingPolicy):
            raise TypeError("rounding must be a RoundingPolicy")

        self.exchange_rates = exchange_rates or ExchangeRates()
        self.display_currency = Money(Decimal(0), display_currency).currency
        self.rounding = rounding or RoundingPolicy()

    def _convert(
        self, money: Money
    ) -> tuple[Money | None, ExchangeRate | None, str | None]:
        try:
            converted, rate = self.exchange_rates.convert(
                money, self.display_currency
            )
        except MissingExchangeRateError as exc:
            return None, None, str(exc)
        return converted, rate, None

    def calculate(
        self,
        item: Money,
        directives: Iterable[CostDirective] = (),
    ) -> LandedCostEstimate:
        if not isinstance(item, Money):
            raise TypeError("item must be a Money value")
        if item.amount < 0:
            raise ValueError("item price must not be negative")

        supplied = tuple(directives)
        for directive in supplied:
            if not isinstance(directive, CostDirective):
                raise TypeError("directives must contain CostDirective values")

        lines: list[CostLine] = []
        missing: list[MissingRequirement] = []

        item_amount, item_rate, item_reason = self._convert(item)
        if item_amount is None:
            lines.append(
                CostLine(
                    component=CostComponent.ITEM,
                    status=CostStatus.UNKNOWN,
                    source_amount=item,
                    explanation=item_reason or "Item price could not be converted",
                    provenance="item_price",
                )
            )
            missing.append(
                MissingRequirement(
                    CostComponent.ITEM,
                    item_reason or "item currency could not be converted",
                )
            )
        else:
            lines.append(
                CostLine(
                    component=CostComponent.ITEM,
                    status=CostStatus.KNOWN,
                    amount=item_amount,
                    source_amount=item,
                    exchange_rate=item_rate,
                    explanation="Item price",
                    provenance="item_price",
                )
            )

        for directive in supplied:
            line = self._line_for(directive, lines, missing)
            lines.append(line)

        known_amounts = [
            line.amount
            for line in lines
            if line.status is CostStatus.KNOWN and line.amount is not None
        ]
        estimated_amounts = [
            line.amount
            for line in lines
            if line.status is CostStatus.ESTIMATED and line.amount is not None
        ]

        known_subtotal = _sum(known_amounts)
        estimated_subtotal = _sum(estimated_amounts)

        item_line = lines[0]
        has_unknown = any(line.status is CostStatus.UNKNOWN for line in lines)
        has_estimated = any(line.status is CostStatus.ESTIMATED for line in lines)

        if item_line.status is CostStatus.UNKNOWN:
            status = EstimateStatus.UNAVAILABLE
        elif has_unknown or has_estimated:
            status = EstimateStatus.PARTIAL
        else:
            status = EstimateStatus.COMPLETE

        if status is EstimateStatus.UNAVAILABLE:
            exact_total = None
            total = None
        else:
            exact_total = _sum(
                [amount for amount in (known_subtotal, estimated_subtotal) if amount]
            )
            total = self.rounding.apply(exact_total) if exact_total is not None else None

        return LandedCostEstimate(
            status=status,
            lines=tuple(lines),
            missing=tuple(missing),
            known_subtotal=known_subtotal,
            estimated_subtotal=estimated_subtotal,
            exact_total=exact_total,
            total=total,
            display_currency=self.display_currency,
            rounding=self.rounding,
            calculator_version=CALCULATOR_VERSION,
        )

    def _line_for(
        self,
        directive: CostDirective,
        lines: list[CostLine],
        missing: list[MissingRequirement],
    ) -> CostLine:
        explanation = directive.explanation.strip()

        if directive.status in (CostStatus.EXEMPT, CostStatus.NOT_APPLICABLE):
            return CostLine(
                component=directive.component,
                status=directive.status,
                amount=Money(Decimal(0), self.display_currency),
                rule=directive.rule,
                explanation=explanation,
                provenance=directive.provenance,
            )

        if directive.status is CostStatus.UNKNOWN:
            reason = explanation or "no calculation instruction supplied"
            missing.append(MissingRequirement(directive.component, reason))
            return CostLine(
                component=directive.component,
                status=CostStatus.UNKNOWN,
                rule=directive.rule,
                explanation=reason,
                provenance=directive.provenance,
            )

        if directive.amount is not None:
            amount, rate, reason = self._convert(directive.amount)
            if amount is None:
                reason = reason or "amount could not be converted"
                missing.append(MissingRequirement(directive.component, reason))
                return CostLine(
                    component=directive.component,
                    status=CostStatus.UNKNOWN,
                    source_amount=directive.amount,
                    rule=directive.rule,
                    explanation=reason,
                    provenance=directive.provenance,
                )
            return CostLine(
                component=directive.component,
                status=directive.status,
                amount=amount,
                source_amount=directive.amount,
                exchange_rate=rate,
                rule=directive.rule,
                explanation=explanation or "Fixed amount",
                provenance=directive.provenance,
            )

        # Percentage directive: the basis must already be resolved.
        basis_lines = [
            line for line in lines if line.component in directive.basis
        ]
        missing_components = [
            component
            for component in directive.basis
            if not any(line.component is component for line in lines)
        ]
        if missing_components:
            reason = "basis component not calculated: " + ", ".join(
                component.value for component in missing_components
            )
            missing.append(MissingRequirement(directive.component, reason))
            return CostLine(
                component=directive.component,
                status=CostStatus.UNKNOWN,
                rate=directive.rate,
                rule=directive.rule,
                explanation=reason,
                provenance=directive.provenance,
            )

        unknown_basis = [
            line.component.value
            for line in basis_lines
            if line.status is CostStatus.UNKNOWN
        ]
        if unknown_basis:
            reason = "basis unavailable: " + ", ".join(sorted(set(unknown_basis)))
            missing.append(MissingRequirement(directive.component, reason))
            return CostLine(
                component=directive.component,
                status=CostStatus.UNKNOWN,
                rate=directive.rate,
                rule=directive.rule,
                explanation=reason,
                provenance=directive.provenance,
            )

        basis_amount = _sum(
            [line.amount for line in basis_lines if line.amount is not None]
        )
        assert basis_amount is not None  # basis components exist and resolved
        assert directive.rate is not None

        basis_estimated = any(
            line.status is CostStatus.ESTIMATED for line in basis_lines
        )
        line_status = (
            CostStatus.ESTIMATED
            if directive.status is CostStatus.ESTIMATED or basis_estimated
            else CostStatus.KNOWN
        )
        amount = (
            Money(Decimal(0), basis_amount.currency)
            if directive.rate == 0
            else basis_amount.convert(directive.rate, basis_amount.currency)
        )

        return CostLine(
            component=directive.component,
            status=line_status,
            amount=amount,
            basis=basis_amount,
            rate=directive.rate,
            rule=directive.rule,
            explanation=explanation
            or f"{directive.rate} × {basis_amount.amount} {basis_amount.currency}",
            provenance=directive.provenance,
        )


def _sum(amounts: list[Money]) -> Money | None:
    if not amounts:
        return None
    total = amounts[0]
    for amount in amounts[1:]:
        total = total + amount
    return total
