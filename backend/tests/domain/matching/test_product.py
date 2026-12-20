from decimal import Decimal

import pytest

from app.domain.matching import product
from app.domain.matching.family_key import build_family_key
from app.domain.matching.policy import MatchPolicy, VariantDiscriminatorPolicy
from app.domain.matching.results import (
    FamilyMatchResult,
    MatchOutcome,
    MatchSignal,
    OverallRelation,
    SignalDirection,
    SignalKind,
    SignalStrength,
    VariantMatchResult,
)
from app.domain.matching.signals import MatchCandidate
from app.domain.matching.variant_key import build_variant_key
from app.domain.normalization.attribute_set import AttributeSet
from app.domain.normalization.attribute_values import AttributeKey, AttributeValue
from app.domain.normalization.attributes import (
    AttributeDefinition,
    AttributeRegistry,
    AttributeRole,
    AttributeValueKind,
)
from app.domain.normalization.identifiers import Gtin
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit
from app.domain.normalization.values import Evidence, SourceKind, SourceRef, ValueState

BRAND = AttributeKey("brand")
MODEL = AttributeKey("model")
STORAGE = AttributeKey("storage")

FAMILY_KEY = build_family_key(AttributeSet(registry=SMARTPHONE_REGISTRY))
VARIANT_KEY = build_variant_key(AttributeSet(registry=SMARTPHONE_REGISTRY), FAMILY_KEY)


def make_source(field: str = "title") -> SourceRef:
    return SourceRef(kind=SourceKind.LISTING_TITLE, field=field)


def evidence(
    value,
    state: ValueState = ValueState.EXPLICIT,
    field: str = "title",
) -> Evidence:
    return Evidence(value=value, state=state, source=make_source(field))


def text_value(key: AttributeKey, text: str) -> AttributeValue:
    return AttributeValue(key, (NormalizedText(text),))


def storage_value(gigabytes) -> AttributeValue:
    return AttributeValue(STORAGE, (Quantity(Decimal(gigabytes), Unit.GB),))


def candidate(*observations) -> MatchCandidate:
    return MatchCandidate(
        attributes=AttributeSet.from_observations(SMARTPHONE_REGISTRY, observations)
    )


def signal(
    direction: SignalDirection = SignalDirection.SUPPORTS,
    kind: SignalKind = SignalKind.MODEL_NAME,
    strength: SignalStrength = SignalStrength.STRONG,
    explanation: str = "because",
) -> MatchSignal:
    return MatchSignal(kind, direction, strength, None, explanation)


def signals_for(outcome: MatchOutcome) -> tuple[MatchSignal, ...]:
    if outcome is MatchOutcome.MATCH:
        return (signal(SignalDirection.SUPPORTS),)
    if outcome is MatchOutcome.NO_MATCH:
        return (signal(SignalDirection.OPPOSES),)
    if outcome is MatchOutcome.CONFLICT:
        return (
            signal(SignalDirection.SUPPORTS),
            signal(SignalDirection.OPPOSES),
        )
    return ()


def family_result(outcome: MatchOutcome) -> FamilyMatchResult:
    return FamilyMatchResult(outcome, FAMILY_KEY, FAMILY_KEY, signals_for(outcome))


def variant_result(outcome: MatchOutcome) -> VariantMatchResult:
    return VariantMatchResult(
        outcome,
        VARIANT_KEY,
        VARIANT_KEY,
        signals_for(outcome),
    )


def match_policy() -> MatchPolicy:
    return MatchPolicy(
        brand_keys=(BRAND,),
        model_name_keys=(MODEL,),
        variant=VariantDiscriminatorPolicy(mandatory_keys=(STORAGE,)),
    )


# --- A. Family outcome controls variant execution -------------------------


@pytest.mark.parametrize(
    ("family_outcome", "should_run"),
    [
        (MatchOutcome.MATCH, True),
        (MatchOutcome.POSSIBLE_MATCH, True),
        (MatchOutcome.NO_MATCH, False),
        (MatchOutcome.INSUFFICIENT_INFORMATION, False),
        (MatchOutcome.CONFLICT, False),
    ],
)
def test_family_outcome_controls_variant_execution(
    monkeypatch, family_outcome, should_run
):
    family = family_result(family_outcome)
    variant = variant_result(MatchOutcome.MATCH)
    calls = []

    monkeypatch.setattr(product, "match_family", lambda *args, **kwargs: family)

    def fake_variant(*args, **kwargs):
        calls.append(kwargs)
        return variant

    monkeypatch.setattr(product, "match_variant", fake_variant)

    result = product.match_product(candidate(), candidate())

    assert result.family is family
    if should_run:
        assert len(calls) == 1
        assert calls[0]["family"] is family
        assert result.variant is variant
    else:
        assert calls == []
        assert result.variant is None


