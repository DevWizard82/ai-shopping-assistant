"""Target-only landed-cost insight built on A4.7 comparability."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from app.domain.landed_cost.components import RuleReference
from app.domain.money import Money
from app.domain.pricing.comparability import (
    ComparabilityPolicy,
    ComparabilityStatus,
    EstimateComparability,
    LandedCostEstimateReference,
    TargetOfferContext,
    assess_estimate_comparability,
)
from app.fx.snapshot import ExchangeRateSnapshot

SUPPORTED_DISPLAY_CURRENCY = "MAD"


class InsightStatus(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


class InsightAbsenceReason(StrEnum):
    ESTIMATE_NOT_PROVIDED = "estimate_not_provided"
    COMPARABILITY_REJECTED = "comparability_rejected"


class InsightWarningCode(StrEnum):
    LISTING_CURRENCY_DIFFERS = "listing_currency_differs"
    COMPARABILITY_REJECTED = "comparability_rejected"
    ESTIMATE_IS_NOT_FINAL_COST = "estimate_is_not_final_cost"


@dataclass(frozen=True, slots=True)
class InsightWarning:
    code: InsightWarningCode
    detail: str

    def __post_init__(self) -> None:
        if not isinstance(self.code, InsightWarningCode):
            raise TypeError("code must be an InsightWarningCode")
        if not isinstance(self.detail, str) or not self.detail.strip():
            raise ValueError("detail must be a non-empty string")


@dataclass(frozen=True, slots=True)
class LandedCostInsight:
    """A target-only estimate explanation, never a deal verdict.

    ``difference_from_listing_price`` is the exact landed total minus the
    listing price when both are MAD. It is a cost difference, not savings,
    discount, profit or competitor advantage.
    """

    status: InsightStatus
    absence_reason: InsightAbsenceReason | None
    target_offer_key: str
    listing_id: UUID
    product_id: UUID
    estimate_id: UUID | None
    estimate_listing_id: UUID | None
    estimate_product_id: UUID | None
    comparability: EstimateComparability | None
    listing_price: Money
    exact_total: Money | None
    display_total: Money | None
    display_currency: str
    estimate_created_at: datetime | None
    estimate_as_of: date | None
    fx_snapshots: tuple[ExchangeRateSnapshot, ...]
    rule_references: tuple[RuleReference, ...]
    difference_from_listing_price: Money | None
    warnings: tuple[InsightWarning, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.status, InsightStatus):
            raise TypeError("status must be an InsightStatus")
        if self.absence_reason is not None and not isinstance(
            self.absence_reason, InsightAbsenceReason
        ):
            raise TypeError("absence_reason must be an InsightAbsenceReason or None")
        if not isinstance(self.target_offer_key, str) or not self.target_offer_key.strip():
            raise ValueError("target_offer_key must be a non-empty string")
        for name in ("listing_id", "product_id"):
            if not isinstance(getattr(self, name), UUID):
                raise TypeError(f"{name} must be a UUID")
        for name in (
            "estimate_id",
            "estimate_listing_id",
            "estimate_product_id",
        ):
            value = getattr(self, name)
            if value is not None and not isinstance(value, UUID):
                raise TypeError(f"{name} must be a UUID or None")
        if self.comparability is not None and not isinstance(
            self.comparability, EstimateComparability
        ):
            raise TypeError("comparability must be an EstimateComparability or None")
        if not isinstance(self.listing_price, Money):
            raise TypeError("listing_price must be a Money value")
        for name in ("exact_total", "display_total", "difference_from_listing_price"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, Money):
                raise TypeError(f"{name} must be a Money or None")
        if self.display_currency != SUPPORTED_DISPLAY_CURRENCY:
            raise ValueError("only MAD landed-cost totals are supported")
        for name in ("exact_total", "display_total", "difference_from_listing_price"):
            value = getattr(self, name)
            if value is not None and value.currency != self.display_currency:
                raise ValueError(f"{name} must use the display currency")
        if self.estimate_created_at is not None:
            if not isinstance(self.estimate_created_at, datetime):
                raise TypeError("estimate_created_at must be a datetime or None")
            if (
                self.estimate_created_at.tzinfo is None
                or self.estimate_created_at.utcoffset() is None
            ):
                raise ValueError("estimate_created_at must be timezone-aware")
        if self.estimate_as_of is not None and not isinstance(self.estimate_as_of, date):
            raise TypeError("estimate_as_of must be a date or None")
        if not isinstance(self.fx_snapshots, tuple) or not all(
            isinstance(snapshot, ExchangeRateSnapshot)
            for snapshot in self.fx_snapshots
        ):
            raise TypeError("fx_snapshots must be a tuple of ExchangeRateSnapshot values")
        if not isinstance(self.rule_references, tuple) or not all(
            isinstance(reference, RuleReference)
            for reference in self.rule_references
        ):
            raise TypeError("rule_references must be a tuple of RuleReference values")
        if not isinstance(self.warnings, tuple) or not all(
            isinstance(warning, InsightWarning) for warning in self.warnings
        ):
            raise TypeError("warnings must be a tuple of InsightWarning values")

        if self.status is InsightStatus.AVAILABLE:
            if self.absence_reason is not None:
                raise ValueError("available insights must not have an absence reason")
            if self.estimate_id is None:
                raise ValueError("available insights require an estimate id")
            if (
                self.comparability is None
                or self.comparability.status is not ComparabilityStatus.COMPARABLE
            ):
                raise ValueError("available insights require comparable evidence")
            if self.exact_total is None or self.display_total is None:
                raise ValueError("available insights require exact and display totals")
        else:
            if self.absence_reason is None:
                raise ValueError("unavailable insights require an absence reason")
            if self.exact_total is not None or self.display_total is not None:
                raise ValueError("unavailable insights must not present totals")
            if self.difference_from_listing_price is not None:
                raise ValueError("unavailable insights must not present a difference")
            if self.absence_reason is InsightAbsenceReason.ESTIMATE_NOT_PROVIDED:
                if self.comparability is not None or self.estimate_id is not None:
                    raise ValueError(
                        "missing-estimate insights must not carry estimate evidence"
                    )
            elif (
                self.comparability is None
                or self.comparability.status is not ComparabilityStatus.REJECTED
            ):
                raise ValueError(
                    "rejected comparability must be preserved for unavailable insights"
                )

        if self.comparability is not None:
            if self.comparability.target_offer_key != self.target_offer_key:
                raise ValueError("comparability target does not match the insight target")
            if self.estimate_id is not None and (
                self.comparability.estimate_id != self.estimate_id
            ):
                raise ValueError("comparability estimate does not match the insight")


def build_landed_cost_insight(
    target: TargetOfferContext,
    estimate: LandedCostEstimateReference | None,
    policy: ComparabilityPolicy,
) -> LandedCostInsight:
    """Build a target-only insight from an already-authorized estimate input.

    Owner-scoped loading and authorization belong to the future application
    layer. This function only evaluates supplied immutable values.
    """

    if not isinstance(target, TargetOfferContext):
        raise TypeError("target must be a TargetOfferContext")
    if estimate is not None and not isinstance(
        estimate, LandedCostEstimateReference
    ):
        raise TypeError("estimate must be a LandedCostEstimateReference or None")
    if not isinstance(policy, ComparabilityPolicy):
        raise TypeError("policy must be a ComparabilityPolicy")

    warnings: list[InsightWarning] = [
        InsightWarning(
            InsightWarningCode.ESTIMATE_IS_NOT_FINAL_COST,
            (
                "Landed cost is an estimate, not a final checkout amount, "
                "customs declaration or legal guarantee."
            ),
        )
    ]
    if target.offer.price.currency != SUPPORTED_DISPLAY_CURRENCY:
        warnings.append(
            InsightWarning(
                InsightWarningCode.LISTING_CURRENCY_DIFFERS,
                (
                    f"Listing price is in {target.offer.price.currency}; "
                    f"landed cost is shown in {SUPPORTED_DISPLAY_CURRENCY}."
                ),
            )
        )

    if estimate is None:
        return LandedCostInsight(
            status=InsightStatus.UNAVAILABLE,
            absence_reason=InsightAbsenceReason.ESTIMATE_NOT_PROVIDED,
            target_offer_key=target.offer.offer_key,
            listing_id=target.offer.listing_id,
            product_id=target.offer.product_id,
            estimate_id=None,
            estimate_listing_id=None,
            estimate_product_id=None,
            comparability=None,
            listing_price=target.offer.price,
            exact_total=None,
            display_total=None,
            display_currency=SUPPORTED_DISPLAY_CURRENCY,
            estimate_created_at=None,
            estimate_as_of=None,
            fx_snapshots=(),
            rule_references=(),
            difference_from_listing_price=None,
            warnings=tuple(warnings),
        )

    comparability = assess_estimate_comparability(estimate, target, policy)
    if comparability.status is ComparabilityStatus.REJECTED:
        warnings.append(
            InsightWarning(
                InsightWarningCode.COMPARABILITY_REJECTED,
                "Rejected: "
                + ", ".join(reason.value for reason in comparability.reasons),
            )
        )
        return LandedCostInsight(
            status=InsightStatus.UNAVAILABLE,
            absence_reason=InsightAbsenceReason.COMPARABILITY_REJECTED,
            target_offer_key=target.offer.offer_key,
            listing_id=target.offer.listing_id,
            product_id=target.offer.product_id,
            estimate_id=estimate.estimate_id,
            estimate_listing_id=estimate.listing_id,
            estimate_product_id=estimate.product_id,
            comparability=comparability,
            listing_price=target.offer.price,
            exact_total=None,
            display_total=None,
            display_currency=SUPPORTED_DISPLAY_CURRENCY,
            estimate_created_at=estimate.created_at,
            estimate_as_of=estimate.as_of,
            fx_snapshots=estimate.fx_snapshots,
            rule_references=estimate.rule_references,
            difference_from_listing_price=None,
            warnings=tuple(warnings),
        )

    exact_total = estimate.exact_total
    display_total = estimate.total
    difference = (
        exact_total - target.offer.price
        if exact_total is not None
        and target.offer.price.currency == SUPPORTED_DISPLAY_CURRENCY
        else None
    )
    return LandedCostInsight(
        status=InsightStatus.AVAILABLE,
        absence_reason=None,
        target_offer_key=target.offer.offer_key,
        listing_id=target.offer.listing_id,
        product_id=target.offer.product_id,
        estimate_id=estimate.estimate_id,
        estimate_listing_id=estimate.listing_id,
        estimate_product_id=estimate.product_id,
        comparability=comparability,
        listing_price=target.offer.price,
        exact_total=exact_total,
        display_total=display_total,
        display_currency=SUPPORTED_DISPLAY_CURRENCY,
        estimate_created_at=estimate.created_at,
        estimate_as_of=estimate.as_of,
        fx_snapshots=estimate.fx_snapshots,
        rule_references=estimate.rule_references,
        difference_from_listing_price=difference,
        warnings=tuple(warnings),
    )
