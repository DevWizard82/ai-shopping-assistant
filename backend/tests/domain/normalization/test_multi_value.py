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
from app.domain.normalization.attributes import (
    AttributeDefinition,
    AttributeRegistry,
    AttributeRole,
    AttributeValueKind,
)
from app.domain.normalization.multi_value import (
    MultiValueInterpretation,
    MultiValueRelation,
    SemanticCompatibility,
    SetRelation,
    interpret_multi_value,
)
from app.domain.normalization.smartphone import (
    SMARTPHONE_REGISTRY,
    WIFI_GENERATION_VOCABULARY,
)
from app.domain.normalization.units import Quantity, Unit
from app.domain.normalization.values import (
    Evidence,
    SourceKind,
    SourceRef,
    ValueState,
)

WIFI = AttributeKey("wifi")
STORAGE = AttributeKey("storage")


def make_source(field: str = "title") -> SourceRef:
    return SourceRef(kind=SourceKind.LISTING_TITLE, field=field)


def evidence(
    value,
    state: ValueState = ValueState.EXTRACTED,
    field: str = "title",
) -> Evidence:
    return Evidence(value=value, state=state, source=make_source(field))


def wifi(*terms: str, is_complete: bool = False) -> AttributeValue:
    return AttributeValue(
        WIFI,
        tuple(CategoricalValue("wifi_generation", term) for term in terms),
        is_complete=is_complete,
    )


def storage(gigabytes, is_complete: bool = False) -> AttributeValue:
    return AttributeValue(
        STORAGE,
        (Quantity(Decimal(gigabytes), Unit.GB),),
        is_complete=is_complete,
    )


def attribute_set(*observations) -> AttributeSet:
    return AttributeSet.from_observations(SMARTPHONE_REGISTRY, observations)


def interpret(left_values, right_values, key: AttributeKey = WIFI):
    left = attribute_set(*(evidence(value) for value in left_values))
    right = attribute_set(*(evidence(value) for value in right_values))
    return interpret_multi_value(left, right, key)


# --- Structural and semantic mapping -------------------------------------


