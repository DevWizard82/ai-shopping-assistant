"""Cost components, statuses and explainable breakdown lines."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from app.domain.landed_cost.exchange import ExchangeRate
from app.domain.money import Money


class CostStatus(StrEnum):
    """How a cost line's amount came to be known, or why it is absent."""

    KNOWN = "known"
    ESTIMATED = "estimated"
    UNKNOWN = "unknown"
    EXEMPT = "exempt"
    NOT_APPLICABLE = "not_applicable"


class CostComponent(StrEnum):
    """The landed-cost components this engine can represent."""

    ITEM = "item"
    INTERNATIONAL_SHIPPING = "international_shipping"
    INSURANCE = "insurance"
    CUSTOMS_DUTY = "customs_duty"
    IMPORT_VAT = "import_vat"
    OTHER_TAXES_FEES = "other_taxes_fees"
    CLEARANCE_HANDLING = "clearance_handling"
    DOMESTIC_DELIVERY = "domestic_delivery"


@dataclass(frozen=True, slots=True)
class RuleReference:
    """Identifies the rule and version that produced a line."""

    rule_id: str
    version: str
    source: str | None = None

    def __post_init__(self) -> None:
        for name, value in (("rule_id", self.rule_id), ("version", self.version)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
            object.__setattr__(self, name, value.strip())
        if self.source is not None:
            if not isinstance(self.source, str) or not self.source.strip():
                raise ValueError("source must be a non-empty string or None")
            object.__setattr__(self, "source", self.source.strip())


@dataclass(frozen=True, slots=True)
class MissingRequirement:
    """A required input or instruction that prevented a line from resolving."""

    component: CostComponent
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.component, CostComponent):
            raise TypeError("component must be a CostComponent")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason must be a non-empty string")
        object.__setattr__(self, "reason", self.reason.strip())


@dataclass(frozen=True, slots=True)
class CostLine:
    """One explained landed-cost line.

    ``amount`` is always in the estimate's display currency when present.
    Unknown lines never carry an amount; exempt and not-applicable lines carry
    an explicit zero so they cannot be confused with missing data.
    """

    component: CostComponent
    status: CostStatus
    amount: Money | None = None
    source_amount: Money | None = None
    exchange_rate: ExchangeRate | None = None
    basis: Money | None = None
    rate: Decimal | None = None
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
        if self.source_amount is not None and not isinstance(self.source_amount, Money):
            raise TypeError("source_amount must be a Money or None")
        if self.exchange_rate is not None and not isinstance(
            self.exchange_rate, ExchangeRate
        ):
            raise TypeError("exchange_rate must be an ExchangeRate or None")
        if self.basis is not None and not isinstance(self.basis, Money):
            raise TypeError("basis must be a Money or None")
        if self.rate is not None:
            if not isinstance(self.rate, Decimal):
                raise TypeError("rate must be a Decimal or None")
            if not self.rate.is_finite() or self.rate < 0:
                raise ValueError("rate must be finite and non-negative")

        if self.status is CostStatus.UNKNOWN and self.amount is not None:
            raise ValueError("unknown lines must not carry an amount")
        if (
            self.status in (CostStatus.KNOWN, CostStatus.ESTIMATED)
            and self.amount is None
        ):
            raise ValueError(f"{self.status.value} lines require an amount")
        if (
            self.status in (CostStatus.EXEMPT, CostStatus.NOT_APPLICABLE)
            and self.amount is not None
            and self.amount.amount != 0
        ):
            raise ValueError(
                f"{self.status.value} lines must be zero or have no amount"
            )
        if not isinstance(self.explanation, str):
            raise TypeError("explanation must be a string")
