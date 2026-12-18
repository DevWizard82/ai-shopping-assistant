"""Pure, framework-independent domain logic for Shopping Intelligence."""

from app.domain.money import CurrencyMismatchError, Money

__all__ = ["CurrencyMismatchError", "Money"]