@pytest.mark.parametrize(
    (
        "left_terms",
        "left_complete",
        "right_terms",
        "right_complete",
        "expected_set",
        "expected_relation",
        "expected_compatibility",
    ),
    [
        (
            ("wifi_5", "wifi_6"),
            False,
            ("wifi_5", "wifi_6"),
            False,
            SetRelation.EQUAL,
            MultiValueRelation.EQUAL,
            SemanticCompatibility.COMPATIBLE,
        ),
        (
            ("wifi_5", "wifi_6"),
            False,
            ("wifi_6", "wifi_5"),
            False,
            SetRelation.EQUAL,
            MultiValueRelation.EQUAL,
            SemanticCompatibility.COMPATIBLE,
        ),
        (
            ("wifi_5", "wifi_6"),
            True,
            ("wifi_5", "wifi_6"),
            False,
            SetRelation.EQUAL,
            MultiValueRelation.EQUAL,
            SemanticCompatibility.COMPATIBLE,
        ),
        (
            ("wifi_5",),
            False,
            ("wifi_5", "wifi_6"),
            False,
            SetRelation.SUBSET,
            MultiValueRelation.COMPATIBLE_PARTIAL,
            SemanticCompatibility.POSSIBLY_COMPATIBLE,
        ),
        (
            ("wifi_5",),
            True,
            ("wifi_5", "wifi_6"),
            False,
            SetRelation.SUBSET,
            MultiValueRelation.CONTRADICTION,
            SemanticCompatibility.CONTRADICTORY,
        ),
        (
            ("wifi_5", "wifi_6"),
            False,
            ("wifi_5",),
            False,
            SetRelation.SUPERSET,
            MultiValueRelation.COMPATIBLE_PARTIAL,
            SemanticCompatibility.POSSIBLY_COMPATIBLE,
        ),
        (
            ("wifi_5", "wifi_6"),
            False,
            ("wifi_5",),
            True,
            SetRelation.SUPERSET,
            MultiValueRelation.CONTRADICTION,
            SemanticCompatibility.CONTRADICTORY,
        ),
        (
            ("wifi_5", "wifi_6"),
            True,
            ("wifi_6", "wifi_6e"),
            False,
            SetRelation.OVERLAP,
            MultiValueRelation.OVERLAP,
            SemanticCompatibility.CONTRADICTORY,
        ),
        (
            ("wifi_5", "wifi_6"),
            False,
            ("wifi_6", "wifi_6e"),
            True,
            SetRelation.OVERLAP,
            MultiValueRelation.OVERLAP,
            SemanticCompatibility.CONTRADICTORY,
        ),
        (
            ("wifi_5", "wifi_6"),
            True,
            ("wifi_6", "wifi_6e"),
            True,
            SetRelation.OVERLAP,
            MultiValueRelation.OVERLAP,
            SemanticCompatibility.CONTRADICTORY,
        ),
        (
            ("wifi_5", "wifi_6"),
            False,
            ("wifi_6", "wifi_6e"),
            False,
            SetRelation.OVERLAP,
            MultiValueRelation.UNRESOLVED,
            SemanticCompatibility.POSSIBLY_COMPATIBLE,
        ),
        (
            ("wifi_5",),
            True,
            ("wifi_6e",),
            False,
            SetRelation.DISJOINT,
            MultiValueRelation.DISJOINT,
            SemanticCompatibility.CONTRADICTORY,
        ),
        (
            ("wifi_5",),
            False,
            ("wifi_6e",),
            True,
            SetRelation.DISJOINT,
            MultiValueRelation.DISJOINT,
            SemanticCompatibility.CONTRADICTORY,
        ),
        (
            ("wifi_5",),
            True,
            ("wifi_6e",),
            True,
            SetRelation.DISJOINT,
            MultiValueRelation.DISJOINT,
            SemanticCompatibility.CONTRADICTORY,
        ),
        (
            ("wifi_5",),
            False,
            ("wifi_6e",),
            False,
            SetRelation.DISJOINT,
            MultiValueRelation.UNRESOLVED,
            SemanticCompatibility.POSSIBLY_COMPATIBLE,
        ),
    ],
)
def test_multi_valued_semantic_mapping(
    left_terms,
    left_complete,
    right_terms,
    right_complete,
    expected_set,
    expected_relation,
    expected_compatibility,
):
    result = interpret(
        (wifi(*left_terms, is_complete=left_complete),),
        (wifi(*right_terms, is_complete=right_complete),),
    )

    assert result.set_relation is expected_set
    assert result.relation is expected_relation
    assert result.compatibility is expected_compatibility


def test_review_examples():
    # Complete {5, 6} vs incomplete {6, 6E}.
    overlap = interpret(
        (wifi("wifi_5", "wifi_6", is_complete=True),),
        (wifi("wifi_6", "wifi_6e"),),
    )
    assert overlap.set_relation is SetRelation.OVERLAP
    assert overlap.relation is MultiValueRelation.OVERLAP
    assert overlap.compatibility is SemanticCompatibility.CONTRADICTORY

    # Complete {5, 6, 6E} vs incomplete {6}.
    partial = interpret(
        (wifi("wifi_5", "wifi_6", "wifi_6e", is_complete=True),),
        (wifi("wifi_6"),),
    )
    assert partial.set_relation is SetRelation.SUPERSET
    assert partial.relation is MultiValueRelation.COMPATIBLE_PARTIAL
    assert partial.compatibility is SemanticCompatibility.POSSIBLY_COMPATIBLE

    # Complete {5} vs incomplete {6}.
    disjoint = interpret(
        (wifi("wifi_5", is_complete=True),),
        (wifi("wifi_6"),),
    )
    assert disjoint.set_relation is SetRelation.DISJOINT
    assert disjoint.relation is MultiValueRelation.DISJOINT
    assert disjoint.compatibility is SemanticCompatibility.CONTRADICTORY

    # Incomplete {5} vs incomplete {6}.
    unresolved = interpret((wifi("wifi_5"),), (wifi("wifi_6"),))
    assert unresolved.set_relation is SetRelation.DISJOINT
    assert unresolved.relation is MultiValueRelation.UNRESOLVED
    assert unresolved.compatibility is SemanticCompatibility.POSSIBLY_COMPATIBLE


