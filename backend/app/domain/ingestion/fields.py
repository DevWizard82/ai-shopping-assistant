"""Field-level extraction states shared by retailer adapters."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

__all__ = ["FieldExtraction", "FieldStatus"]


class FieldStatus(StrEnum):
    """Why a field does or does not have a value."""

    PRESENT = "present"
    MISSING = "missing"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class FieldExtraction[T]:
    """One extracted field with an explicit state.

    ``PRESENT`` requires a value and forbids an error. Every other state
    forbids a value; only ``FAILED`` may carry a safe error description.
    """

    status: FieldStatus
    value: T | None = None
    error: str | None = None

    def __post_init__(self) -> None:
        try:
            status = FieldStatus(self.status)
        except ValueError as exc:
            raise ValueError(f"unknown field status: {self.status!r}") from exc
        object.__setattr__(self, "status", status)

        if status is FieldStatus.PRESENT:
            if self.value is None:
                raise ValueError("PRESENT requires a value")
            if self.error is not None:
                raise ValueError("PRESENT must not carry an extraction error")
            return

        if self.value is not None:
            raise ValueError(f"{status.value} must not carry a value")

        if status is FieldStatus.FAILED:
            if self.error is not None:
                if not isinstance(self.error, str) or not self.error.strip():
                    raise ValueError("FAILED error must be a non-empty string")
                object.__setattr__(self, "error", self.error.strip())
        elif self.error is not None:
            raise ValueError("only FAILED may carry an extraction error")

    @classmethod
    def present(cls, value: T) -> FieldExtraction[T]:
        return cls(FieldStatus.PRESENT, value)

    @classmethod
    def missing(cls) -> FieldExtraction[T]:
        return cls(FieldStatus.MISSING)

    @classmethod
    def unavailable(cls) -> FieldExtraction[T]:
        return cls(FieldStatus.UNAVAILABLE)

    @classmethod
    def failed(cls, error: str) -> FieldExtraction[T]:
        return cls(FieldStatus.FAILED, error=error)
