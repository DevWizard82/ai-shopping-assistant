"""Explicit shipping, insurance and domestic-delivery cost facts.

These are inputs, not customs valuation decisions. They carry amounts,
provenance and status, and convert to A3.2 directives without inventing a rate,
basis or tax treatment. No live carrier or insurer is integrated in this stage.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime

from app.domain.landed_cost.components import CostComponent, CostStatus
from app.domain.landed_cost.directives import CostDirective
from app.domain.money import Money

LOGISTICS_COMPONENTS = frozenset(
    {
        CostComponent.INTERNATIONAL_SHIPPING,
        CostComponent.INSURANCE,
        CostComponent.DOMESTIC_DELIVERY,
    }
)


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _country(value: object, name: str) -> str:
    text = _text(value, name).upper()
    if len(text) != 2 or not text.isalpha():
        raise ValueError(f"{name} must be a two-letter country code")
    return text


def _optional_text(value: object, name: str) -> str | None:
    if value is None:
        return None
    return _text(value, name)


def _timestamp(value: object, name: str) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, datetime):
        raise TypeError(f"{name} must be a datetime or None")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value


@dataclass(frozen=True, slots=True)
class ShipmentContext:
    """Enough context to identify a shipment quote.

    Retailer country, dispatch country and product origin are deliberately
    absent: none is a substitute for the others.
    """

    origin_country: str
    destination_country: str
    origin_postal_code: str | None = None
    destination_postal_code: str | None = None
    shipment_date: date | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "origin_country", _country(self.origin_country, "origin_country")
        )
        object.__setattr__(
            self,
            "destination_country",
            _country(self.destination_country, "destination_country"),
        )
        object.__setattr__(
            self,
            "origin_postal_code",
            _optional_text(self.origin_postal_code, "origin_postal_code"),
        )
        object.__setattr__(
            self,
            "destination_postal_code",
            _optional_text(self.destination_postal_code, "destination_postal_code"),
        )
        if self.shipment_date is not None and not isinstance(self.shipment_date, date):
            raise TypeError("shipment_date must be a date or None")


@dataclass(frozen=True, slots=True)
class CostInput:
    """One explicit logistics cost fact.

    ``amount`` keeps its original currency. Conversion happens only in the
    existing FX/landed-cost layers. Unknown, exempt and not-applicable inputs
    never carry an amount.
    """

    component: CostComponent
    status: CostStatus
    amount: Money | None = None
    source: str | None = None
    quote_reference: str | None = None
    observed_at: datetime | None = None
    shipment: ShipmentContext | None = None
    explanation: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.component, CostComponent):
            raise TypeError("component must be a CostComponent")
        if self.component not in LOGISTICS_COMPONENTS:
            raise ValueError(
                "component must be international shipping, insurance or "
                "domestic delivery"
            )
        if not isinstance(self.status, CostStatus):
            raise TypeError("status must be a CostStatus")
        if self.amount is not None:
            if not isinstance(self.amount, Money):
                raise TypeError("amount must be a Money or None")
            if self.amount.amount < 0:
                raise ValueError("amount must not be negative")
        if not isinstance(self.explanation, str):
            raise TypeError("explanation must be a string")
        object.__setattr__(self, "source", _optional_text(self.source, "source"))
        object.__setattr__(
            self,
            "quote_reference",
            _optional_text(self.quote_reference, "quote_reference"),
        )
        object.__setattr__(
            self, "observed_at", _timestamp(self.observed_at, "observed_at")
        )
        if self.shipment is not None and not isinstance(
            self.shipment, ShipmentContext
        ):
            raise TypeError("shipment must be a ShipmentContext or None")

        if self.status in (CostStatus.KNOWN, CostStatus.ESTIMATED):
            if self.amount is None:
                raise ValueError(f"{self.status.value} inputs require an amount")
        else:
            if self.amount is not None:
                raise ValueError(
                    f"{self.status.value} inputs must not carry an amount"
                )
            if not self.explanation.strip():
                raise ValueError(
                    f"{self.status.value} inputs require an explanation"
                )

    def to_cost_directive(self) -> CostDirective:
        """Map this fact to A3.2 without adding a rate, basis or tax decision."""

        provenance_parts = []
        if self.source:
            provenance_parts.append(self.source)
        if self.quote_reference:
            provenance_parts.append(f"quote {self.quote_reference}")
        provenance = " · ".join(provenance_parts) or None

        if self.status in (CostStatus.KNOWN, CostStatus.ESTIMATED):
            return CostDirective(
                component=self.component,
                status=self.status,
                amount=self.amount,
                explanation=self.explanation or "Explicit logistics cost",
                provenance=provenance,
            )
        return CostDirective(
            component=self.component,
            status=self.status,
            explanation=self.explanation,
            provenance=provenance,
        )


def to_cost_directives(inputs: Iterable[CostInput]) -> tuple[CostDirective, ...]:
    """Convert one input per component, rejecting duplicates."""

    seen: set[CostComponent] = set()
    directives: list[CostDirective] = []
    for item in inputs:
        if not isinstance(item, CostInput):
            raise TypeError("inputs must contain CostInput values")
        if item.component in seen:
            raise ValueError(
                f"duplicate cost input for component {item.component.value}"
            )
        seen.add(item.component)
        directives.append(item.to_cost_directive())
    return tuple(directives)
