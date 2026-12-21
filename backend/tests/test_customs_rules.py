from dataclasses import FrozenInstanceError
from datetime import date
from decimal import Decimal

import pytest

from app.customs import (
    PRODUCTION_RULE_REGISTRY,
    PRODUCTION_RULES,
    AmbiguousRuleError,
    CalculationSpec,
    CustomsRule,
    CustomsRuleRegistry,
    ImportRegime,
    MissingClassificationError,
    ResolutionStatus,
    RuleDependencyError,
    RuleMethod,
    RuleQuery,
    RuleStatus,
    SourceReference,
)
from app.domain.landed_cost import (
    CostComponent,
    CostStatus,
    LandedCostCalculator,
)
from app.domain.money import Money

AS_OF = date(2026, 3, 1)
SOURCE = SourceReference(
    title="Test customs provision",
    url="https://example.invalid/test-source",
    publisher="Test fixture publisher",
    retrieved_at=date(2026, 1, 2),
    published_at=date(2026, 1, 1),
    provision="Test article 1",
)


def mad(value: str) -> Money:
    return Money(Decimal(value), "MAD")


def percentage(rate: str, basis, explanation="test percentage"):
    return CalculationSpec(
        RuleMethod.PERCENTAGE,
        rate=Decimal(rate),
        basis=basis,
        explanation=explanation,
    )


def fixed(value: str, explanation="test fixed amount"):
    return CalculationSpec(
        RuleMethod.FIXED_AMOUNT,
        amount=mad(value),
        explanation=explanation,
    )


def make_rule(
    *,
    rule_id="test.rule",
    version="1",
    status=RuleStatus.VERIFIED,
    component=CostComponent.CUSTOMS_DUTY,
    effective_from=date(2026, 1, 1),
    effective_until=None,
    hs_code=None,
    origins=(),
    regime=None,
    calculation=None,
):
    return CustomsRule(
        rule_id=rule_id,
        version=version,
        status=status,
        jurisdiction="MA",
        effective_from=effective_from,
        effective_until=effective_until,
        source=SOURCE,
        component=component,
        hs_code=hs_code,
        origin_countries=origins,
        import_regime=regime,
        calculation=calculation if calculation is not None else percentage("0.10", (CostComponent.ITEM,)),
    )


def query(*, as_of=AS_OF, regime=ImportRegime.PERSONAL, **kwargs):
    return RuleQuery(regime, as_of, **kwargs)


def test_rule_is_immutable():
    rule = make_rule()

    with pytest.raises(FrozenInstanceError):
        rule.version = "2"


def test_same_rule_identity_can_have_multiple_versions_but_not_duplicates():
    registry = CustomsRuleRegistry((make_rule(version="1"), make_rule(version="2")))

    assert len(registry.versions("test.rule")) == 2
    with pytest.raises(ValueError, match="duplicate"):
        CustomsRuleRegistry((make_rule(version="1"), make_rule(version="1")))


def test_effective_date_boundaries_are_half_open():
    registry = CustomsRuleRegistry(
        (
            make_rule(
                effective_from=date(2026, 1, 1),
                effective_until=date(2026, 2, 1),
            ),
        )
    )

    assert registry.resolve(query(as_of=date(2025, 12, 31))).status is ResolutionStatus.UNSUPPORTED
    assert registry.resolve(query(as_of=date(2026, 1, 1))).status is ResolutionStatus.RESOLVED
    assert registry.resolve(query(as_of=date(2026, 1, 31))).status is ResolutionStatus.RESOLVED
    assert registry.resolve(query(as_of=date(2026, 2, 1))).status is ResolutionStatus.UNSUPPORTED


def test_effective_until_must_be_after_from():
    with pytest.raises(ValueError, match="after"):
        make_rule(
            effective_from=date(2026, 2, 1),
            effective_until=date(2026, 2, 1),
        )


def test_draft_rule_is_not_usable():
    result = CustomsRuleRegistry((make_rule(status=RuleStatus.DRAFT),)).resolve(query())

    assert result.status is ResolutionStatus.UNSUPPORTED
    assert "not verified" in result.reasons[0]
    assert result.directives == ()


@pytest.mark.parametrize("status", [RuleStatus.SUPERSEDED, RuleStatus.WITHDRAWN])
def test_superseded_and_withdrawn_rules_are_not_usable(status):
    result = CustomsRuleRegistry((make_rule(status=status),)).resolve(query())

    assert result.status is ResolutionStatus.UNSUPPORTED
    assert result.directives == ()


