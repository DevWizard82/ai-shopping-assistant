from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeValue,
    CategoricalValue,
    InvalidAttributeValue,
)
from app.domain.normalization.completeness import (
    AttributeDiagnostics,
    CompletenessPolicy,
    CompletenessReport,
    build_completeness_report,
)
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit
from app.domain.normalization.values import (
    Evidence,
    SourceKind,
    SourceRef,
    ValueState,
)

BRAND = AttributeKey("brand")
MODEL = AttributeKey("model")
STORAGE = AttributeKey("storage")
WIFI = AttributeKey("wifi")


def make_source(field: str = "title") -> SourceRef:
    return SourceRef(kind=SourceKind.LISTING_TITLE, field=field)


def evidence(
    value,
    state: ValueState = ValueState.EXTRACTED,
    field: str = "title",
) -> Evidence:
    return Evidence(value=value, state=state, source=make_source(field))


def text_value(key: AttributeKey, text: str) -> AttributeValue:
    return AttributeValue(key, (NormalizedText(text),))


def make_set(*observations: Evidence) -> AttributeSet:
    return AttributeSet.from_observations(SMARTPHONE_REGISTRY, observations)


def complete_required() -> tuple[Evidence, ...]:
    return (
        evidence(text_value(BRAND, "Samsung"), ValueState.EXPLICIT),
        evidence(text_value(MODEL, "Galaxy S25"), ValueState.EXPLICIT),
    )


def find_diagnostic(report: CompletenessReport, key: AttributeKey):
    return next(item for item in report.diagnostics if item.key == key)


def valid_diagnostics(**overrides) -> AttributeDiagnostics:
    data = {
        "key": BRAND,
        "required": True,
        "has_evidence": True,
        "state": ValueState.EXPLICIT,
        "selected_value": text_value(BRAND, "Samsung"),
        "has_invalid_observations": False,
        "has_unknown_evidence": False,
        "has_ambiguous_evidence": False,
        "has_conflict": False,
        "is_multi_valued": False,
    }
    data.update(overrides)
    return AttributeDiagnostics(**data)


# --- Policy ---------------------------------------------------------------


def test_policy_defaults_to_registry_required():
    policy = CompletenessPolicy()

    assert policy.additional_required_keys == ()
    assert policy.ignore_registry_required is False


def test_policy_sorts_additional_keys():
    policy = CompletenessPolicy(additional_required_keys=(STORAGE, BRAND))

    assert policy.additional_required_keys == (BRAND, STORAGE)


def test_policy_rejects_duplicate_keys():
    with pytest.raises(ValueError, match="unique"):
        CompletenessPolicy(additional_required_keys=(BRAND, BRAND))


@pytest.mark.parametrize("key", ["brand", None, 5])
def test_policy_rejects_non_attribute_keys(key):
    with pytest.raises(TypeError, match="AttributeKey"):
        CompletenessPolicy(additional_required_keys=(key,))


def test_policy_rejects_non_boolean_ignore():
    with pytest.raises(TypeError, match="bool"):
        CompletenessPolicy(ignore_registry_required=1)


def test_policy_is_frozen():
    policy = CompletenessPolicy()

    with pytest.raises(FrozenInstanceError):
        policy.ignore_registry_required = True


# --- Diagnostics ----------------------------------------------------------


def test_diagnostics_record_holds_independent_flags():
    diagnostic = valid_diagnostics(
        has_invalid_observations=True,
        has_unknown_evidence=True,
        has_ambiguous_evidence=True,
        state=ValueState.CONFLICTING,
        has_conflict=True,
    )

    assert diagnostic.has_invalid_observations is True
    assert diagnostic.has_unknown_evidence is True
    assert diagnostic.has_ambiguous_evidence is True
    assert diagnostic.has_conflict is True
    assert diagnostic.is_required_complete is False


