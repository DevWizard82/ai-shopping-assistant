"""Versioned customs/tax rule registry.

It resolves *verified* rule data into trusted A3.2 directives. It contains no
Moroccan tariff defaults and does not classify products.
"""

from app.customs.data import PRODUCTION_RULE_REGISTRY, PRODUCTION_RULES
from app.customs.registry import CustomsRuleRegistry
from app.customs.rules import (
    AmbiguousRuleError,
    CalculationSpec,
    CustomsRule,
    CustomsRuleError,
    ImportRegime,
    MissingClassificationError,
    ResolutionStatus,
    RuleDependencyError,
    RuleMethod,
    RuleQuery,
    RuleResolution,
    RuleStatus,
    SourceReference,
)

__all__ = [
    "PRODUCTION_RULES",
    "PRODUCTION_RULE_REGISTRY",
    "AmbiguousRuleError",
    "CalculationSpec",
    "CustomsRule",
    "CustomsRuleError",
    "CustomsRuleRegistry",
    "ImportRegime",
    "MissingClassificationError",
    "ResolutionStatus",
    "RuleDependencyError",
    "RuleMethod",
    "RuleQuery",
    "RuleResolution",
    "RuleStatus",
    "SourceReference",
]