# --- B. Product-level relation matrix ------------------------------------


@pytest.mark.parametrize(
    ("family_outcome", "variant_outcome", "expected"),
    [
        (MatchOutcome.NO_MATCH, None, OverallRelation.DIFFERENT_FAMILY),
        (MatchOutcome.INSUFFICIENT_INFORMATION, None, OverallRelation.UNCERTAIN),
        (MatchOutcome.CONFLICT, None, OverallRelation.CONFLICT),
        (MatchOutcome.MATCH, MatchOutcome.MATCH, OverallRelation.SAME_PRODUCT),
        (MatchOutcome.MATCH, MatchOutcome.POSSIBLE_MATCH, OverallRelation.UNCERTAIN),
        (
            MatchOutcome.MATCH,
            MatchOutcome.NO_MATCH,
            OverallRelation.SAME_FAMILY_DIFFERENT_VARIANT,
        ),
        (
            MatchOutcome.MATCH,
            MatchOutcome.INSUFFICIENT_INFORMATION,
            OverallRelation.UNCERTAIN,
        ),
        (MatchOutcome.MATCH, MatchOutcome.CONFLICT, OverallRelation.CONFLICT),
        (MatchOutcome.POSSIBLE_MATCH, MatchOutcome.MATCH, OverallRelation.UNCERTAIN),
        (
            MatchOutcome.POSSIBLE_MATCH,
            MatchOutcome.POSSIBLE_MATCH,
            OverallRelation.UNCERTAIN,
        ),
        (
            MatchOutcome.POSSIBLE_MATCH,
            MatchOutcome.NO_MATCH,
            OverallRelation.UNCERTAIN,
        ),
        (
            MatchOutcome.POSSIBLE_MATCH,
            MatchOutcome.INSUFFICIENT_INFORMATION,
            OverallRelation.UNCERTAIN,
        ),
        (MatchOutcome.POSSIBLE_MATCH, MatchOutcome.CONFLICT, OverallRelation.CONFLICT),
    ],
)
def test_product_relation_matrix(
    monkeypatch, family_outcome, variant_outcome, expected
):
    family = family_result(family_outcome)
    variant = variant_result(variant_outcome) if variant_outcome is not None else None

    monkeypatch.setattr(product, "match_family", lambda *args, **kwargs: family)
    monkeypatch.setattr(product, "match_variant", lambda *args, **kwargs: variant)

    result = product.match_product(candidate(), candidate())

    assert result.relation is expected


# --- C. Policy propagation -----------------------------------------------


def _recording_engines(monkeypatch, captured):
    def fake_family(left, right, *, policy):
        captured.append(("family", policy))
        return family_result(MatchOutcome.MATCH)

    def fake_variant(left, right, *, family, policy):
        captured.append(("variant", policy))
        return variant_result(MatchOutcome.MATCH)

    monkeypatch.setattr(product, "match_family", fake_family)
    monkeypatch.setattr(product, "match_variant", fake_variant)


def test_supplied_policy_is_propagated_unchanged(monkeypatch):
    captured = []
    _recording_engines(monkeypatch, captured)
    policy = match_policy()

    product.match_product(candidate(), candidate(), policy=policy)

    assert [name for name, _ in captured] == ["family", "variant"]
    assert all(item is policy for _, item in captured)


def test_default_policy_is_created_once_and_shared(monkeypatch):
    captured = []
    _recording_engines(monkeypatch, captured)

    product.match_product(candidate(), candidate())

    assert isinstance(captured[0][1], MatchPolicy)
    assert captured[0][1] is captured[1][1]


def test_strict_configuration_errors_propagate():
    registry = AttributeRegistry(
        "test.category",
        (
            AttributeDefinition(
                key=AttributeKey("gtin"),
                kind=AttributeValueKind.IDENTIFIER,
                role=AttributeRole.IDENTITY,
                allowed_scalar_types=(Gtin,),
            ),
        ),
    )
    observation = MatchCandidate(
        attributes=AttributeSet.from_observations(registry, ())
    )

    with pytest.raises(ValueError, match="must not accept"):
        product.match_product(
            observation,
            observation,
            policy=MatchPolicy(strict_configuration=True),
        )