@pytest.mark.parametrize(
    "overrides",
    [
        {"state": ValueState.EXPLICIT, "selected_value": None},
        {"state": ValueState.UNKNOWN},
        {"has_conflict": True},
        {"state": ValueState.CONFLICTING, "has_conflict": False},
        {"has_evidence": False},
        {
            "has_evidence": False,
            "state": ValueState.MISSING,
            "selected_value": None,
            "has_unknown_evidence": True,
        },
        {
            "has_evidence": True,
            "state": ValueState.MISSING,
            "selected_value": None,
        },
    ],
)
def test_diagnostics_rejects_inconsistent_combinations(overrides):
    with pytest.raises(ValueError):
        valid_diagnostics(**overrides)


def test_diagnostics_is_frozen():
    diagnostic = valid_diagnostics()

    with pytest.raises(FrozenInstanceError):
        diagnostic.required = False


# --- Report construction --------------------------------------------------


def test_empty_attribute_set_is_incomplete_for_required_keys():
    report = build_completeness_report(AttributeSet(registry=SMARTPHONE_REGISTRY))

    assert report.is_complete is False
    assert report.required_keys == (BRAND, MODEL)
    assert set(report.missing) == {BRAND, MODEL}
    assert len(report.diagnostics) == len(SMARTPHONE_REGISTRY.definitions)
    assert len(report.optional_missing) == len(SMARTPHONE_REGISTRY.definitions) - 2


def test_complete_required_attributes():
    report = build_completeness_report(make_set(*complete_required()))

    assert report.is_complete is True
    assert set(report.present_valid) == {BRAND, MODEL}
    assert report.missing == ()


def test_optional_missing_attributes_do_not_affect_completeness():
    report = build_completeness_report(make_set(*complete_required()))

    assert STORAGE in report.optional_missing
    assert report.is_complete is True


def test_valid_selected_value_with_unknown_evidence_is_incomplete():
    observations = complete_required() + (
        evidence(
            InvalidAttributeValue(BRAND, "??", "unknown_brand"),
            ValueState.UNKNOWN,
        ),
    )

    report = build_completeness_report(make_set(*observations))
    diagnostic = find_diagnostic(report, BRAND)

    assert diagnostic.selected_value is not None
    assert diagnostic.has_unknown_evidence is True
    assert diagnostic.has_invalid_observations is True
    assert diagnostic.has_ambiguous_evidence is False
    assert report.is_complete is False


def test_valid_selected_value_with_ambiguous_evidence_is_incomplete():
    observations = complete_required() + (
        evidence(
            InvalidAttributeValue(BRAND, "Samsung or Apple", "ambiguous"),
            ValueState.AMBIGUOUS,
        ),
    )

    report = build_completeness_report(make_set(*observations))
    diagnostic = find_diagnostic(report, BRAND)

    assert diagnostic.selected_value is not None
    assert diagnostic.has_ambiguous_evidence is True
    assert diagnostic.has_invalid_observations is True
    assert diagnostic.has_unknown_evidence is False
    assert report.is_complete is False


def test_invalid_only_evidence_is_incomplete():
    observations = (
        evidence(
            InvalidAttributeValue(BRAND, "??", "unknown_brand"),
            ValueState.UNKNOWN,
        ),
        evidence(text_value(MODEL, "Galaxy S25"), ValueState.EXPLICIT),
    )

    report = build_completeness_report(make_set(*observations))
    diagnostic = find_diagnostic(report, BRAND)

    assert diagnostic.selected_value is None
    assert diagnostic.state is ValueState.UNKNOWN
    assert diagnostic.has_invalid_observations is True
    assert report.is_complete is False


def test_conflicting_resolution_with_selected_value_is_incomplete():
    observations = (
        evidence(text_value(BRAND, "Samsung"), ValueState.MANUAL),
        evidence(text_value(BRAND, "Apple"), ValueState.EXTRACTED),
        evidence(text_value(MODEL, "Galaxy S25"), ValueState.EXPLICIT),
    )

    report = build_completeness_report(make_set(*observations))
    diagnostic = find_diagnostic(report, BRAND)

    assert diagnostic.selected_value == text_value(BRAND, "Samsung")
    assert diagnostic.state is ValueState.CONFLICTING
    assert diagnostic.has_conflict is True
    assert report.is_complete is False


