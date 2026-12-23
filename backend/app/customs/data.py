"""Production customs-rule data.

Deliberately empty: no complete A3.2 directive (verified rate, explicit basis,
classification and origin conditions) could be established from accessible
official sources during A3.4. Test fixtures live in the test suite and are not
production rules.
"""

from __future__ import annotations

from app.customs.registry import CustomsRuleRegistry
from app.customs.rules import CustomsRule

PRODUCTION_RULES: tuple[CustomsRule, ...] = ()
PRODUCTION_RULE_REGISTRY = CustomsRuleRegistry(PRODUCTION_RULES)