# --- D. Result preservation ----------------------------------------------


def test_result_preserves_exact_sub_results(monkeypatch):
    family = family_result(MatchOutcome.MATCH)
    variant = variant_result(MatchOutcome.MATCH)
    monkeypatch.setattr(product, "match_family", lambda *args, **kwargs: family)
    monkeypatch.setattr(product, "match_variant", lambda *args, **kwargs: variant)

    result = product.match_product(candidate(), candidate())

    assert result.family is family
    assert result.variant is variant


def test_combined_signals_preserve_family_then_variant_order(monkeypatch):
    family_signal = signal(kind=SignalKind.BRAND, explanation="family")
    variant_signal = signal(kind=SignalKind.GTIN, explanation="variant")
    family = FamilyMatchResult(
        MatchOutcome.MATCH,
        FAMILY_KEY,
        FAMILY_KEY,
        (family_signal,),
    )
    variant = VariantMatchResult(
        MatchOutcome.MATCH,
        VARIANT_KEY,
        VARIANT_KEY,
        (variant_signal,),
    )
    monkeypatch.setattr(product, "match_family", lambda *args, **kwargs: family)
    monkeypatch.setattr(product, "match_variant", lambda *args, **kwargs: variant)

    result = product.match_product(candidate(), candidate())

    assert result.signals == family.signals + variant.signals
    assert result.explanation == ("family", "variant")


def test_configuration_issues_are_combined(monkeypatch):
    configuration = signal(
        direction=SignalDirection.NEUTRAL,
        kind=SignalKind.CONFIGURATION,
        strength=SignalStrength.WEAK,
        explanation="configuration",
    )
    family = FamilyMatchResult(
        MatchOutcome.MATCH,
        FAMILY_KEY,
        FAMILY_KEY,
        (signal(SignalDirection.SUPPORTS), configuration),
    )
    variant = VariantMatchResult(
        MatchOutcome.MATCH,
        VARIANT_KEY,
        VARIANT_KEY,
        (signal(SignalDirection.SUPPORTS), configuration),
    )
    monkeypatch.setattr(product, "match_family", lambda *args, **kwargs: family)
    monkeypatch.setattr(product, "match_variant", lambda *args, **kwargs: variant)

    result = product.match_product(candidate(), candidate())

    assert result.configuration_issues == (
        family.configuration_issues + variant.configuration_issues
    )


# --- E. Real integration -------------------------------------------------


def test_real_same_product_match():
    left = candidate(
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(MODEL, "S25")),
        evidence(storage_value(256)),
    )
    right = candidate(
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(MODEL, "S25")),
        evidence(storage_value(256)),
    )

    result = product.match_product(left, right, policy=match_policy())

    assert result.family.outcome is MatchOutcome.MATCH
    assert result.variant is not None
    assert result.variant.outcome is MatchOutcome.MATCH
    assert result.relation is OverallRelation.SAME_PRODUCT


def test_real_same_family_different_variant():
    left = candidate(
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(MODEL, "S25")),
        evidence(storage_value(256)),
    )
    right = candidate(
        evidence(text_value(BRAND, "Samsung")),
        evidence(text_value(MODEL, "S25")),
        evidence(storage_value(512)),
    )

    result = product.match_product(left, right, policy=match_policy())

    assert result.family.outcome is MatchOutcome.MATCH
    assert result.variant is not None
    assert result.variant.outcome is MatchOutcome.NO_MATCH
    assert result.relation is OverallRelation.SAME_FAMILY_DIFFERENT_VARIANT


def test_real_different_family_skips_variant():
    left = candidate(evidence(text_value(BRAND, "Samsung")))
    right = candidate(evidence(text_value(BRAND, "Apple")))

    result = product.match_product(left, right, policy=match_policy())

    assert result.family.outcome is MatchOutcome.NO_MATCH
    assert result.variant is None
    assert result.relation is OverallRelation.DIFFERENT_FAMILY


def test_real_possible_family_still_runs_variant():
    left = candidate(
        evidence(text_value(BRAND, "Samsung")), evidence(storage_value(256))
    )
    right = candidate(
        evidence(text_value(BRAND, "Samsung")), evidence(storage_value(256))
    )

    result = product.match_product(left, right, policy=match_policy())

    assert result.family.outcome is MatchOutcome.POSSIBLE_MATCH
    assert result.variant is not None
    assert result.variant.outcome is MatchOutcome.MATCH
    assert result.relation is OverallRelation.UNCERTAIN