def test_verified_rule_wins_over_draft_for_the_same_component():
    registry = CustomsRuleRegistry(
        (
            make_rule(rule_id="verified", status=RuleStatus.VERIFIED),
            make_rule(rule_id="draft", status=RuleStatus.DRAFT),
        )
    )

    result = registry.resolve(query())
    assert result.status is ResolutionStatus.RESOLVED
    assert [rule.rule_id for rule in result.rules] == ["verified"]


def test_source_provenance_is_validated():
    with pytest.raises(ValueError, match="title"):
        SourceReference("", SOURCE.url, "publisher", date(2026, 1, 2))
    with pytest.raises(ValueError, match="http"):
        SourceReference("title", "ftp://example.com/x", "publisher", date(2026, 1, 2))
    with pytest.raises(ValueError, match="precede"):
        SourceReference(
            "title",
            SOURCE.url,
            "publisher",
            date(2026, 1, 1),
            published_at=date(2026, 1, 2),
        )


def test_exact_classification_matching():
    registry = CustomsRuleRegistry((make_rule(hs_code="8517.13"),))

    assert registry.resolve(query(hs_code="8517.13")).status is ResolutionStatus.RESOLVED
    assert registry.resolve(query(hs_code="8517")).status is ResolutionStatus.UNSUPPORTED
    assert registry.resolve(query(hs_code="8517.13.00")).status is ResolutionStatus.UNSUPPORTED


def test_missing_classification_is_rejected_when_required():
    registry = CustomsRuleRegistry((make_rule(hs_code="8517.13"),))

    with pytest.raises(MissingClassificationError, match="category is not a substitute"):
        registry.resolve(query())


def test_classification_independent_rule_resolves_without_hs_code():
    result = CustomsRuleRegistry((make_rule(hs_code=None),)).resolve(query())

    assert result.status is ResolutionStatus.RESOLVED


def test_origin_condition_is_explicit():
    registry = CustomsRuleRegistry((make_rule(origins=("FR",)),))

    assert registry.resolve(query(country_of_origin="FR")).status is ResolutionStatus.RESOLVED
    assert registry.resolve(query(country_of_origin="ES")).status is ResolutionStatus.UNSUPPORTED
    missing = registry.resolve(query())
    assert missing.status is ResolutionStatus.UNSUPPORTED
    assert "origin is not provided" in missing.reasons[0]


def test_import_regime_condition_is_explicit():
    registry = CustomsRuleRegistry((make_rule(regime=ImportRegime.COMMERCIAL),))

    assert (
        registry.resolve(RuleQuery(ImportRegime.COMMERCIAL, AS_OF)).status
        is ResolutionStatus.RESOLVED
    )
    assert (
        registry.resolve(RuleQuery(ImportRegime.PERSONAL, AS_OF)).status
        is ResolutionStatus.UNSUPPORTED
    )


def test_regime_independent_rule_matches_both_regimes():
    registry = CustomsRuleRegistry((make_rule(regime=None),))

    assert registry.resolve(RuleQuery(ImportRegime.PERSONAL, AS_OF)).is_resolved
    assert registry.resolve(RuleQuery(ImportRegime.COMMERCIAL, AS_OF)).is_resolved


def test_ambiguous_verified_rules_are_rejected():
    registry = CustomsRuleRegistry(
        (
            make_rule(rule_id="duty.a"),
            make_rule(rule_id="duty.b"),
        )
    )

    with pytest.raises(AmbiguousRuleError, match="duty.a@1, duty.b@1"):
        registry.resolve(query())


def test_different_components_are_not_ambiguous():
    registry = CustomsRuleRegistry(
        (
            make_rule(
                rule_id="shipping",
                component=CostComponent.INTERNATIONAL_SHIPPING,
                calculation=fixed("50.00"),
            ),
            make_rule(rule_id="duty", component=CostComponent.CUSTOMS_DUTY),
        )
    )

    result = registry.resolve(query())
    assert result.status is ResolutionStatus.RESOLVED
    assert len(result.directives) == 2


def test_percentage_directive_preserves_basis_and_rule_reference():
    rule = make_rule(
        rule_id="duty.percentage",
        version="2026.1",
        calculation=percentage(
            "0.10",
            (CostComponent.ITEM, CostComponent.INTERNATIONAL_SHIPPING),
        ),
    )

    result = CustomsRuleRegistry((rule,)).resolve(query())
    directive = result.directives[0]

    assert directive.component is CostComponent.CUSTOMS_DUTY
    assert directive.status is CostStatus.KNOWN
    assert directive.rate == Decimal("0.10")
    assert directive.basis == (
        CostComponent.ITEM,
        CostComponent.INTERNATIONAL_SHIPPING,
    )
    assert directive.rule.rule_id == "duty.percentage"
    assert directive.rule.version == "2026.1"
    assert directive.rule.source == SOURCE.url
    assert "Test fixture publisher" in directive.provenance


