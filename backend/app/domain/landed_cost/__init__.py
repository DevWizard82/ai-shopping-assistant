"""Deterministic landed-cost domain primitives.

The package is policy-free: it performs exact money arithmetic from explicit
rates and instructions, but contains no Moroccan customs or tax rules.
"""

from app.domain.landed_cost.calculator import CALCULATOR_VERSION, LandedCostCalculator
from app.domain.landed_cost.components import (
    CostComponent,
    CostLine,
    CostStatus,
    MissingRequirement,
    RuleReference,
)
from app.domain.landed_cost.directives import CostDirective
from app.domain.landed_cost.exchange import (
    ExchangeRate,
    ExchangeRates,
    MissingExchangeRateError,
)
from app.domain.landed_cost.results import EstimateStatus, LandedCostEstimate
from app.domain.landed_cost.rounding import RoundingPolicy

__all__ = [
    "CALCULATOR_VERSION",
    "CostComponent",
    "CostDirective",
    "CostLine",
    "CostStatus",
    "EstimateStatus",
    "ExchangeRate",
    "ExchangeRates",
    "LandedCostCalculator",
    "LandedCostEstimate",
    "MissingExchangeRateError",
    "MissingRequirement",
    "RoundingPolicy",
    "RuleReference",
]