def test_conflicting_resolution_without_selected_value_is_incomplete():
    observations = (
        evidence(text_value(BRAND, "Samsung"), ValueState.EXPLICIT),
        evidence(text_value(BRAND, "Apple"), ValueState.EXPLICIT),
        evidence(text_value(MODEL, "Galaxy S25"), ValueState.EXPLICIT),
    )

    report = build_completeness_report(make_set(*observations))
    diagnostic = find_diagnostic(report, BRAND)

    assert diagnostic.selected_value is None
    assert diagnostic.state is ValueState.CONFLICTING
    assert diagnostic.has_conflict is True
    assert report.is_complete is False


def test_one_key_can_carry_every_diagnostic_flag():
    observations = (
        evidence(text_value(BRAND, "Samsung"), ValueState.MANUAL),
        evidence(text_value(BRAND, "Apple"), ValueState.EXTRACTED),
        evidence(
            InvalidAttributeValue(BRAND, "??", "unknown_brand"),
            ValueState.UNKNOWN,
        ),
        evidence(
            InvalidAttributeValue(BRAND, "Samsung or Apple", "ambiguous"),
            ValueState.AMBIGUOUS,
        ),
        evidence(text_value(MODEL, "Galaxy S25"), ValueState.EXPLICIT),
    )

    report = build_completeness_report(make_set(*observations))
    diagnostic = find_diagnostic(report, BRAND)

    assert diagnostic.selected_value is not None
    assert diagnostic.has_invalid_observations is True
    assert diagnostic.has_unknown_evidence is True
    assert diagnostic.has_ambiguous_evidence is True
    assert diagnostic.has_conflict is True
    assert BRAND in report.present_valid
    assert BRAND in report.invalid
    assert BRAND in report.unknown
    assert BRAND in report.ambiguous
    assert BRAND in report.conflicting


def test_optional_uncertainty_does_not_affect_completeness():
    observations = complete_required() + (
        evidence(
            InvalidAttributeValue(STORAGE, "??", "unknown_unit"),
            ValueState.UNKNOWN,
        ),
    )

    report = build_completeness_report(make_set(*observations))

    assert STORAGE in report.invalid
    assert STORAGE in report.unknown
    assert report.is_complete is True


# --- Policy overrides -----------------------------------------------------


def test_ignore_registry_required_with_additional_keys():
    policy = CompletenessPolicy(
        additional_required_keys=(STORAGE,),
        ignore_registry_required=True,
    )

    empty = build_completeness_report(
        AttributeSet(registry=SMARTPHONE_REGISTRY), policy
    )
    assert empty.required_keys == (STORAGE,)
    assert empty.missing == (STORAGE,)
    assert empty.is_complete is False

    with_storage = build_completeness_report(
        make_set(evidence(AttributeValue(STORAGE, (Quantity(Decimal(8), Unit.GB),)))),
        policy,
    )
    assert with_storage.is_complete is True
    assert find_diagnostic(with_storage, BRAND).required is False


def test_ignore_registry_required_with_no_additional_keys_is_vacuously_complete():
    policy = CompletenessPolicy(ignore_registry_required=True)

    report = build_completeness_report(
        AttributeSet(registry=SMARTPHONE_REGISTRY), policy
    )

    assert report.required_keys == ()
    assert report.is_complete is True


def test_unregistered_policy_key_is_rejected():
    policy = CompletenessPolicy(
        additional_required_keys=(AttributeKey("not.registered"),)
    )

    with pytest.raises(ValueError, match="not registered"):
        build_completeness_report(AttributeSet(registry=SMARTPHONE_REGISTRY), policy)


# --- Determinism and equality --------------------------------------------