def test_fixed_amount_and_exempt_directives():
    registry = CustomsRuleRegistry(
        (
            make_rule(
                rule_id="shipping",
                component=CostComponent.INTERNATIONAL_SHIPPING,
                calculation=fixed("50.00"),
            ),
            make_rule(
                rule_id="duty.exempt",
                component=CostComponent.CUSTOMS_DUTY,
                calculation=CalculationSpec(
                    RuleMethod.EXEMPT,
                    explanation="verified exemption fixture",
                ),
            ),
        )
    )

    result = registry.resolve(query())
    shipping = next(
        item
        for item in result.directives
        if item.component is CostComponent.INTERNATIONAL_SHIPPING
    )
    duty = next(
        item
        for item in result.directives
        if item.component is CostComponent.CUSTOMS_DUTY
    )

    assert shipping.amount == mad("50.00")
    assert duty.status is CostStatus.EXEMPT
    assert duty.amount is None


def test_calculation_spec_validation():
    with pytest.raises(ValueError, match="basis"):
        CalculationSpec(RuleMethod.PERCENTAGE, rate=Decimal("0.1"))
    with pytest.raises(TypeError, match="Money"):
        CalculationSpec(RuleMethod.FIXED_AMOUNT)
    with pytest.raises(ValueError, match="explanation"):
        CalculationSpec(RuleMethod.EXEMPT)


def test_verified_rule_requires_a_calculation():
    with pytest.raises(ValueError, match="calculation"):
        CustomsRule(
            rule_id="x",
            version="1",
            status=RuleStatus.VERIFIED,
            jurisdiction="MA",
            effective_from=date(2026, 1, 1),
            source=SOURCE,
            component=CostComponent.CUSTOMS_DUTY,
        )


def test_product_category_cannot_be_passed_as_classification():
    with pytest.raises(TypeError):
        RuleQuery(
            ImportRegime.PERSONAL,
            AS_OF,
            product_category="electronics.smartphone",
        )


def test_retailer_country_cannot_be_passed_as_origin():
    with pytest.raises(TypeError):
        RuleQuery(
            ImportRegime.PERSONAL,
            AS_OF,
            retailer_country="MA",
        )
    with pytest.raises(TypeError):
        RuleQuery(
            ImportRegime.PERSONAL,
            AS_OF,
            dispatch_country="FR",
        )


def test_registry_directives_are_compatible_with_the_a3_2_calculator():
    registry = CustomsRuleRegistry(
        (
            make_rule(
                rule_id="shipping",
                component=CostComponent.INTERNATIONAL_SHIPPING,
                calculation=fixed("50.00"),
            ),
            make_rule(
                rule_id="duty",
                component=CostComponent.CUSTOMS_DUTY,
                calculation=percentage(
                    "0.10",
                    (CostComponent.ITEM, CostComponent.INTERNATIONAL_SHIPPING),
                ),
            ),
        )
    )

    resolution = registry.resolve(
        query(
            components=(
                CostComponent.INTERNATIONAL_SHIPPING,
                CostComponent.CUSTOMS_DUTY,
            )
        )
    )
    result = LandedCostCalculator().calculate(mad("100.00"), resolution.directives)

    assert result.status.value == "complete"
    assert result.total == mad("165.00")


def test_cyclic_basis_dependency_is_rejected():
    registry = CustomsRuleRegistry(
        (
            make_rule(
                rule_id="duty",
                component=CostComponent.CUSTOMS_DUTY,
                calculation=percentage("0.10", (CostComponent.IMPORT_VAT,)),
            ),
            make_rule(
                rule_id="vat",
                component=CostComponent.IMPORT_VAT,
                calculation=percentage("0.20", (CostComponent.CUSTOMS_DUTY,)),
            ),
        )
    )

    with pytest.raises(RuleDependencyError, match="cyclic"):
        registry.resolve(query())


def test_production_registry_contains_no_unverified_rules():
    assert PRODUCTION_RULES == ()

    result = PRODUCTION_RULE_REGISTRY.resolve(query())
    assert result.status is ResolutionStatus.UNSUPPORTED
    assert result.directives == ()