def test_subset_and_superset_are_symmetric_in_semantics():
    forward = interpret((wifi("wifi_5"),), (wifi("wifi_5", "wifi_6"),))
    reverse = interpret((wifi("wifi_5", "wifi_6"),), (wifi("wifi_5"),))

    assert forward.set_relation is SetRelation.SUBSET
    assert reverse.set_relation is SetRelation.SUPERSET
    assert forward.relation is reverse.relation
    assert forward.compatibility is reverse.compatibility


def test_interpretation_is_deterministic_and_symmetric():
    first = interpret((wifi("wifi_5", "wifi_6"),), (wifi("wifi_6", "wifi_6e"),))
    second = interpret((wifi("wifi_5", "wifi_6"),), (wifi("wifi_6", "wifi_6e"),))
    swapped = interpret((wifi("wifi_6", "wifi_6e"),), (wifi("wifi_5", "wifi_6"),))

    assert first == second
    assert swapped.set_relation is first.set_relation
    assert swapped.relation is first.relation
    assert swapped.compatibility is first.compatibility


def test_order_and_completeness_metadata_are_reported():
    result = interpret(
        (wifi("wifi_5", "wifi_6", is_complete=True),),
        (wifi("wifi_6", "wifi_5"),),
    )

    assert result.set_relation is SetRelation.EQUAL
    assert result.order_mismatch is True
    assert result.completeness_mismatch is True
    assert result.left_complete is True
    assert result.right_complete is False
    # The stored observation order is preserved, not rewritten.
    assert result.left.value.values == wifi("wifi_5", "wifi_6").values


# --- Single-valued attributes -------------------------------------------


@pytest.mark.parametrize(
    ("left", "left_complete", "right", "right_complete", "relation", "compatibility"),
    [
        (
            256,
            True,
            256,
            False,
            MultiValueRelation.EQUAL,
            SemanticCompatibility.COMPATIBLE,
        ),
        (
            256,
            False,
            256,
            True,
            MultiValueRelation.EQUAL,
            SemanticCompatibility.COMPATIBLE,
        ),
        (
            256,
            False,
            512,
            False,
            MultiValueRelation.CONTRADICTION,
            SemanticCompatibility.CONTRADICTORY,
        ),
        (
            256,
            True,
            512,
            False,
            MultiValueRelation.CONTRADICTION,
            SemanticCompatibility.CONTRADICTORY,
        ),
        (
            256,
            False,
            512,
            True,
            MultiValueRelation.CONTRADICTION,
            SemanticCompatibility.CONTRADICTORY,
        ),
        (
            256,
            True,
            512,
            True,
            MultiValueRelation.CONTRADICTION,
            SemanticCompatibility.CONTRADICTORY,
        ),
    ],
)
def test_single_valued_interpretation_ignores_completeness(
    left,
    left_complete,
    right,
    right_complete,
    relation,
    compatibility,
):
    result = interpret(
        (storage(left, is_complete=left_complete),),
        (storage(right, is_complete=right_complete),),
        key=STORAGE,
    )

    assert result.is_single_valued is True
    assert result.relation is relation
    assert result.compatibility is compatibility


def test_single_valued_unequal_is_structural_disjoint_but_semantic_contradiction():
    result = interpret((storage(256),), (storage(512),), key=STORAGE)

    assert result.set_relation is SetRelation.DISJOINT
    assert result.relation is MultiValueRelation.CONTRADICTION
    assert result.compatibility is SemanticCompatibility.CONTRADICTORY


def test_decimal_scalar_equality_is_numeric():
    equal = interpret(
        (storage(Decimal(256)),),
        (storage(Decimal("256.0")),),
        key=STORAGE,
    )
    different = interpret(
        (storage(Decimal(256)),),
        (storage(Decimal("256.5")),),
        key=STORAGE,
    )

    assert equal.relation is MultiValueRelation.EQUAL
    assert different.relation is MultiValueRelation.CONTRADICTION


