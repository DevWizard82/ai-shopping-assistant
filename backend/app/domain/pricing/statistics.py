"""Deterministic, currency-isolated price statistics.

All monetary inputs are :class:`Money` values. Aggregates are computed with
integer/Decimal arithmetic under explicit local contexts; binary floats are
never used. No FX conversion is performed here.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, localcontext
from enum import StrEnum
from uuid import UUID

from app.domain.money import Money


class MixedCurrencyError(ValueError):
    """Observations in one calculation must share one currency."""


class Confidence(StrEnum):
    INSUFFICIENT_DATA = "insufficient_data"
    LIMITED_DATA = "limited_data"
    SUFFICIENT_DATA = "sufficient_data"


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


@dataclass(frozen=True, slots=True)
class PriceObservation:
    """One eligible-format price observation from A4.2."""

    listing_reference: UUID
    observation_key: str
    amount: Money
    observed_at: datetime
    recorded_at: datetime
    source_kind: str
    availability: str | None = None
    condition: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.listing_reference, UUID):
            raise TypeError("listing_reference must be a UUID")
        object.__setattr__(
            self, "observation_key", _text(self.observation_key, "observation_key")
        )
        if not isinstance(self.amount, Money):
            raise TypeError("amount must be a Money value")
        if self.amount.amount < 0:
            raise ValueError("price observations must not be negative")
        _aware(self.observed_at, "observed_at")
        _aware(self.recorded_at, "recorded_at")
        object.__setattr__(self, "source_kind", _text(self.source_kind, "source_kind"))
        object.__setattr__(
            self, "availability", _optional_text(self.availability, "availability")
        )
        object.__setattr__(
            self, "condition", _optional_text(self.condition, "condition")
        )


@dataclass(frozen=True, slots=True)
class ExcludedObservations:
    future: int = 0
    before_window: int = 0
    at_or_after_window: int = 0
    legacy: int = 0
    duplicate: int = 0

    def __post_init__(self) -> None:
        for name, value in (
            ("future", self.future),
            ("before_window", self.before_window),
            ("at_or_after_window", self.at_or_after_window),
            ("legacy", self.legacy),
            ("duplicate", self.duplicate),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")

    @property
    def total(self) -> int:
        return (
            self.future
            + self.before_window
            + self.at_or_after_window
            + self.legacy
            + self.duplicate
        )


@dataclass(frozen=True, slots=True)
class StatisticsPolicy:
    """Explicit window, freshness and sample-size policy.

    ``window_from`` is inclusive and ``window_to`` is exclusive. Observations
    after ``as_of`` are always excluded. No default stale window is assumed:
    ``max_age=None`` disables staleness classification.
    """

    as_of: datetime
    window_from: datetime | None = None
    window_to: datetime | None = None
    max_age: timedelta | None = None
    min_limited: int = 2
    min_sufficient: int = 5
    include_legacy: bool = True
    result_scale: int = 8
    percentage_scale: int = 4
    volatility_scale: int = 8

    def __post_init__(self) -> None:
        _aware(self.as_of, "as_of")
        if self.window_from is not None:
            _aware(self.window_from, "window_from")
        if self.window_to is not None:
            _aware(self.window_to, "window_to")
        if (
            self.window_from is not None
            and self.window_to is not None
            and self.window_from >= self.window_to
        ):
            raise ValueError("window_from must be before window_to")
        if self.max_age is not None:
            if not isinstance(self.max_age, timedelta):
                raise TypeError("max_age must be a timedelta or None")
            if self.max_age <= timedelta(0):
                raise ValueError("max_age must be positive")
        for name in ("min_limited", "min_sufficient"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer")
        if self.min_limited < 2:
            raise ValueError("min_limited must be at least 2")
        if self.min_sufficient < self.min_limited:
            raise ValueError("min_sufficient must be at least min_limited")
        if not isinstance(self.include_legacy, bool):
            raise TypeError("include_legacy must be a bool")
        for name in ("result_scale", "percentage_scale", "volatility_scale"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class PriceStatistics:
    """Currency-preserving statistical summary of an eligible sample."""

    currency: str | None
    raw_observation_count: int
    eligible_observation_count: int
    excluded: ExcludedObservations
    minimum: Money | None
    maximum: Money | None
    mean: Money | None
    median: Money | None
    latest: Money | None
    price_range: Money | None
    standard_deviation: Money | None
    percentage_difference_from_mean: Decimal | None
    confidence: Confidence
    latest_observed_at: datetime | None
    latest_age: timedelta | None
    is_stale: bool
    as_of: datetime
    window_from: datetime | None
    window_to: datetime | None

    def __post_init__(self) -> None:
        if self.currency is not None:
            Money(0, self.currency)
        for name in ("raw_observation_count", "eligible_observation_count"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if not isinstance(self.excluded, ExcludedObservations):
            raise TypeError("excluded must be ExcludedObservations")
        for name in (
            "minimum",
            "maximum",
            "mean",
            "median",
            "latest",
            "price_range",
            "standard_deviation",
        ):
            value = getattr(self, name)
            if value is not None:
                if not isinstance(value, Money):
                    raise TypeError(f"{name} must be a Money or None")
                if self.currency is None or value.currency != self.currency:
                    raise ValueError(f"{name} currency must match the result currency")
        if self.percentage_difference_from_mean is not None and not isinstance(
            self.percentage_difference_from_mean, Decimal
        ):
            raise TypeError("percentage_difference_from_mean must be a Decimal or None")
        if not isinstance(self.confidence, Confidence):
            raise TypeError("confidence must be a Confidence")
        _aware(self.as_of, "as_of")
        if self.latest_observed_at is not None:
            _aware(self.latest_observed_at, "latest_observed_at")
        if self.latest_age is not None and not isinstance(self.latest_age, timedelta):
            raise TypeError("latest_age must be a timedelta or None")
        if not isinstance(self.is_stale, bool):
            raise TypeError("is_stale must be a bool")


@contextmanager
def _local_context(precision: int):
    with localcontext() as context:
        context.prec = max(precision, 28)
        context.rounding = ROUND_HALF_UP
        yield context


def _quantize(value: Decimal, scale: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-scale), rounding=ROUND_HALF_UP)


def _scaled_integers(amounts: list[Decimal]) -> tuple[list[int], int]:
    scales = [max(0, -amount.as_tuple().exponent) for amount in amounts]
    scale = max(scales, default=0)
    integers = []
    for amount in amounts:
        sign, digits, exponent = amount.as_tuple()
        coefficient = int("".join(str(digit) for digit in digits)) if digits else 0
        if sign:
            coefficient = -coefficient
        integers.append(coefficient * 10 ** (exponent + scale))
    return integers, scale


def calculate_price_statistics(
    observations: tuple[PriceObservation, ...] | list[PriceObservation],
    policy: StatisticsPolicy,
) -> PriceStatistics:
    """Calculate exact, currency-isolated statistics for one observation set."""

    if not isinstance(policy, StatisticsPolicy):
        raise TypeError("policy must be a StatisticsPolicy")
    raw = tuple(observations)
    for observation in raw:
        if not isinstance(observation, PriceObservation):
            raise TypeError("observations must contain PriceObservation values")

    currencies = {observation.amount.currency for observation in raw}
    if len(currencies) > 1:
        raise MixedCurrencyError(
            "mixed currencies: " + ", ".join(sorted(currencies))
        )
    currency = next(iter(currencies), None)

    excluded = {"future": 0, "before_window": 0, "at_or_after_window": 0, "legacy": 0, "duplicate": 0}
    eligible: dict[str, PriceObservation] = {}
    ordered = sorted(
        raw,
        key=lambda item: (
            item.observed_at,
            item.recorded_at,
            item.observation_key,
        ),
    )
    for observation in ordered:
        if observation.observed_at > policy.as_of:
            excluded["future"] += 1
            continue
        if (
            policy.window_from is not None
            and observation.observed_at < policy.window_from
        ):
            excluded["before_window"] += 1
            continue
        if (
            policy.window_to is not None
            and observation.observed_at >= policy.window_to
        ):
            excluded["at_or_after_window"] += 1
            continue
        if observation.source_kind == "legacy" and not policy.include_legacy:
            excluded["legacy"] += 1
            continue
        canonical = observation.observation_key.split(":legacy:")[0]
        if canonical in eligible:
            excluded["duplicate"] += 1
            continue
        eligible[canonical] = observation

    sample = tuple(
        sorted(
            eligible.values(),
            key=lambda item: (item.observed_at, item.recorded_at, item.observation_key),
        )
    )
    excluded_value = ExcludedObservations(**excluded)
    count = len(sample)

    if count == 0:
        return PriceStatistics(
            currency=currency,
            raw_observation_count=len(raw),
            eligible_observation_count=0,
            excluded=excluded_value,
            minimum=None,
            maximum=None,
            mean=None,
            median=None,
            latest=None,
            price_range=None,
            standard_deviation=None,
            percentage_difference_from_mean=None,
            confidence=Confidence.INSUFFICIENT_DATA,
            latest_observed_at=None,
            latest_age=None,
            is_stale=False,
            as_of=policy.as_of,
            window_from=policy.window_from,
            window_to=policy.window_to,
        )

    amounts = [observation.amount for observation in sample]
    values = [amount.amount for amount in amounts]
    integers, scale = _scaled_integers(values)
    total_int = sum(integers)
    n = len(integers)

    ordered_amounts = sorted(
        zip(integers, amounts), key=lambda pair: (pair[0], pair[1].amount)
    )
    minimum = ordered_amounts[0][1]
    maximum = ordered_amounts[-1][1]
    latest = sample[-1].amount

    with _local_context(len(str(abs(total_int))) + policy.result_scale + 10) as context:
        context.rounding = ROUND_HALF_UP
        mean_value = _quantize(
            Decimal(total_int) / (Decimal(n) * Decimal(10**scale)),
            policy.result_scale,
        )

        sorted_integers = sorted(integers)
        if n % 2:
            median_int = Decimal(sorted_integers[n // 2])
        else:
            median_int = (
                Decimal(
                    sorted_integers[n // 2 - 1] + sorted_integers[n // 2]
                )
                / Decimal(2)
            )
        median_value = _quantize(
            median_int / Decimal(10**scale),
            policy.result_scale,
        )

    standard_deviation = None
    if n >= 2:
        variance_numerator = n * sum(value * value for value in integers) - total_int**2
        variance_numerator = max(variance_numerator, 0)
        with _local_context(
            len(str(variance_numerator)) + policy.volatility_scale + 10
        ) as context:
            context.rounding = ROUND_HALF_UP
            root = Decimal(variance_numerator).sqrt()
            sd = root / (Decimal(n) * Decimal(10**scale))
            standard_deviation = Money(
                _quantize(sd, policy.volatility_scale),
                currency,
            )

    percentage = None
    if n >= 2 and total_int != 0:
        with _local_context(
            len(str(abs(total_int))) + policy.percentage_scale + 20
        ) as context:
            context.rounding = ROUND_HALF_UP
            numerator = Decimal(integers[-1] * n - total_int) * Decimal(100)
            percentage = _quantize(
                numerator / Decimal(total_int),
                policy.percentage_scale,
            )

    confidence = (
        Confidence.INSUFFICIENT_DATA
        if n < policy.min_limited
        else Confidence.LIMITED_DATA
        if n < policy.min_sufficient
        else Confidence.SUFFICIENT_DATA
    )
    latest_age = policy.as_of - sample[-1].observed_at
    is_stale = policy.max_age is not None and latest_age > policy.max_age

    return PriceStatistics(
        currency=currency,
        raw_observation_count=len(raw),
        eligible_observation_count=n,
        excluded=excluded_value,
        minimum=minimum,
        maximum=maximum,
        mean=Money(mean_value, currency),
        median=Money(median_value, currency),
        latest=latest,
        price_range=maximum - minimum,
        standard_deviation=standard_deviation,
        percentage_difference_from_mean=percentage,
        confidence=confidence,
        latest_observed_at=sample[-1].observed_at,
        latest_age=latest_age,
        is_stale=is_stale,
        as_of=policy.as_of,
        window_from=policy.window_from,
        window_to=policy.window_to,
    )
