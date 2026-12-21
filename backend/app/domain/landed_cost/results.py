"""Landed-cost result contracts."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.domain.landed_cost.components import CostLine, MissingRequirement
from app.domain.landed_cost.rounding import RoundingPolicy
from app.domain.money import Money


class EstimateStatus(StrEnum):
    """Whether a landed-cost total is complete, partial or unavailable."""

    COMPLETE = "complete"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, slots=True)
class LandedCostEstimate:
    """Explainable landed-cost result.

    ``exact_total`` keeps full Decimal precision. ``total`` is the same value
    quantized with ``rounding`` for display. A ``PARTIAL`` estimate's total is a
    known-plus-estimated subtotal, never a complete landed cost. An
    ``UNAVAILABLE`` estimate has no total.
    """

    status: EstimateStatus
    lines: tuple[CostLine, ...]
    missing: tuple[MissingRequirement, ...]
    known_subtotal: Money | None
    estimated_subtotal: Money | None
    exact_total: Money | None
    total: Money | None
    display_currency: str
    rounding: RoundingPolicy
    calculator_version: str = "1"

    def __post_init__(self) -> None:
        if not isinstance(self.status, EstimateStatus):
            raise TypeError("status must be an EstimateStatus")
        if not isinstance(self.lines, tuple) or not all(
            isinstance(line, CostLine) for line in self.lines
        ):
            raise TypeError("lines must be a tuple of CostLine values")
        if not isinstance(self.missing, tuple) or not all(
            isinstance(item, MissingRequirement) for item in self.missing
        ):
            raise TypeError("missing must be a tuple of MissingRequirement values")
        for name, value in (
            ("known_subtotal", self.known_subtotal),
            ("estimated_subtotal", self.estimated_subtotal),
            ("exact_total", self.exact_total),
            ("total", self.total),
        ):
            if value is not None and not isinstance(value, Money):
                raise TypeError(f"{name} must be a Money or None")
        if not self.display_currency:
            raise ValueError("display_currency must not be empty")
        if not isinstance(self.rounding, RoundingPolicy):
            raise TypeError("rounding must be a RoundingPolicy")
        if not isinstance(self.calculator_version, str) or not self.calculator_version.strip():
            raise ValueError("calculator_version must be a non-empty string")

    @property
    def is_complete(self) -> bool:
        return self.status is EstimateStatus.COMPLETE
