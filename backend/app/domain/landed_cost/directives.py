"""Validated, policy-free instructions for one landed-cost line."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.domain.landed_cost.components import (
    CostComponent,
    CostStatus,
    RuleReference,
)
from app.domain.money import Money


@dataclass(frozen=True, slots=True)
class CostDirective:
    """One explicitly supplied cost or charge instruction.

    A fixed amount uses ``amount``. A percentage charge uses ``rate`` plus an
    explicit ``basis`` of already-calculated components. Exemptions and
    not-applicable results carry no amount or rate; the calculator records an
    explicit zero with the supplied explanation.
    """

    component: CostComponent
    status: CostStatus = CostStatus.KNOWN
    amount: Money | None = None
    rate: Decimal | None = None
    basis: tuple[CostComponent, ...] = ()
    rule: RuleReference | None = None
    explanation: str = ""
    provenance: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.component, CostComponent):
            raise TypeError("component must be a CostComponent")
        if not isinstance(self.status, CostStatus):
            raise TypeError("status must be a CostStatus")
        if self.amount is not None:
            if not isinstance(self.amount, Money):
                raise TypeError("amount must be a Money or None")
            if self.amount.amount < 0:
                raise ValueError("cost amounts must not be negative")
        if self.rate is not None:
            if isinstance(self.rate, bool) or not isinstance(self.rate, Decimal):
                raise TypeError("rate must be a Decimal or None")
            if not self.rate.is_finite() or self.rate < 0:
                raise ValueError("rate must be finite and non-negative")
        if not isinstance(self.basis, tuple) or not all(
            isinstance(item, CostComponent) for item in self.basis
        ):
            raise TypeError("basis must be a tuple of CostComponent values")
        if len(set(self.basis)) != len(self.basis):
            raise ValueError("basis components must be unique")
        if self.component in self.basis:
            raise ValueError("a charge cannot use itself as a basis")
        if self.rule is not None and not isinstance(self.rule, RuleReference):
            raise TypeError("rule must be a RuleReference or None")
        if not isinstance(self.explanation, str):
            raise TypeError("explanation must be a string")
        if self.provenance is not None and not isinstance(self.provenance, str):
            raise TypeError("provenance must be a string or None")

        if self.status in (CostStatus.KNOWN, CostStatus.ESTIMATED):
            if (self.amount is None) == (self.rate is None):
                raise ValueError(
                    "known/estimated directives require exactly one of amount or rate"
                )
            if self.rate is not None and not self.basis:
                raise ValueError("percentage directives require an explicit basis")
            if self.amount is not None and self.basis:
                raise ValueError("fixed-amount directives must not carry a basis")
        else:
            if self.amount is not None or self.rate is not None:
                raise ValueError(
                    f"{self.status.value} directives must not carry an amount or rate"
                )
            if self.basis:
                raise ValueError(
                    f"{self.status.value} directives must not carry a basis"
                )
            if not self.explanation.strip():
                raise ValueError(
                    f"{self.status.value} directives require an explanation"
                )
