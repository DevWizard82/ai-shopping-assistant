"""Explicit display-rounding policy, isolated from the ambient Decimal context."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, localcontext

from app.domain.money import Money


@dataclass(frozen=True, slots=True)
class RoundingPolicy:
    """Scale and rounding mode applied only at a defined boundary."""

    scale: int = 2
    rounding: str = ROUND_HALF_UP

    def __post_init__(self) -> None:
        # Money.quantize owns scale/rounding validation.
        Money(Decimal(0), "MAD").quantize(self.scale, self.rounding)

    def apply(self, money: Money) -> Money:
        """Quantize without reading or mutating the caller's Decimal context."""

        if not isinstance(money, Money):
            raise TypeError("money must be a Money value")

        # quantize() consults context precision. Use the adjusted exponent, not
        # the coefficient digit count: Decimal("1E+30") has one digit but needs
        # 31 integer places plus the requested scale and a rounding carry.
        integer_places = max(0, money.amount.adjusted() + 1)
        with localcontext() as context:
            context.prec = max(integer_places + self.scale + 2, 1)
            return money.quantize(self.scale, self.rounding)
