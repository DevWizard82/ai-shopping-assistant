"""Versioned customs/tax rule contracts with explicit provenance.

The model is intentionally small: it represents the facts a source actually
establishes and the exact A3.2 directive a verified rule can produce.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from urllib.parse import urlsplit

from app.domain.landed_cost.components import CostComponent
from app.domain.landed_cost.directives import CostDirective
from app.domain.money import Money


class RuleStatus(StrEnum):
    DRAFT = "draft"
    VERIFIED = "verified"
    SUPERSEDED = "superseded"
    WITHDRAWN = "withdrawn"


class ImportRegime(StrEnum):
    PERSONAL = "personal"
    COMMERCIAL = "commercial"


class RuleMethod(StrEnum):
    PERCENTAGE = "percentage"
    FIXED_AMOUNT = "fixed_amount"
    EXEMPT = "exempt"
    NOT_APPLICABLE = "not_applicable"


class ResolutionStatus(StrEnum):
    RESOLVED = "resolved"
    UNSUPPORTED = "unsupported"


class CustomsRuleError(Exception):
    """Base class for customs-rule resolution errors."""


class MissingClassificationError(CustomsRuleError, ValueError):
    """An applicable verified rule requires an HS classification."""


class AmbiguousRuleError(CustomsRuleError, ValueError):
    """More than one verified rule applies to the same component."""


class RuleDependencyError(CustomsRuleError, ValueError):
    """Verified rules have a cyclic calculation-basis dependency."""


def _require_text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _country_code(value: object, name: str) -> str:
    text = _require_text(value, name).upper()
    if len(text) != 2 or not text.isalpha():
        raise ValueError(f"{name} must be a two-letter country code")
    return text


@dataclass(frozen=True, slots=True)
class SourceReference:
    """Official provenance for a rule."""

    title: str
    url: str
    publisher: str
    retrieved_at: date
    published_at: date | None = None
    provision: str | None = None
    notes: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "title", _require_text(self.title, "title"))
        object.__setattr__(self, "publisher", _require_text(self.publisher, "publisher"))
        url = _require_text(self.url, "url")
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("url must be an absolute http(s) URL")
        object.__setattr__(self, "url", url)
        if not isinstance(self.retrieved_at, date):
            raise TypeError("retrieved_at must be a date")
        if self.published_at is not None:
            if not isinstance(self.published_at, date):
                raise TypeError("published_at must be a date or None")
            if self.retrieved_at < self.published_at:
                raise ValueError("retrieved_at must not precede published_at")
        for name, value in (
            ("provision", self.provision),
            ("notes", self.notes),
        ):
            if value is not None:
                object.__setattr__(self, name, _require_text(value, name))


@dataclass(frozen=True, slots=True)
class CalculationSpec:
    """The exact calculation a rule authorizes."""

    method: RuleMethod
    rate: Decimal | None = None
    amount: Money | None = None
    basis: tuple[CostComponent, ...] = ()
    explanation: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.method, RuleMethod):
            raise TypeError("method must be a RuleMethod")
        if not isinstance(self.basis, tuple) or not all(
            isinstance(component, CostComponent) for component in self.basis
        ):
            raise TypeError("basis must be a tuple of CostComponent values")
        if len(set(self.basis)) != len(self.basis):
            raise ValueError("basis components must be unique")
        if not isinstance(self.explanation, str):
            raise TypeError("explanation must be a string")

        if self.method is RuleMethod.PERCENTAGE:
            if isinstance(self.rate, bool) or not isinstance(self.rate, Decimal):
                raise TypeError("percentage rules require a Decimal rate")
            if not self.rate.is_finite() or self.rate < 0:
                raise ValueError("percentage rate must be finite and non-negative")
            if not self.basis:
                raise ValueError("percentage rules require an explicit basis")
            if self.amount is not None:
                raise ValueError("percentage rules must not carry a fixed amount")
        elif self.method is RuleMethod.FIXED_AMOUNT:
            if not isinstance(self.amount, Money):
                raise TypeError("fixed-amount rules require a Money amount")
            if self.amount.amount < 0:
                raise ValueError("fixed amount must not be negative")
            if self.rate is not None or self.basis:
                raise ValueError("fixed-amount rules must not carry a rate or basis")
        else:
            if self.rate is not None or self.amount is not None or self.basis:
                raise ValueError(
                    f"{self.method.value} rules must not carry a rate, amount or basis"
                )
            if not self.explanation.strip():
                raise ValueError(f"{self.method.value} rules require an explanation")


@dataclass(frozen=True, slots=True)
class CustomsRule:
    """One immutable version of a customs or tax rule.

    ``hs_code`` is an exact classification reference. It is never derived from
    a product category. ``origin_countries`` empty means the rule states no
    origin condition; it does not mean "any origin is legally equivalent".
    """

    rule_id: str
    version: str
    status: RuleStatus
    jurisdiction: str
    effective_from: date
    source: SourceReference
    component: CostComponent
    effective_until: date | None = None
    hs_code: str | None = None
    origin_countries: tuple[str, ...] = ()
    import_regime: ImportRegime | None = None
    calculation: CalculationSpec | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "rule_id", _require_text(self.rule_id, "rule_id"))
        object.__setattr__(self, "version", _require_text(self.version, "version"))
        if not isinstance(self.status, RuleStatus):
            raise TypeError("status must be a RuleStatus")
        object.__setattr__(
            self, "jurisdiction", _require_text(self.jurisdiction, "jurisdiction").upper()
        )
        if not isinstance(self.effective_from, date):
            raise TypeError("effective_from must be a date")
        if self.effective_until is not None:
            if not isinstance(self.effective_until, date):
                raise TypeError("effective_until must be a date or None")
            if self.effective_until <= self.effective_from:
                raise ValueError("effective_until must be after effective_from")
        if not isinstance(self.source, SourceReference):
            raise TypeError("source must be a SourceReference")
        if not isinstance(self.component, CostComponent):
            raise TypeError("component must be a CostComponent")
        if self.hs_code is not None:
            object.__setattr__(self, "hs_code", _require_text(self.hs_code, "hs_code"))
        if not isinstance(self.origin_countries, tuple):
            raise TypeError("origin_countries must be a tuple")
        object.__setattr__(
            self,
            "origin_countries",
            tuple(
                _country_code(code, "origin country")
                for code in self.origin_countries
            ),
        )
        if len(set(self.origin_countries)) != len(self.origin_countries):
            raise ValueError("origin_countries must be unique")
        if self.import_regime is not None and not isinstance(
            self.import_regime, ImportRegime
        ):
            raise TypeError("import_regime must be an ImportRegime or None")
        if self.calculation is not None and not isinstance(
            self.calculation, CalculationSpec
        ):
            raise TypeError("calculation must be a CalculationSpec or None")
        if self.status is RuleStatus.VERIFIED and self.calculation is None:
            raise ValueError("verified rules require an explicit calculation")

    def is_effective(self, as_of: date) -> bool:
        """Half-open interval: ``effective_from <= as_of < effective_until``."""

        if not isinstance(as_of, date):
            raise TypeError("as_of must be a date")
        return self.effective_from <= as_of and (
            self.effective_until is None or as_of < self.effective_until
        )


@dataclass(frozen=True, slots=True)
class RuleQuery:
    """An explicit import scenario.

    There is deliberately no product-category, retailer-country or dispatch
    field: none of them is a substitute for HS classification or origin.
    """

    import_regime: ImportRegime
    as_of: date
    jurisdiction: str = "MA"
    hs_code: str | None = None
    country_of_origin: str | None = None
    components: tuple[CostComponent, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.import_regime, ImportRegime):
            raise TypeError("import_regime must be an ImportRegime")
        if not isinstance(self.as_of, date):
            raise TypeError("as_of must be a date")
        object.__setattr__(
            self, "jurisdiction", _require_text(self.jurisdiction, "jurisdiction").upper()
        )
        if self.hs_code is not None:
            object.__setattr__(self, "hs_code", _require_text(self.hs_code, "hs_code"))
        if self.country_of_origin is not None:
            object.__setattr__(
                self,
                "country_of_origin",
                _country_code(self.country_of_origin, "country_of_origin"),
            )
        if not isinstance(self.components, tuple) or not all(
            isinstance(component, CostComponent) for component in self.components
        ):
            raise TypeError("components must be a tuple of CostComponent values")
        if len(set(self.components)) != len(self.components):
            raise ValueError("components must be unique")


@dataclass(frozen=True, slots=True)
class RuleResolution:
    """Outcome of one rule query."""

    status: ResolutionStatus
    directives: tuple[CostDirective, ...]
    rules: tuple[CustomsRule, ...]
    reasons: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.status, ResolutionStatus):
            raise TypeError("status must be a ResolutionStatus")
        if not isinstance(self.directives, tuple) or not all(
            isinstance(item, CostDirective) for item in self.directives
        ):
            raise TypeError("directives must be a tuple of CostDirective values")
        if not isinstance(self.rules, tuple) or not all(
            isinstance(item, CustomsRule) for item in self.rules
        ):
            raise TypeError("rules must be a tuple of CustomsRule values")
        if not isinstance(self.reasons, tuple) or not all(
            isinstance(item, str) for item in self.reasons
        ):
            raise TypeError("reasons must be a tuple of strings")
        if self.status is ResolutionStatus.RESOLVED and not self.directives:
            raise ValueError("resolved outcomes require at least one directive")
        if self.status is ResolutionStatus.UNSUPPORTED and self.directives:
            raise ValueError("unsupported outcomes must not carry directives")
        if self.status is ResolutionStatus.UNSUPPORTED and not self.reasons:
            raise ValueError("unsupported outcomes require reasons")

    @property
    def is_resolved(self) -> bool:
        return self.status is ResolutionStatus.RESOLVED
