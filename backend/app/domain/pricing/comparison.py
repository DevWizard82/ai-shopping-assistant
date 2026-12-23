"""Deterministic, currency-aware comparison of offers for one product."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID

from app.domain.landed_cost.rounding import RoundingPolicy
from app.domain.money import Money
from app.fx.freshness import FreshnessPolicy, FreshnessStatus
from app.fx.snapshot import ExchangeRateSnapshot


class OfferExclusionReason(StrEnum):
    DIFFERENT_PRODUCT = "different_product"
    CONDITION_NOT_ALLOWED = "condition_not_allowed"
    AVAILABILITY_NOT_ALLOWED = "availability_not_allowed"
    STALE_OBSERVATION = "stale_observation"
    FUTURE_OBSERVATION = "future_observation"
    FX_MISSING = "fx_missing"
    FX_WRONG_PAIR = "fx_wrong_pair"
    FX_STALE = "fx_stale"
    FX_TIMESTAMP_MISSING = "fx_timestamp_missing"
    FX_TIMESTAMP_FUTURE = "fx_timestamp_future"
    FX_TIMESTAMP_INVALID = "fx_timestamp_invalid"


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _aware(value: object, name: str) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError(f"{name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value


@dataclass(frozen=True, slots=True)
class Offer:
    """One catalogue offer with explicit identity and provenance."""

    offer_key: str
    product_id: UUID
    listing_id: UUID
    retailer_id: UUID
    price: Money
    observed_at: datetime
    source: str
    availability: str | None = None
    condition: str | None = None
    fx_snapshot: ExchangeRateSnapshot | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "offer_key", _text(self.offer_key, "offer_key"))
        for name in ("product_id", "listing_id", "retailer_id"):
            if not isinstance(getattr(self, name), UUID):
                raise TypeError(f"{name} must be a UUID")
        if not isinstance(self.price, Money):
            raise TypeError("price must be a Money value")
        if self.price.amount < 0:
            raise ValueError("offer price must not be negative")
        _aware(self.observed_at, "observed_at")
        object.__setattr__(self, "source", _text(self.source, "source"))
        for name in ("availability", "condition"):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, _text(value, name))
        if self.fx_snapshot is not None and not isinstance(
            self.fx_snapshot, ExchangeRateSnapshot
        ):
            raise TypeError("fx_snapshot must be an ExchangeRateSnapshot or None")


@dataclass(frozen=True, slots=True)
class ComparisonPolicy:
    """Explicit rules for deciding whether offers are comparable."""

    target_product_id: UUID
    target_currency: str
    as_of: datetime
    max_observation_age: timedelta
    allowed_conditions: frozenset[str]
    allowed_availability: frozenset[str]
    fx_freshness: FreshnessPolicy
    approved_equivalent_product_ids: frozenset[UUID] = frozenset()
    comparison_scale: int = 2
    rounding_mode: str = "ROUND_HALF_UP"

    def __post_init__(self) -> None:
        if not isinstance(self.target_product_id, UUID):
            raise TypeError("target_product_id must be a UUID")
        object.__setattr__(
            self,
            "target_currency",
            Money(0, self.target_currency).currency,
        )
        _aware(self.as_of, "as_of")
        if not isinstance(self.max_observation_age, timedelta):
            raise TypeError("max_observation_age must be a timedelta")
        if self.max_observation_age <= timedelta(0):
            raise ValueError("max_observation_age must be positive")
        for name, values in (
            ("allowed_conditions", self.allowed_conditions),
            ("allowed_availability", self.allowed_availability),
        ):
            if not isinstance(values, frozenset) or not all(
                isinstance(value, str) and value.strip() for value in values
            ):
                raise TypeError(f"{name} must be a frozenset of non-empty strings")
        if not isinstance(self.fx_freshness, FreshnessPolicy):
            raise TypeError("fx_freshness must be a FreshnessPolicy")
        if not isinstance(self.approved_equivalent_product_ids, frozenset) or not all(
            isinstance(value, UUID) for value in self.approved_equivalent_product_ids
        ):
            raise TypeError(
                "approved_equivalent_product_ids must be a frozenset of UUIDs"
            )
        RoundingPolicy(self.comparison_scale, self.rounding_mode)

    def product_is_comparable(self, product_id: UUID) -> bool:
        return (
            product_id == self.target_product_id
            or product_id in self.approved_equivalent_product_ids
        )


@dataclass(frozen=True, slots=True)
class OfferExclusion:
    offer_key: str
    reason: OfferExclusionReason
    detail: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "offer_key", _text(self.offer_key, "offer_key"))
        if not isinstance(self.reason, OfferExclusionReason):
            raise TypeError("reason must be an OfferExclusionReason")
        object.__setattr__(self, "detail", _text(self.detail, "detail"))


@dataclass(frozen=True, slots=True)
class RankedOffer:
    """A comparable offer with exact and display converted prices."""

    rank: int
    offer: Offer
    exact_comparison_price: Money
    comparison_price: Money
    fx_snapshot: ExchangeRateSnapshot | None
    observation_age: timedelta

    def __post_init__(self) -> None:
        if isinstance(self.rank, bool) or not isinstance(self.rank, int) or self.rank < 1:
            raise ValueError("rank must be a positive integer")
        if not isinstance(self.offer, Offer):
            raise TypeError("offer must be an Offer")
        for name in ("exact_comparison_price", "comparison_price"):
            value = getattr(self, name)
            if not isinstance(value, Money):
                raise TypeError(f"{name} must be a Money value")
        if self.fx_snapshot is not None and not isinstance(
            self.fx_snapshot, ExchangeRateSnapshot
        ):
            raise TypeError("fx_snapshot must be an ExchangeRateSnapshot or None")
        if not isinstance(self.observation_age, timedelta):
            raise TypeError("observation_age must be a timedelta")


@dataclass(frozen=True, slots=True)
class OfferComparison:
    target_product_id: UUID
    target_currency: str
    as_of: datetime
    comparable: tuple[RankedOffer, ...]
    excluded: tuple[OfferExclusion, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.target_product_id, UUID):
            raise TypeError("target_product_id must be a UUID")
        Money(0, self.target_currency)
        _aware(self.as_of, "as_of")
        if not isinstance(self.comparable, tuple) or not all(
            isinstance(item, RankedOffer) for item in self.comparable
        ):
            raise TypeError("comparable must be a tuple of RankedOffer values")
        if [item.rank for item in self.comparable] != list(
            range(1, len(self.comparable) + 1)
        ):
            raise ValueError("comparable ranks must be sequential from 1")
        if not isinstance(self.excluded, tuple) or not all(
            isinstance(item, OfferExclusion) for item in self.excluded
        ):
            raise TypeError("excluded must be a tuple of OfferExclusion values")

    @property
    def has_comparable(self) -> bool:
        return bool(self.comparable)


def compare_offers(
    offers: tuple[Offer, ...] | list[Offer],
    policy: ComparisonPolicy,
) -> OfferComparison:
    """Compare offers without inferring product identity or FX direction."""

    if not isinstance(policy, ComparisonPolicy):
        raise TypeError("policy must be a ComparisonPolicy")

    comparable: list[RankedOffer] = []
    excluded: list[OfferExclusion] = []
    seen_keys: set[str] = set()
    rounding = RoundingPolicy(policy.comparison_scale, policy.rounding_mode)

    for offer in offers:
        if not isinstance(offer, Offer):
            raise TypeError("offers must contain Offer values")
        if offer.offer_key in seen_keys:
            raise ValueError(f"duplicate offer_key: {offer.offer_key!r}")
        seen_keys.add(offer.offer_key)

        if not policy.product_is_comparable(offer.product_id):
            excluded.append(
                OfferExclusion(
                    offer.offer_key,
                    OfferExclusionReason.DIFFERENT_PRODUCT,
                    f"product {offer.product_id} is not the target or approved equivalent",
                )
            )
            continue

        condition = offer.condition or "unknown"
        if condition not in policy.allowed_conditions:
            excluded.append(
                OfferExclusion(
                    offer.offer_key,
                    OfferExclusionReason.CONDITION_NOT_ALLOWED,
                    f"condition {condition!r} is not allowed",
                )
            )
            continue

        availability = offer.availability or "unknown"
        if availability not in policy.allowed_availability:
            excluded.append(
                OfferExclusion(
                    offer.offer_key,
                    OfferExclusionReason.AVAILABILITY_NOT_ALLOWED,
                    f"availability {availability!r} is not allowed",
                )
            )
            continue

        age = policy.as_of - offer.observed_at
        if age < timedelta(0):
            excluded.append(
                OfferExclusion(
                    offer.offer_key,
                    OfferExclusionReason.FUTURE_OBSERVATION,
                    "offer observation is after as_of",
                )
            )
            continue
        if age > policy.max_observation_age:
            excluded.append(
                OfferExclusion(
                    offer.offer_key,
                    OfferExclusionReason.STALE_OBSERVATION,
                    f"offer age {age} exceeds {policy.max_observation_age}",
                )
            )
            continue

        if offer.price.currency == policy.target_currency:
            exact = offer.price
            snapshot = None
        else:
            snapshot = offer.fx_snapshot
            if snapshot is None:
                excluded.append(
                    OfferExclusion(
                        offer.offer_key,
                        OfferExclusionReason.FX_MISSING,
                        f"no {offer.price.currency}->{policy.target_currency} rate",
                    )
                )
                continue
            if (
                snapshot.base != offer.price.currency
                or snapshot.quote != policy.target_currency
            ):
                excluded.append(
                    OfferExclusion(
                        offer.offer_key,
                        OfferExclusionReason.FX_WRONG_PAIR,
                        (
                            f"needed {offer.price.currency}->{policy.target_currency}, "
                            f"got {snapshot.base}->{snapshot.quote}"
                        ),
                    )
                )
                continue

            decision = policy.fx_freshness.evaluate(snapshot.observed_at, policy.as_of)
            if not decision.accepted:
                reason = {
                    FreshnessStatus.STALE: OfferExclusionReason.FX_STALE,
                    FreshnessStatus.MISSING_TIMESTAMP: OfferExclusionReason.FX_TIMESTAMP_MISSING,
                    FreshnessStatus.FUTURE_TIMESTAMP: OfferExclusionReason.FX_TIMESTAMP_FUTURE,
                    FreshnessStatus.INVALID_TIMESTAMP: OfferExclusionReason.FX_TIMESTAMP_INVALID,
                }.get(decision.status, OfferExclusionReason.FX_STALE)
                excluded.append(
                    OfferExclusion(offer.offer_key, reason, decision.reason)
                )
                continue

            exact = offer.price.convert(snapshot.rate, policy.target_currency)

        comparable.append(
            RankedOffer(
                rank=len(comparable) + 1,
                offer=offer,
                exact_comparison_price=exact,
                comparison_price=rounding.apply(exact),
                fx_snapshot=snapshot,
                observation_age=age,
            )
        )

    # Stable sorts from least to most significant: price, then freshest, then
    # identity tie-breakers.
    comparable.sort(
        key=lambda item: (
            str(item.offer.listing_id),
            str(item.offer.retailer_id),
            item.offer.offer_key,
        )
    )
    comparable.sort(key=lambda item: item.offer.observed_at, reverse=True)
    comparable.sort(key=lambda item: item.exact_comparison_price.amount)

    ranked = tuple(
        RankedOffer(
            rank=index,
            offer=item.offer,
            exact_comparison_price=item.exact_comparison_price,
            comparison_price=item.comparison_price,
            fx_snapshot=item.fx_snapshot,
            observation_age=item.observation_age,
        )
        for index, item in enumerate(comparable, start=1)
    )
    return OfferComparison(
        target_product_id=policy.target_product_id,
        target_currency=policy.target_currency,
        as_of=policy.as_of,
        comparable=ranked,
        excluded=tuple(excluded),
    )
