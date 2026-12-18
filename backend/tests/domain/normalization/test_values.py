from dataclasses import FrozenInstanceError, dataclass
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.domain.normalization.text import NormalizedText
from app.domain.normalization.values import (
    Evidence,
    Provenanced,
    SourceKind,
    SourceRef,
    ValueState,
)

LISTING_ID = UUID("12345678-1234-5678-1234-567812345678")


@dataclass(frozen=True)
class FrozenPoint:
    x: Decimal
    label: str


@dataclass(frozen=True)
class FrozenWithMutable:
    items: list


class HashableButMutable:
    def __init__(self) -> None:
        self.items: list[str] = []

    def __hash__(self) -> int:
        return 1


@dataclass(frozen=True)
class FrozenWithCustomMutable:
    payload: HashableButMutable


def make_source(
    field: str = "title",
    kind: SourceKind = SourceKind.LISTING_TITLE,
    span: tuple[int, int] | None = None,
) -> SourceRef:
    return SourceRef(
        kind=kind,
        field=field,
        listing_id=LISTING_ID,
        text_span=span,
    )


def make_evidence(
    value,
    state: ValueState,
    field: str = "title",
) -> Evidence:
    return Evidence(value=value, state=state, source=make_source(field=field))


def test_value_states_are_the_approved_set():
    assert {state.value for state in ValueState} == {
        "explicit",
        "extracted",
        "manual",
        "missing",
        "unknown",
        "ambiguous",
        "conflicting",
    }


def test_source_ref_accepts_valid_evidence():
    source = make_source(span=(0, 5))

    assert source.kind is SourceKind.LISTING_TITLE
    assert source.field == "title"
    assert source.listing_id == LISTING_ID
    assert source.text_span == (0, 5)


def test_source_ref_normalizes_list_span_to_tuple():
    source = SourceRef(
        kind="product_field",
        field="name",
        text_span=[2, 4],
    )

    assert source.kind is SourceKind.PRODUCT_FIELD
    assert source.text_span == (2, 4)


@pytest.mark.parametrize(
    "span",
    [
        (-1, 2),
        (2, 2),
        (3, 1),
        (0,),
        (0, 1, 2),
        ("0", 1),
        (True, 2),
        (0, 1.5),
    ],
)
def test_source_ref_rejects_invalid_spans(span):
    with pytest.raises((TypeError, ValueError)):
        SourceRef(kind=SourceKind.LISTING_TITLE, field="title", text_span=span)


def test_text_span_uses_character_offsets_not_bytes():
    text = "café"
    # "é" is one Python character (code point) but two UTF-8 bytes.
    assert len(text) == 4
    source = SourceRef(
        kind=SourceKind.LISTING_TITLE,
        field="title",
        text_span=(3, 4),
    )
    assert source.text_span == (3, 4)


def test_source_ref_rejects_unknown_kind():
    with pytest.raises(ValueError, match="source kind"):
        SourceRef(kind="retailer_api", field="title")


@pytest.mark.parametrize("field_name", ["", "   ", None, 5])
def test_source_ref_rejects_invalid_field(field_name):
    with pytest.raises((TypeError, ValueError)):
        SourceRef(kind=SourceKind.LISTING_TITLE, field=field_name)


def test_source_ref_rejects_non_uuid_listing_id():
    with pytest.raises(TypeError, match="listing_id"):
        SourceRef(
            kind=SourceKind.LISTING_TITLE,
            field="title",
            listing_id=str(uuid4()),
        )


@pytest.mark.parametrize(
    "state",
    [ValueState.MISSING, ValueState.CONFLICTING],
)
def test_evidence_rejects_resolution_states(state):
    with pytest.raises(ValueError, match="resolution outcome"):
        Evidence(value="x", state=state, source=make_source())


def test_evidence_rejects_unknown_state():
    with pytest.raises(ValueError, match="unknown value state"):
        Evidence(value="x", state="guessed", source=make_source())


def test_evidence_coerces_string_state():
    evidence = Evidence(value="x", state="explicit", source=make_source())

    assert evidence.state is ValueState.EXPLICIT


def test_concrete_evidence_requires_a_value():
    with pytest.raises(ValueError, match="must carry a value"):
        Evidence(
            value=None,
            state=ValueState.EXPLICIT,
            source=make_source(),
        )


def test_unknown_evidence_may_have_no_value():
    evidence = Evidence(
        value=None,
        state=ValueState.UNKNOWN,
        source=make_source(),
    )

    assert evidence.value is None


@pytest.mark.parametrize("value", [{"a": 1}, ["a"], {"a"}, bytearray(b"x")])
def test_evidence_rejects_mutable_values(value):
    with pytest.raises(TypeError, match="immutable"):
        Evidence(
            value=value,
            state=ValueState.EXTRACTED,
            source=make_source(),
        )


