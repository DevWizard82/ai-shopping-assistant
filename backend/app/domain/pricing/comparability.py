"""Pure comparability contract between an A3 estimate and an A4 offer.

This module never loads an estimate, queries a database or authorizes a user.
Ownership is carried as context; the application layer must enforce it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from uuid import UUID

from app.customs.rules import ImportRegime
from app.domain.landed_cost.components import CostStatus, RuleReference
from app.domain.landed_cost.results import EstimateStatus
from app.domain.money import Money
from app.domain.pricing.comparison import Offer
from app.fx.freshness import FreshnessPolicy, FreshnessStatus
from app.fx.snapshot import ExchangeRateSnapshot

REQUIRED_CURRENCY = "MAD"


class ComparabilityStatus(StrEnum):
    COMPARABLE = "comparable"
    REJECTED = "rejected"


class ComparabilityReason(StrEnum):
    OWNER_MISMATCH = "owner_mismatch"
    LISTING_MISSING = "listing_missing"
    LISTING_MISMATCH = "listing_mismatch"
    PRODUCT_MISSING = "product_missing"
    PRODUCT_MISMATCH = "product_mismatch"
    QUANTITY_MISSING = "quantity_missing"
    QUANTITY_MISMATCH = "quantity_mismatch"
    DESTINATION_MISSING = "destination_missing"
    DESTINATION_MISMATCH = "destination_mismatch"
    REGIME_MISSING = "regime_missing"
    REGIME_MISMATCH = "regime_mismatch"
    HS_MISSING = "hs_missing"
    HS_MISMATCH = "hs_mismatch"
    ORIGIN_MISSING = "origin_missing"
    ORIGIN_MISMATCH = "origin_mismatch"
    CURRENCY_UNSUPPORTED = "currency_unsupported"
    ESTIMATE_NOT_COMPLETE = "estimate_not_complete"
    TOTAL_MISSING = "total_missing"
    UNKNOWN_LINE = "unknown_line"
    ESTIMATED_LINE = "estimated_line"
    CUSTOMS_UNRESOLVED = "customs_unresolved"
    ESTIMATE_STALE = "estimate_stale"
    ESTIMATE_FUTURE_TIMESTAMP = "estimate_future_timestamp"
    ESTIMATE_INVALID_TIMESTAMP = "estimate_invalid_timestamp"
    FX_MISSING_TIMESTAMP = "fx_missing_timestamp"
    FX_STALE = "fx_stale"
    FX_FUTURE_TIMESTAMP = "fx_future_timestamp"
    FX_INVALID_TIMESTAMP = "fx_invalid_timestamp"


def _aware(value: object, name: str) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError(f"{name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _optional_text(value: object, name: str) -> str | None:
    if value is None:
        return None
    return _text(value, name)


def _country(value: object, name: str) -> str | None:
    if value is None:
        return None
    text = _text(value, name).upper()
    if len(text) != 2 or not text.isalpha():
        raise ValueError(f"{name} must be a two-letter country code")
    return text


@dataclass(frozen=True, slots=True)
class LandedCostEstimateReference:
    """The A3 facts needed for comparability, supplied by the caller."""

    estimate_id: UUID
    owner_id: UUID
    listing_id: UUID | None
    product_id: UUID | None
    status: EstimateStatus
    display_currency: str
    exact_total: Money | None
    total: Money | None
    line_statuses: tuple[CostStatus, ...]
    customs_status: str
    created_at: datetime
    as_of: date
    fx_snapshots: tuple[ExchangeRateSnapshot, ...] = ()
    rule_references: tuple[RuleReference, ...] = ()
    quantity: int | None = None
    destination_country: str | None = None
    import_regime: ImportRegime | None = None
    hs_code: str | None = None
    country_of_origin: str | None = None

    def __post_init__(self) -> None:
        for name in ("estimate_id", "owner_id"):
            if not isinstance(getattr(self, name), UUID):
                raise TypeError(f"{name} must be a UUID")
        for name in ("listing_id", "product_id"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, UUID):
                raise TypeError(f"{name} must be a UUID or None")
        if not isinstance(self.status, EstimateStatus):
            raise TypeError("status must be an EstimateStatus")
        Money(0, self.display_currency)
        for name in ("exact_total", "total"):
            value = getattr(self, name)
            if value is not None:
                if not isinstance(value, Money):
                    raise TypeError(f"{name} must be a Money or None")
                if value.currency != self.display_currency:
                    raise ValueError(f"{name} currency must match display_currency")
        if not isinstance(self.line_statuses, tuple) or not all(
            isinstance(status, CostStatus) for status in self.line_statuses
        ):
            raise TypeError("line_statuses must be a tuple of CostStatus values")
        object.__setattr__(
            self, "customs_status", _text(self.customs_status, "customs_status")
        )
        _aware(self.created_at, "created_at")
        if not isinstance(self.as_of, date):
            raise TypeError("as_of must be a date")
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
        if self.quantity is not None and (
            isinstance(self.quantity, bool)
            or not isinstance(self.quantity, int)
            or self.quantity < 1
        ):
            raise ValueError("quantity must be a positive integer or None")
        object.__setattr__(
            self,
            "destination_country",
            _country(self.destination_country, "destination_country"),
        )
        if self.import_regime is not None and not isinstance(
            self.import_regime, ImportRegime
        ):
            raise TypeError("import_regime must be an ImportRegime or None")
        object.__setattr__(self, "hs_code", _optional_text(self.hs_code, "hs_code"))
        object.__setattr__(
            self,
            "country_of_origin",
            _country(self.country_of_origin, "country_of_origin"),
        )


@dataclass(frozen=True, slots=True)
class TargetOfferContext:
    """The target offer plus the scenario facts needed for comparability."""

    offer: Offer
    requester_id: UUID
    quantity: int | None = None
    destination_country: str | None = None
    import_regime: ImportRegime | None = None
    hs_code: str | None = None
    country_of_origin: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.offer, Offer):
            raise TypeError("offer must be an Offer")
        if not isinstance(self.requester_id, UUID):
            raise TypeError("requester_id must be a UUID")
        if self.quantity is not None and (
            isinstance(self.quantity, bool)
            or not isinstance(self.quantity, int)
            or self.quantity < 1
        ):
            raise ValueError("quantity must be a positive integer or None")
        object.__setattr__(
            self,
            "destination_country",
            _country(self.destination_country, "destination_country"),
        )
        if self.import_regime is not None and not isinstance(
            self.import_regime, ImportRegime
        ):
            raise TypeError("import_regime must be an ImportRegime or None")
        object.__setattr__(self, "hs_code", _optional_text(self.hs_code, "hs_code"))
        object.__setattr__(
            self,
            "country_of_origin",
            _country(self.country_of_origin, "country_of_origin"),
        )


@dataclass(frozen=True, slots=True)
class ComparabilityPolicy:
    """Explicit evaluation time, freshness and required-context policy."""

    as_of: datetime
    estimate_freshness: FreshnessPolicy
    fx_freshness: FreshnessPolicy
    require_quantity: bool = True
    require_destination: bool = True
    require_import_regime: bool = True
    require_hs_code: bool = True
    require_origin: bool = True

    def __post_init__(self) -> None:
        _aware(self.as_of, "as_of")
        if not isinstance(self.estimate_freshness, FreshnessPolicy):
            raise TypeError("estimate_freshness must be a FreshnessPolicy")
        if not isinstance(self.fx_freshness, FreshnessPolicy):
            raise TypeError("fx_freshness must be a FreshnessPolicy")
        for name in (
            "require_quantity",
            "require_destination",
            "require_import_regime",
            "require_hs_code",
            "require_origin",
        ):
            if not isinstance(getattr(self, name), bool):
                raise TypeError(f"{name} must be a bool")


@dataclass(frozen=True, slots=True)
class EstimateComparability:
    status: ComparabilityStatus
    reasons: tuple[ComparabilityReason, ...]
    estimate_id: UUID
    target_offer_key: str
    owner_matches: bool
    listing_matches: bool | None
    product_matches: bool | None
    quantity_comparable: bool | None
    destination_comparable: bool | None
    import_regime_comparable: bool | None
    hs_code_comparable: bool | None
    origin_comparable: bool | None
    currency_supported: bool
    estimate_complete: bool
    estimate_fresh: bool
    fx_fresh: bool
    estimate_age: timedelta | None
    evaluated_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.status, ComparabilityStatus):
            raise TypeError("status must be a ComparabilityStatus")
        if not isinstance(self.reasons, tuple) or not all(
            isinstance(reason, ComparabilityReason) for reason in self.reasons
        ):
            raise TypeError("reasons must be a tuple of ComparabilityReason values")
        if self.status is ComparabilityStatus.COMPARABLE and self.reasons:
            raise ValueError("comparable results must not carry rejection reasons")
        if self.status is ComparabilityStatus.REJECTED and not self.reasons:
            raise ValueError("rejected results require at least one reason")
        if not isinstance(self.estimate_id, UUID):
            raise TypeError("estimate_id must be a UUID")
        _text(self.target_offer_key, "target_offer_key")
        for name in (
            "owner_matches",
            "currency_supported",
            "estimate_complete",
            "estimate_fresh",
            "fx_fresh",
        ):
            if not isinstance(getattr(self, name), bool):
                raise TypeError(f"{name} must be a bool")
        for name in (
            "listing_matches",
            "product_matches",
            "quantity_comparable",
            "destination_comparable",
            "import_regime_comparable",
            "hs_code_comparable",
            "origin_comparable",
        ):
            value = getattr(self, name)
            if value is not None and not isinstance(value, bool):
                raise TypeError(f"{name} must be a bool or None")
        if self.estimate_age is not None and not isinstance(self.estimate_age, timedelta):
            raise TypeError("estimate_age must be a timedelta or None")
        _aware(self.evaluated_at, "evaluated_at")


def _matches(
    left,
    right,
    *,
    required: bool,
    missing: ComparabilityReason,
    mismatch: ComparabilityReason,
    reasons: list[ComparabilityReason],
) -> bool | None:
    if left is None or right is None:
        if required:
            reasons.append(missing)
        return None
    if left != right:
        reasons.append(mismatch)
        return False
    return True


def assess_estimate_comparability(
    estimate: LandedCostEstimateReference,
    target: TargetOfferContext,
    policy: ComparabilityPolicy,
) -> EstimateComparability:
    """Check identity, scenario, completeness and freshness.

    Ownership is only compared as context. This function does not authorize.
    """

    if not isinstance(estimate, LandedCostEstimateReference):
        raise TypeError("estimate must be a LandedCostEstimateReference")
    if not isinstance(target, TargetOfferContext):
        raise TypeError("target must be a TargetOfferContext")
    if not isinstance(policy, ComparabilityPolicy):
        raise TypeError("policy must be a ComparabilityPolicy")

    reasons: list[ComparabilityReason] = []
    owner_matches = estimate.owner_id == target.requester_id
    if not owner_matches:
        reasons.append(ComparabilityReason.OWNER_MISMATCH)

    listing_matches = _matches(
        estimate.listing_id,
        target.offer.listing_id,
        required=True,
        missing=ComparabilityReason.LISTING_MISSING,
        mismatch=ComparabilityReason.LISTING_MISMATCH,
        reasons=reasons,
    )
    product_matches = _matches(
        estimate.product_id,
        target.offer.product_id,
        required=True,
        missing=ComparabilityReason.PRODUCT_MISSING,
        mismatch=ComparabilityReason.PRODUCT_MISMATCH,
        reasons=reasons,
    )
    quantity_comparable = _matches(
        estimate.quantity,
        target.quantity,
        required=policy.require_quantity,
        missing=ComparabilityReason.QUANTITY_MISSING,
        mismatch=ComparabilityReason.QUANTITY_MISMATCH,
        reasons=reasons,
    )
    destination_comparable = _matches(
        estimate.destination_country,
        target.destination_country,
        required=policy.require_destination,
        missing=ComparabilityReason.DESTINATION_MISSING,
        mismatch=ComparabilityReason.DESTINATION_MISMATCH,
        reasons=reasons,
    )
    import_regime_comparable = _matches(
        estimate.import_regime,
        target.import_regime,
        required=policy.require_import_regime,
        missing=ComparabilityReason.REGIME_MISSING,
        mismatch=ComparabilityReason.REGIME_MISMATCH,
        reasons=reasons,
    )
    hs_code_comparable = _matches(
        estimate.hs_code,
        target.hs_code,
        required=policy.require_hs_code,
        missing=ComparabilityReason.HS_MISSING,
        mismatch=ComparabilityReason.HS_MISMATCH,
        reasons=reasons,
    )
    origin_comparable = _matches(
        estimate.country_of_origin,
        target.country_of_origin,
        required=policy.require_origin,
        missing=ComparabilityReason.ORIGIN_MISSING,
        mismatch=ComparabilityReason.ORIGIN_MISMATCH,
        reasons=reasons,
    )

    currency_supported = (
        estimate.display_currency == REQUIRED_CURRENCY
        and estimate.exact_total is not None
        and estimate.exact_total.currency == REQUIRED_CURRENCY
        and estimate.total is not None
        and estimate.total.currency == REQUIRED_CURRENCY
    )
    if estimate.display_currency != REQUIRED_CURRENCY:
        reasons.append(ComparabilityReason.CURRENCY_UNSUPPORTED)

    estimate_complete = True
    if estimate.status is not EstimateStatus.COMPLETE:
        reasons.append(ComparabilityReason.ESTIMATE_NOT_COMPLETE)
        estimate_complete = False
    if estimate.exact_total is None or estimate.total is None:
        reasons.append(ComparabilityReason.TOTAL_MISSING)
        estimate_complete = False
    if any(status is CostStatus.UNKNOWN for status in estimate.line_statuses):
        reasons.append(ComparabilityReason.UNKNOWN_LINE)
        estimate_complete = False
    if any(status is CostStatus.ESTIMATED for status in estimate.line_statuses):
        reasons.append(ComparabilityReason.ESTIMATED_LINE)
        estimate_complete = False
    if estimate.customs_status != "resolved":
        reasons.append(ComparabilityReason.CUSTOMS_UNRESOLVED)
        estimate_complete = False

    age = policy.as_of - estimate.created_at
    estimate_decision = policy.estimate_freshness.evaluate(
        estimate.created_at, policy.as_of
    )
    estimate_fresh = estimate_decision.accepted
    if not estimate_fresh:
        if estimate_decision.status is FreshnessStatus.FUTURE_TIMESTAMP:
            reasons.append(ComparabilityReason.ESTIMATE_FUTURE_TIMESTAMP)
        elif estimate_decision.status is FreshnessStatus.INVALID_TIMESTAMP:
            reasons.append(ComparabilityReason.ESTIMATE_INVALID_TIMESTAMP)
        else:
            reasons.append(ComparabilityReason.ESTIMATE_STALE)

    fx_fresh = True
    for snapshot in estimate.fx_snapshots:
        decision = policy.fx_freshness.evaluate(
            getattr(snapshot, "observed_at", None), policy.as_of
        )
        if decision.accepted:
            continue
        fx_fresh = False
        mapping = {
            FreshnessStatus.MISSING_TIMESTAMP: ComparabilityReason.FX_MISSING_TIMESTAMP,
            FreshnessStatus.STALE: ComparabilityReason.FX_STALE,
            FreshnessStatus.FUTURE_TIMESTAMP: ComparabilityReason.FX_FUTURE_TIMESTAMP,
            FreshnessStatus.INVALID_TIMESTAMP: ComparabilityReason.FX_INVALID_TIMESTAMP,
        }
        reasons.append(mapping[decision.status])

    unique_reasons = tuple(dict.fromkeys(reasons))
    return EstimateComparability(
        status=(
            ComparabilityStatus.COMPARABLE
            if not unique_reasons
            else ComparabilityStatus.REJECTED
        ),
        reasons=unique_reasons,
        estimate_id=estimate.estimate_id,
        target_offer_key=target.offer.offer_key,
        owner_matches=owner_matches,
        listing_matches=listing_matches,
        product_matches=product_matches,
        quantity_comparable=quantity_comparable,
        destination_comparable=destination_comparable,
        import_regime_comparable=import_regime_comparable,
        hs_code_comparable=hs_code_comparable,
        origin_comparable=origin_comparable,
        currency_supported=currency_supported,
        estimate_complete=estimate_complete,
        estimate_fresh=estimate_fresh,
        fx_fresh=fx_fresh,
        estimate_age=age,
        evaluated_at=policy.as_of,
    )