def test_required_keys_and_diagnostics_are_sorted():
    policy = CompletenessPolicy(additional_required_keys=(STORAGE,))

    report = build_completeness_report(
        AttributeSet(registry=SMARTPHONE_REGISTRY), policy
    )

    assert report.required_keys == (BRAND, MODEL, STORAGE)
    assert [item.key.value for item in report.diagnostics] == sorted(
        item.key.value for item in report.diagnostics
    )


def test_equivalent_inputs_produce_equal_reports():
    observations = complete_required() + (
        evidence(AttributeValue(STORAGE, (Quantity(Decimal(256), Unit.GB),))),
    )

    forward = build_completeness_report(make_set(*observations))
    reverse = build_completeness_report(make_set(*reversed(observations)))

    assert forward == reverse
    assert hash(forward) == hash(reverse)


def test_different_policies_produce_different_reports():
    attributes = AttributeSet(registry=SMARTPHONE_REGISTRY)

    default = build_completeness_report(attributes)
    ignored = build_completeness_report(
        attributes,
        CompletenessPolicy(ignore_registry_required=True),
    )

    assert default != ignored


def test_multi_valued_diagnostics():
    wifi = AttributeValue(
        WIFI,
        (
            CategoricalValue("wifi_generation", "wifi_5"),
            CategoricalValue("wifi_generation", "wifi_6"),
        ),
    )

    report = build_completeness_report(make_set(evidence(wifi)))
    diagnostic = find_diagnostic(report, WIFI)

    assert diagnostic.is_multi_valued is True
    assert WIFI in report.multi_valued


def test_multi_valued_flag_comes_from_the_definition():
    # Absent multi-valued attribute.
    empty = build_completeness_report(AttributeSet(registry=SMARTPHONE_REGISTRY))
    assert find_diagnostic(empty, WIFI).is_multi_valued is True
    assert WIFI in empty.multi_valued

    # Multi-valued definition with one observed scalar.
    one = AttributeValue(WIFI, (CategoricalValue("wifi_generation", "wifi_6"),))
    one_report = build_completeness_report(make_set(evidence(one)))
    assert find_diagnostic(one_report, WIFI).is_multi_valued is True

    # Single-valued definition, even with one observed scalar.
    storage = AttributeValue(STORAGE, (Quantity(Decimal(256), Unit.GB),))
    storage_report = build_completeness_report(make_set(evidence(storage)))
    assert find_diagnostic(storage_report, STORAGE).is_multi_valued is False


def test_multi_valued_flag_is_independent_of_required_status():
    policy = CompletenessPolicy(additional_required_keys=(WIFI,))
    report = build_completeness_report(
        AttributeSet(registry=SMARTPHONE_REGISTRY), policy
    )
    diagnostic = find_diagnostic(report, WIFI)

    assert diagnostic.required is True
    assert diagnostic.is_multi_valued is True
    assert report.is_complete is False


def test_multi_valued_flag_does_not_change_completeness():
    report = build_completeness_report(make_set(*complete_required()))

    assert find_diagnostic(report, WIFI).is_multi_valued is True
    assert report.is_complete is True


# --- Report invariants ----------------------------------------------------


def test_report_rejects_inconsistent_completeness():
    with pytest.raises(ValueError, match="does not match"):
        CompletenessReport(
            required_keys=(BRAND,),
            diagnostics=(valid_diagnostics(required=True),),
            is_complete=False,
        )


def test_report_requires_diagnostics_for_required_keys():
    with pytest.raises(ValueError, match="required key"):
        CompletenessReport(
            required_keys=(BRAND,),
            diagnostics=(),
            is_complete=True,
        )


def test_report_required_flags_must_match_required_keys():
    diagnostic = valid_diagnostics(required=False)

    with pytest.raises(ValueError, match="required flag"):
        CompletenessReport(
            required_keys=(BRAND,),
            diagnostics=(diagnostic,),
            is_complete=True,
        )


def test_report_is_frozen():
    report = build_completeness_report(AttributeSet(registry=SMARTPHONE_REGISTRY))

    with pytest.raises(FrozenInstanceError):
        report.is_complete = True