def test_evidence_accepts_immutable_containers():
    evidence = Evidence(
        value=("black", 256),
        state=ValueState.EXTRACTED,
        source=make_source(),
    )

    assert evidence.value == ("black", 256)


def test_evidence_requires_a_source_ref():
    with pytest.raises(TypeError, match="SourceRef"):
        Evidence(value="x", state=ValueState.EXPLICIT, source="title")


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (ValueState.MANUAL, 3),
        (ValueState.EXPLICIT, 2),
        (ValueState.EXTRACTED, 1),
        (ValueState.UNKNOWN, 0),
        (ValueState.AMBIGUOUS, 0),
    ],
)
def test_evidence_precedence(state, expected):
    value = None if state in {ValueState.UNKNOWN, ValueState.AMBIGUOUS} else "x"
    evidence = Evidence(value=value, state=state, source=make_source())

    assert evidence.precedence == expected


def test_single_evidence_resolves_to_its_value_and_state():
    provenanced = Provenanced(evidence=[make_evidence("black", ValueState.EXPLICIT)])

    assert provenanced.value == "black"
    assert provenanced.state is ValueState.EXPLICIT
    assert provenanced.disagreements == ()
    assert provenanced.alternatives == ()


def test_manual_beats_explicit_beats_extracted():
    manual = make_evidence("manual", ValueState.MANUAL)
    explicit = make_evidence("explicit", ValueState.EXPLICIT)
    extracted = make_evidence("extracted", ValueState.EXTRACTED)

    for evidence in (
        (extracted, explicit, manual),
        (manual, extracted, explicit),
        (explicit, manual, extracted),
    ):
        provenanced = Provenanced(evidence=evidence)
        assert provenanced.value == "manual"
        assert provenanced.state is ValueState.CONFLICTING


def test_same_priority_conflict_has_no_arbitrary_winner():
    first = make_evidence("black", ValueState.EXPLICIT)
    second = make_evidence("white", ValueState.EXPLICIT)

    provenanced = Provenanced(evidence=(first, second))

    assert provenanced.value is None
    assert provenanced.state is ValueState.CONFLICTING
    assert provenanced.disagreements == (first, second)
    assert provenanced.alternatives == ("black", "white")


def test_lower_priority_disagreement_is_retained():
    manual = make_evidence("black", ValueState.MANUAL)
    extracted = make_evidence("white", ValueState.EXTRACTED)

    provenanced = Provenanced(evidence=(manual, extracted))

    assert provenanced.value == "black"
    assert provenanced.state is ValueState.CONFLICTING
    assert provenanced.evidence == (manual, extracted)
    assert provenanced.disagreements == (extracted,)
    assert provenanced.alternatives == ("white",)


def test_equal_values_at_different_priorities_do_not_conflict():
    explicit = make_evidence("black", ValueState.EXPLICIT)
    extracted = make_evidence("black", ValueState.EXTRACTED)

    provenanced = Provenanced(evidence=(explicit, extracted))

    assert provenanced.value == "black"
    assert provenanced.state is ValueState.EXPLICIT
    assert provenanced.disagreements == ()


def test_only_unknown_evidence_resolves_unknown():
    provenanced = Provenanced(evidence=(make_evidence(None, ValueState.UNKNOWN),))

    assert provenanced.value is None
    assert provenanced.state is ValueState.UNKNOWN


def test_only_ambiguous_evidence_resolves_ambiguous():
    provenanced = Provenanced(evidence=(make_evidence("15", ValueState.AMBIGUOUS),))

    assert provenanced.value is None
    assert provenanced.state is ValueState.AMBIGUOUS


def test_ambiguous_takes_priority_over_unknown_when_no_value_exists():
    unknown = make_evidence(None, ValueState.UNKNOWN)
    ambiguous = make_evidence("15", ValueState.AMBIGUOUS)

    assert Provenanced(evidence=(unknown, ambiguous)).state is ValueState.AMBIGUOUS


def test_no_evidence_resolves_missing():
    provenanced = Provenanced(evidence=())

    assert provenanced.value is None
    assert provenanced.state is ValueState.MISSING


def test_unknown_evidence_does_not_override_a_concrete_value():
    unknown = make_evidence(None, ValueState.UNKNOWN)
    explicit = make_evidence("black", ValueState.EXPLICIT)

    provenanced = Provenanced(evidence=(unknown, explicit))

    assert provenanced.value == "black"
    assert provenanced.state is ValueState.EXPLICIT
    assert provenanced.evidence == (unknown, explicit)


