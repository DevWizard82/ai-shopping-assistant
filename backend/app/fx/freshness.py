"""Explicit freshness policy for resolved exchange rates."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class TimestampPolicy(StrEnum):
    """What to do when a timestamp is missing or in the future."""

    ACCEPT = "accept"
    REJECT = "reject"


class FreshnessStatus(StrEnum):
    FRESH = "fresh"
    STALE = "stale"
    MISSING_TIMESTAMP = "missing_timestamp"
    FUTURE_TIMESTAMP = "future_timestamp"
    INVALID_TIMESTAMP = "invalid_timestamp"


@dataclass(frozen=True, slots=True)
class FreshnessDecision:
    """Explainable result of applying a policy to one observation time."""

    status: FreshnessStatus
    accepted: bool
    reason: str
    age: timedelta | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, FreshnessStatus):
            raise TypeError("status must be a FreshnessStatus")
        if not isinstance(self.accepted, bool):
            raise TypeError("accepted must be a bool")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason must be a non-empty string")
        if self.age is not None and not isinstance(self.age, timedelta):
            raise TypeError("age must be a timedelta or None")


@dataclass(frozen=True, slots=True)
class FreshnessPolicy:
    """Configurable maximum rate age and timestamp edge-case decisions.

    There is no default maximum age: the caller must choose one from its
    source's update cadence. Missing and future timestamps are rejected unless
    explicitly configured otherwise.
    """

    max_age: timedelta
    on_missing_timestamp: TimestampPolicy = TimestampPolicy.REJECT
    on_future_timestamp: TimestampPolicy = TimestampPolicy.REJECT

    def __post_init__(self) -> None:
        if not isinstance(self.max_age, timedelta):
            raise TypeError("max_age must be a timedelta")
        if self.max_age <= timedelta(0):
            raise ValueError("max_age must be positive")
        if not isinstance(self.on_missing_timestamp, TimestampPolicy):
            raise TypeError("on_missing_timestamp must be a TimestampPolicy")
        if not isinstance(self.on_future_timestamp, TimestampPolicy):
            raise TypeError("on_future_timestamp must be a TimestampPolicy")

    def evaluate(
        self,
        observed_at: datetime | None,
        now: datetime,
    ) -> FreshnessDecision:
        """Evaluate one observation timestamp against the injected now."""

        if (
            not isinstance(now, datetime)
            or now.tzinfo is None
            or now.utcoffset() is None
        ):
            raise ValueError("now must be a timezone-aware datetime")

        if observed_at is None:
            accepted = self.on_missing_timestamp is TimestampPolicy.ACCEPT
            return FreshnessDecision(
                status=FreshnessStatus.MISSING_TIMESTAMP,
                accepted=accepted,
                reason=(
                    "observation timestamp is missing and policy accepts it"
                    if accepted
                    else "observation timestamp is missing"
                ),
            )

        if (
            not isinstance(observed_at, datetime)
            or observed_at.tzinfo is None
            or observed_at.utcoffset() is None
        ):
            return FreshnessDecision(
                status=FreshnessStatus.INVALID_TIMESTAMP,
                accepted=False,
                reason="observation timestamp must be timezone-aware",
            )

        age = now - observed_at
        if age < timedelta(0):
            accepted = self.on_future_timestamp is TimestampPolicy.ACCEPT
            return FreshnessDecision(
                status=FreshnessStatus.FUTURE_TIMESTAMP,
                accepted=accepted,
                reason=(
                    "observation timestamp is in the future and policy accepts it"
                    if accepted
                    else "observation timestamp is in the future"
                ),
                age=age,
            )

        if age > self.max_age:
            return FreshnessDecision(
                status=FreshnessStatus.STALE,
                accepted=False,
                reason=(
                    f"rate age {age} exceeds maximum {self.max_age}"
                ),
                age=age,
            )

        return FreshnessDecision(
            status=FreshnessStatus.FRESH,
            accepted=True,
            reason="rate is within the configured maximum age",
            age=age,
        )