# --- Missing and unresolved observations --------------------------------


def test_missing_observation_is_explicitly_unresolved():
    right = attribute_set(evidence(wifi("wifi_5")))

    result = interpret_multi_value(attribute_set(), right, WIFI)

    assert result.set_relation is None
    assert result.relation is MultiValueRelation.UNRESOLVED
    assert result.compatibility is SemanticCompatibility.UNRESOLVED
    assert result.unresolved_reason == "left:missing"
    assert result.right is not None


def test_both_missing_observations_are_reported():
    result = interpret_multi_value(attribute_set(), attribute_set(), WIFI)

    assert result.unresolved_reason == "left:missing,right:missing"


def test_unknown_observation_is_not_an_empty_set():
    unknown = evidence(
        InvalidAttributeValue(WIFI, "??", "unknown_wifi"),
        ValueState.UNKNOWN,
    )
    right = attribute_set(evidence(wifi("wifi_5")))

    result = interpret_multi_value(attribute_set(unknown), right, WIFI)

    assert result.set_relation is None
    assert result.relation is MultiValueRelation.UNRESOLVED
    assert result.unresolved_reason == "left:unknown"


def test_ambiguous_observation_is_not_an_empty_set():
    ambiguous = evidence(
        InvalidAttributeValue(WIFI, "wifi 6 or 6e", "ambiguous"),
        ValueState.AMBIGUOUS,
    )
    right = attribute_set(evidence(wifi("wifi_5")))

    result = interpret_multi_value(attribute_set(ambiguous), right, WIFI)

    assert result.set_relation is None
    assert result.unresolved_reason == "left:ambiguous"


def test_conflicting_resolution_without_value_is_unresolved():
    left = attribute_set(
        evidence(wifi("wifi_5"), ValueState.EXPLICIT),
        evidence(wifi("wifi_6"), ValueState.EXPLICIT),
    )
    right = attribute_set(evidence(wifi("wifi_5")))

    result = interpret_multi_value(left, right, WIFI)

    assert result.left.state is ValueState.CONFLICTING
    assert result.left.value is None
    assert result.set_relation is None
    assert result.unresolved_reason == "left:conflicting"


def test_conflicting_resolution_with_retained_value_is_unresolved():
    left = attribute_set(
        evidence(wifi("wifi_5"), ValueState.MANUAL),
        evidence(wifi("wifi_6"), ValueState.EXTRACTED),
    )
    right = attribute_set(evidence(wifi("wifi_5")))

    result = interpret_multi_value(left, right, WIFI)

    assert result.left.state is ValueState.CONFLICTING
    assert result.left.value == wifi("wifi_5")
    assert result.left.evidence == left.require(WIFI).evidence
    assert result.set_relation is None
    assert result.relation is MultiValueRelation.UNRESOLVED
    assert result.compatibility is SemanticCompatibility.UNRESOLVED
    assert result.unresolved_reason == "left:conflicting"


def test_conflict_on_the_right_prevents_comparison():
    left = attribute_set(evidence(wifi("wifi_5")))
    right = attribute_set(
        evidence(wifi("wifi_5"), ValueState.MANUAL),
        evidence(wifi("wifi_6"), ValueState.EXTRACTED),
    )

    result = interpret_multi_value(left, right, WIFI)

    assert result.right.state is ValueState.CONFLICTING
    assert result.set_relation is None
    assert result.relation is MultiValueRelation.UNRESOLVED
    assert result.compatibility is SemanticCompatibility.UNRESOLVED
    assert result.unresolved_reason == "right:conflicting"


def test_conflict_on_both_sides_is_deterministic():
    conflicting = (
        evidence(wifi("wifi_5"), ValueState.MANUAL),
        evidence(wifi("wifi_6"), ValueState.EXTRACTED),
    )
    left = attribute_set(*conflicting)
    right = attribute_set(*conflicting)

    first = interpret_multi_value(left, right, WIFI)
    second = interpret_multi_value(left, right, WIFI)

    assert first == second
    assert first.set_relation is None
    assert first.relation is MultiValueRelation.UNRESOLVED
    assert first.compatibility is SemanticCompatibility.UNRESOLVED
    assert first.unresolved_reason == "left:conflicting,right:conflicting"