def test_alternatives_are_deduplicated_in_evidence_order():
    manual = make_evidence("black", ValueState.MANUAL)
    first = make_evidence("white", ValueState.EXTRACTED)
    second = make_evidence("white", ValueState.EXTRACTED, field="description")

    provenanced = Provenanced(evidence=(manual, first, second))

    assert provenanced.alternatives == ("white",)
    assert provenanced.disagreements == (first, second)


def test_evidence_iterable_is_copied_into_an_immutable_tuple():
    evidence = [make_evidence("black", ValueState.EXPLICIT)]
    provenanced = Provenanced(evidence=evidence)

    evidence.append(make_evidence("white", ValueState.EXTRACTED))

    assert len(provenanced.evidence) == 1
    assert isinstance(provenanced.evidence, tuple)


def test_evidence_collection_must_contain_evidence_records():
    with pytest.raises(TypeError, match="Evidence"):
        Provenanced(evidence=("black",))


def test_value_objects_are_deeply_immutable():
    source = make_source(span=(0, 5))
    evidence = Evidence(value="black", state=ValueState.EXPLICIT, source=source)
    provenanced = Provenanced(evidence=(evidence,))

    with pytest.raises(FrozenInstanceError):
        provenanced.evidence = ()

    with pytest.raises(FrozenInstanceError):
        evidence.value = "white"

    with pytest.raises(FrozenInstanceError):
        source.text_span = (0, 1)

    assert isinstance(provenanced.evidence, tuple)
    assert isinstance(source.text_span, tuple)


@pytest.mark.parametrize(
    "value",
    [
        True,
        1,
        "black",
        Decimal("1.5"),
        LISTING_ID,
        ValueState.EXPLICIT,
        ("black", 256),
        frozenset({"black", "white"}),
    ],
)
def test_evidence_accepts_deeply_immutable_values(value):
    evidence = Evidence(
        value=value,
        state=ValueState.EXPLICIT,
        source=make_source(),
    )

    assert evidence.value == value


def test_evidence_accepts_frozen_dataclasses_and_normalized_text():
    for value in (
        FrozenPoint(x=Decimal("6.7"), label="screen"),
        NormalizedText("Galaxy S25"),
    ):
        Evidence(
            value=value,
            state=ValueState.EXPLICIT,
            source=make_source(),
        )


def test_evidence_rejects_hashable_but_mutable_objects():
    value = HashableButMutable()
    # It is hashable, which was the old contract, but it holds mutable state.
    assert hash(value) == 1

    with pytest.raises(TypeError, match="deeply immutable"):
        Evidence(
            value=value,
            state=ValueState.EXPLICIT,
            source=make_source(),
        )


def test_evidence_rejects_frozen_dataclass_with_mutable_field():
    with pytest.raises(TypeError, match=r"value\.items"):
        Evidence(
            value=FrozenWithMutable(items=[]),
            state=ValueState.EXPLICIT,
            source=make_source(),
        )


def test_evidence_rejects_nested_hashable_mutable_inside_frozen_dataclass():
    with pytest.raises(TypeError, match=r"value\.payload"):
        Evidence(
            value=FrozenWithCustomMutable(payload=HashableButMutable()),
            state=ValueState.EXPLICIT,
            source=make_source(),
        )


def test_evidence_rejects_nested_mutable_inside_tuple():
    with pytest.raises(TypeError, match=r"value\[0\]"):
        Evidence(
            value=(HashableButMutable(),),
            state=ValueState.EXPLICIT,
            source=make_source(),
        )


@pytest.mark.parametrize("value", [1.5, {"a": 1}, ["a"], {"a"}, bytearray(b"x")])
def test_evidence_rejects_unsupported_value_types(value):
    with pytest.raises(TypeError, match="deeply immutable"):
        Evidence(
            value=value,
            state=ValueState.EXPLICIT,
            source=make_source(),
        )


def test_unknown_evidence_is_retained_but_is_not_a_disagreement():
    explicit = make_evidence("black", ValueState.EXPLICIT)
    unknown = make_evidence("mystery", ValueState.UNKNOWN)

    provenanced = Provenanced(evidence=(explicit, unknown))

    assert provenanced.value == "black"
    assert provenanced.state is ValueState.EXPLICIT
    assert provenanced.disagreements == ()
    assert provenanced.alternatives == ()
    assert unknown in provenanced.evidence


def test_ambiguous_evidence_is_retained_but_is_not_a_disagreement():
    explicit = make_evidence("black", ValueState.EXPLICIT)
    ambiguous = make_evidence("black or white", ValueState.AMBIGUOUS)

    provenanced = Provenanced(evidence=(explicit, ambiguous))

    assert provenanced.value == "black"
    assert provenanced.disagreements == ()
    assert ambiguous in provenanced.evidence
