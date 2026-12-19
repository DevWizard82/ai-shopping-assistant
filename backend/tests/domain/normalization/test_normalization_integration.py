from decimal import Decimal

from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeValue,
    CategoricalValue,
    InvalidAttributeValue,
)
from app.domain.normalization.completeness import (
    CompletenessReport,
    build_completeness_report,
)
from app.domain.normalization.multi_value import (
    MultiValueRelation,
    interpret_multi_value,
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
from app.domain.normalization.variant_view import build_variant_signature_view

BRAND = AttributeKey("brand")
MODEL = AttributeKey("model")
STORAGE = AttributeKey("storage")
WIFI = AttributeKey("wifi")
COLOR = AttributeKey("color")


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


def make_set(*observations) -> AttributeSet:
    return AttributeSet.from_observations(SMARTPHONE_REGISTRY, observations)


def find_diagnostic(report: CompletenessReport, key: AttributeKey):
    return next(item for item in report.diagnostics if item.key == key)


def diverse_observations() -> tuple[Evidence, ...]:
    return (
        evidence(text_value(BRAND, "Samsung"), ValueState.MANUAL, "manual"),
        evidence(text_value(BRAND, "Apple"), ValueState.EXTRACTED, "title"),
        evidence(
            AttributeValue(STORAGE, (Quantity(Decimal(256), Unit.GB),)),
            ValueState.EXTRACTED,
        ),
        evidence(
            InvalidAttributeValue(WIFI, "wifi 6 or 6e", "ambiguous"),
            ValueState.AMBIGUOUS,
        ),
        evidence(
            InvalidAttributeValue(COLOR, "??", "unknown_color"),
            ValueState.UNKNOWN,
        ),
    )


def test_read_models_report_consistent_resolution_states():
    attributes = make_set(*diverse_observations())
    report = build_completeness_report(attributes)
    view = build_variant_signature_view(attributes)
    other = make_set(evidence(text_value(BRAND, "Samsung"), ValueState.EXPLICIT))
    interpretation = interpret_multi_value(attributes, other, BRAND)

    for key in (BRAND, STORAGE, WIFI, COLOR):
        resolution = attributes.require(key)
        diagnostic = find_diagnostic(report, key)
        record = view.get(key)

        assert record is not None
        assert diagnostic.state is resolution.state
        assert record.state is resolution.state
        assert diagnostic.selected_value == record.value
        assert (diagnostic.selected_value is not None) == isinstance(
            resolution.value, AttributeValue
        )

    assert interpretation.left.state is attributes.require(BRAND).state
    assert BRAND in report.conflicting
    assert WIFI in report.ambiguous
    assert COLOR in report.unknown
    assert view.get(BRAND).has_conflict is True
    assert view.get(WIFI).has_ambiguous_evidence is True
    assert view.get(COLOR).has_unknown_evidence is True


def test_read_models_do_not_mutate_the_source_sets():
    attributes = make_set(*diverse_observations())
    other = make_set(evidence(text_value(BRAND, "Samsung")))
    entries_before = attributes.entries
    resolutions_before = tuple(entry.resolution for entry in attributes.entries)
    other_before = other.entries

    build_completeness_report(attributes)
    build_variant_signature_view(attributes)
    interpret_multi_value(attributes, other, BRAND)
    build_variant_signature_view(other)

    assert attributes.entries is entries_before
    assert attributes.entries == entries_before
    assert tuple(entry.resolution for entry in attributes.entries) == resolutions_before
    assert other.entries is other_before


def test_read_models_are_deterministic_across_input_order():
    observations = diverse_observations()
    forward = make_set(*observations)
    reverse = make_set(*reversed(observations))

    assert forward == reverse
    assert hash(forward) == hash(reverse)

    forward_report = build_completeness_report(forward)
    reverse_report = build_completeness_report(reverse)
    assert forward_report == reverse_report
    assert hash(forward_report) == hash(reverse_report)

    forward_view = build_variant_signature_view(forward)
    reverse_view = build_variant_signature_view(reverse)
    assert forward_view == reverse_view
    assert hash(forward_view) == hash(reverse_view)

    assert interpret_multi_value(forward, forward, BRAND) == interpret_multi_value(
        reverse, reverse, BRAND
    )


def test_single_and_multi_valued_attributes_across_read_models():
    left = make_set(
        evidence(AttributeValue(STORAGE, (Quantity(Decimal(256), Unit.GB),))),
        evidence(
            AttributeValue(
                WIFI,
                (CategoricalValue("wifi_generation", "wifi_5"),),
            )
        ),
    )
    right = make_set(
        evidence(AttributeValue(STORAGE, (Quantity(Decimal(512), Unit.GB),))),
        evidence(
            AttributeValue(
                WIFI,
                (
                    CategoricalValue("wifi_generation", "wifi_5"),
                    CategoricalValue("wifi_generation", "wifi_6"),
                ),
            )
        ),
    )

    storage_result = interpret_multi_value(left, right, STORAGE)
    wifi_result = interpret_multi_value(left, right, WIFI)
    report = build_completeness_report(left)

    assert storage_result.is_single_valued is True
    assert storage_result.relation is MultiValueRelation.CONTRADICTION
    assert wifi_result.is_single_valued is False
    assert wifi_result.relation is MultiValueRelation.COMPATIBLE_PARTIAL
    assert find_diagnostic(report, STORAGE).is_multi_valued is False
    assert find_diagnostic(report, WIFI).is_multi_valued is True


def test_absent_required_and_optional_attributes_are_consistent():
    empty = AttributeSet(registry=SMARTPHONE_REGISTRY)
    report = build_completeness_report(empty)
    view = build_variant_signature_view(empty)
    populated = make_set(evidence(text_value(BRAND, "Samsung"), ValueState.EXPLICIT))

    result = interpret_multi_value(empty, populated, BRAND)

    assert report.is_complete is False
    assert set(report.missing) == {BRAND, MODEL}
    assert STORAGE in report.optional_missing
    assert view.get(BRAND).state is ValueState.MISSING
    assert result.relation is MultiValueRelation.UNRESOLVED
    assert result.unresolved_reason == "left:missing"