def test_unknown_evidence_beside_a_winner_does_not_block_comparison():
    left = attribute_set(
        evidence(wifi("wifi_5"), ValueState.EXPLICIT),
        evidence(
            InvalidAttributeValue(WIFI, "??", "unknown_wifi"),
            ValueState.UNKNOWN,
        ),
    )
    right = attribute_set(evidence(wifi("wifi_5")))

    result = interpret_multi_value(left, right, WIFI)

    assert result.left.state is ValueState.EXPLICIT
    assert result.set_relation is SetRelation.EQUAL
    assert result.relation is MultiValueRelation.EQUAL


# --- Registry and argument validation -----------------------------------


def test_unregistered_key_raises_lookup_error():
    with pytest.raises(LookupError, match="not registered"):
        interpret_multi_value(attribute_set(), attribute_set(), AttributeKey("nope"))


def test_registry_definition_disagreement_is_rejected():
    alternate = AttributeRegistry(
        "electronics.smartphone",
        (
            AttributeDefinition(
                key=WIFI,
                kind=AttributeValueKind.CATEGORICAL,
                role=AttributeRole.VARIANT_DEFINING,
                allowed_scalar_types=(CategoricalValue,),
                vocabulary=WIFI_GENERATION_VOCABULARY,
            ),
        ),
    )
    left = attribute_set(evidence(wifi("wifi_5")))
    right = AttributeSet.from_observations(alternate, [evidence(wifi("wifi_5"))])

    with pytest.raises(ValueError, match="disagree"):
        interpret_multi_value(left, right, WIFI)


@pytest.mark.parametrize(
    ("left", "right", "key"),
    [("set", None, None), (None, "set", None), (None, None, "wifi")],
)
def test_argument_types_are_validated(left, right, key):
    with pytest.raises(TypeError):
        interpret_multi_value(
            attribute_set() if left is None else left,
            attribute_set() if right is None else right,
            WIFI if key is None else key,
        )


# --- Result invariants ---------------------------------------------------


def test_interpretation_result_invariants():
    unresolved = MultiValueInterpretation(
        key=WIFI,
        left=None,
        right=None,
        set_relation=None,
        relation=MultiValueRelation.UNRESOLVED,
        compatibility=SemanticCompatibility.UNRESOLVED,
        unresolved_reason="left:missing",
    )
    assert unresolved.relation is MultiValueRelation.UNRESOLVED

    with pytest.raises(ValueError, match="UNRESOLVED"):
        MultiValueInterpretation(
            key=WIFI,
            left=None,
            right=None,
            set_relation=None,
            relation=MultiValueRelation.EQUAL,
            compatibility=SemanticCompatibility.UNRESOLVED,
            unresolved_reason="left:missing",
        )

    with pytest.raises(ValueError, match="unresolved"):
        MultiValueInterpretation(
            key=WIFI,
            left=None,
            right=None,
            set_relation=SetRelation.EQUAL,
            relation=MultiValueRelation.EQUAL,
            compatibility=SemanticCompatibility.COMPATIBLE,
            unresolved_reason="left:missing",
        )

    with pytest.raises(TypeError, match="bool"):
        MultiValueInterpretation(
            key=WIFI,
            left=None,
            right=None,
            set_relation=None,
            relation=MultiValueRelation.UNRESOLVED,
            compatibility=SemanticCompatibility.UNRESOLVED,
            left_complete=1,
            unresolved_reason="left:missing",
        )


def test_interpretation_result_is_frozen():
    result = interpret((wifi("wifi_5"),), (wifi("wifi_5"),))

    with pytest.raises(FrozenInstanceError):
        result.relation = MultiValueRelation.CONTRADICTION


def test_empty_selected_value_collection_is_not_constructible():
    with pytest.raises(ValueError, match="empty"):
        AttributeValue(WIFI, ())
