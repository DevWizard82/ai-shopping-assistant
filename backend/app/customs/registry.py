"""Immutable customs-rule registry and explicit scenario resolver."""

from __future__ import annotations

from collections.abc import Iterable

from app.customs.rules import (
    AmbiguousRuleError,
    CustomsRule,
    MissingClassificationError,
    ResolutionStatus,
    RuleDependencyError,
    RuleMethod,
    RuleQuery,
    RuleResolution,
    RuleStatus,
)
from app.domain.landed_cost.components import (
    CostComponent,
    CostStatus,
    RuleReference,
)
from app.domain.landed_cost.directives import CostDirective


class CustomsRuleRegistry:
    """Stores rule versions and resolves only verified, effective rules."""

    __slots__ = ("_rules",)

    def __init__(self, rules: Iterable[CustomsRule] = ()):
        stored: list[CustomsRule] = []
        seen: set[tuple[str, str]] = set()
        for rule in rules:
            if not isinstance(rule, CustomsRule):
                raise TypeError("rules must contain CustomsRule values")
            identity = (rule.rule_id, rule.version)
            if identity in seen:
                raise ValueError(
                    f"duplicate rule version: {rule.rule_id}@{rule.version}"
                )
            seen.add(identity)
            stored.append(rule)
        self._rules = tuple(
            sorted(stored, key=lambda rule: (rule.rule_id, rule.version))
        )

    @property
    def rules(self) -> tuple[CustomsRule, ...]:
        return self._rules

    def versions(self, rule_id: str) -> tuple[CustomsRule, ...]:
        return tuple(rule for rule in self._rules if rule.rule_id == rule_id)

    def resolve(self, query: RuleQuery) -> RuleResolution:
        if not isinstance(query, RuleQuery):
            raise TypeError("query must be a RuleQuery")

        jurisdiction = [
            rule
            for rule in self._rules
            if rule.jurisdiction == query.jurisdiction
        ]
        effective = [
            rule for rule in jurisdiction if rule.is_effective(query.as_of)
        ]
        regime = [
            rule
            for rule in effective
            if rule.import_regime is None
            or rule.import_regime is query.import_regime
        ]
        component = [
            rule
            for rule in regime
            if not query.components or rule.component in query.components
        ]

        if query.hs_code is None:
            requiring = [
                rule
                for rule in component
                if rule.status is RuleStatus.VERIFIED and rule.hs_code is not None
            ]
            if requiring:
                raise MissingClassificationError(
                    "an applicable verified rule requires an HS classification; "
                    "product category is not a substitute"
                )

        classified = [
            rule
            for rule in component
            if rule.hs_code is None or rule.hs_code == query.hs_code
        ]
        origin = [
            rule
            for rule in classified
            if not rule.origin_countries
            or (
                query.country_of_origin is not None
                and query.country_of_origin in rule.origin_countries
            )
        ]
        verified = [
            rule for rule in origin if rule.status is RuleStatus.VERIFIED
        ]

        if not verified:
            return RuleResolution(
                status=ResolutionStatus.UNSUPPORTED,
                directives=(),
                rules=tuple(origin),
                reasons=self._reasons(
                    query,
                    jurisdiction,
                    effective,
                    regime,
                    component,
                    classified,
                    origin,
                ),
            )

        grouped: dict[str, list[CustomsRule]] = {}
        for rule in verified:
            grouped.setdefault(rule.component.value, []).append(rule)
        for component_name, group in sorted(grouped.items()):
            if len(group) > 1:
                refs = ", ".join(
                    f"{rule.rule_id}@{rule.version}" for rule in group
                )
                raise AmbiguousRuleError(
                    f"multiple verified rules apply to {component_name}: {refs}"
                )

        ordered = self._ordered(verified)
        return RuleResolution(
            status=ResolutionStatus.RESOLVED,
            directives=tuple(self._directive(rule) for rule in ordered),
            rules=ordered,
            reasons=(),
        )

    def _ordered(
        self, rules: list[CustomsRule]
    ) -> tuple[CustomsRule, ...]:
        """Order percentage rules after the components they use as a basis."""

        pending = sorted(
            rules,
            key=lambda rule: (
                rule.component.value,
                rule.rule_id,
                rule.version,
            ),
        )
        produced = {rule.component for rule in rules}
        emitted: set[CostComponent] = set()
        ordered: list[CustomsRule] = []

        while pending:
            ready = []
            for rule in pending:
                calculation = rule.calculation
                basis = calculation.basis if calculation is not None else ()
                blockers = [
                    component
                    for component in basis
                    if component in produced and component not in emitted
                ]
                if not blockers:
                    ready.append(rule)

            if not ready:
                refs = ", ".join(
                    f"{rule.rule_id}@{rule.version}" for rule in pending
                )
                raise RuleDependencyError(
                    f"cyclic calculation basis among verified rules: {refs}"
                )

            chosen = ready[0]
            pending.remove(chosen)
            ordered.append(chosen)
            emitted.add(chosen.component)

        return tuple(ordered)

    def _reasons(
        self,
        query: RuleQuery,
        jurisdiction: list[CustomsRule],
        effective: list[CustomsRule],
        regime: list[CustomsRule],
        component: list[CustomsRule],
        classified: list[CustomsRule],
        origin: list[CustomsRule],
    ) -> tuple[str, ...]:
        if not jurisdiction:
            return (f"no rule exists for jurisdiction {query.jurisdiction}",)
        if not effective:
            return (f"no rule is effective on {query.as_of.isoformat()}",)
        if not regime:
            return (
                f"no rule applies to import regime {query.import_regime.value}",
            )
        if not component:
            return ("no rule applies to the requested cost components",)
        if not classified:
            return (
                f"no rule matches HS classification {query.hs_code}",
            )
        if not origin:
            if query.country_of_origin is None:
                return (
                    (
                        "country of origin is not provided and a matching rule "
                        "requires it"
                    ),
                )
            return (
                f"no rule matches country of origin {query.country_of_origin}",
            )

        statuses = ", ".join(
            sorted({rule.status.value for rule in origin})
        )
        return (f"matching rules are not verified: {statuses}",)

    def _directive(self, rule: CustomsRule) -> CostDirective:
        calculation = rule.calculation
        if calculation is None:  # verified rules are validated to have one
            raise ValueError("verified rule has no calculation")

        reference = RuleReference(
            rule.rule_id,
            rule.version,
            rule.source.url,
        )
        provenance = f"{rule.source.publisher} · {rule.source.title}"
        if rule.source.provision:
            provenance = f"{provenance} · {rule.source.provision}"
        explanation = (
            calculation.explanation.strip()
            or rule.source.provision
            or "verified customs rule"
        )

        if calculation.method is RuleMethod.PERCENTAGE:
            return CostDirective(
                component=rule.component,
                status=CostStatus.KNOWN,
                rate=calculation.rate,
                basis=calculation.basis,
                rule=reference,
                explanation=explanation,
                provenance=provenance,
            )
        if calculation.method is RuleMethod.FIXED_AMOUNT:
            return CostDirective(
                component=rule.component,
                status=CostStatus.KNOWN,
                amount=calculation.amount,
                rule=reference,
                explanation=explanation,
                provenance=provenance,
            )
        if calculation.method is RuleMethod.EXEMPT:
            return CostDirective(
                component=rule.component,
                status=CostStatus.EXEMPT,
                rule=reference,
                explanation=explanation,
                provenance=provenance,
            )
        return CostDirective(
            component=rule.component,
            status=CostStatus.NOT_APPLICABLE,
            rule=reference,
            explanation=explanation,
            provenance=provenance,
        )
