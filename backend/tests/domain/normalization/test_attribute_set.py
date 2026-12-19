from dataclasses import FrozenInstanceError
from decimal import Decimal
from itertools import permutations
from typing import get_args

import pytest

from app.domain.normalization.attribute_set import (
    AttributeEntry,
    AttributeSet,
    _payload_sort_key,
    _scalar_sort_key,
)
from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeMeasure,
    AttributeScalar,
    AttributeUnit,
    AttributeValue,
    CategoricalValue,
    DisplayResolution,
    InvalidAttributeValue,
    OperatingSystem,
    Version,
)
from app.domain.normalization.attributes import (
    AttributeDefinition,
    AttributeRegistry,
    AttributeRole,
    AttributeValueKind,
)
from app.domain.normalization.identifiers import Gtin, Mpn
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity, Unit
from app.domain.normalization.values import (
    Evidence,
    Provenanced,
    SourceKind,
    SourceRef,
    ValueState,
)

STORAGE = AttributeKey("storage")
RAM = AttributeKey("ram")
COLOR = AttributeKey("color")


def make_source(field: str = "title") -> SourceRef:
    return SourceRef(kind=SourceKind.LISTING_TITLE, field=field)


def make_evidence(
    value,
    state: ValueState = ValueState.EXTRACTED,
    field: str = "title",
) -> Evidence:
    return Evidence(value=value, state=state, source=make_source(field))


def storage_value(gigabytes: int) -> AttributeValue:
    return AttributeValue(STORAGE, (Quantity(Decimal(gigabytes), Unit.GB),))


def ram_value(gigabytes: int) -> AttributeValue:
    return AttributeValue(RAM, (Quantity(Decimal(gigabytes), Unit.GB),))


def color_value(name: str) -> AttributeValue:
    return AttributeValue(COLOR, (CategoricalValue("color", name),))


# --- AttributeSet construction -------------------------------------------


def test_empty_attribute_set_is_valid():
    attributes = AttributeSet(registry=SMARTPHONE_REGISTRY)

    assert attributes.entries == ()
    assert attributes.keys() == ()
    assert attributes.registry is SMARTPHONE_REGISTRY
    assert attributes.get(STORAGE) is None

    with pytest.raises(LookupError, match="not present"):
        attributes.require(STORAGE)

    assert AttributeSet.from_observations(SMARTPHONE_REGISTRY, []) == attributes


def test_observations_for_the_same_key_are_grouped():
    first = make_evidence(storage_value(256))
    second = make_evidence(storage_value(512), ValueState.EXPLICIT, "description")

    attributes = AttributeSet.from_observations(SMARTPHONE_REGISTRY, (first, second))

    assert len(attributes.entries) == 1
    entry = attributes.entries[0]
    assert entry.key == STORAGE
    assert set(entry.resolution.evidence) == {first, second}
    assert entry.resolution.value == storage_value(512)
    assert entry.resolution.state is ValueState.CONFLICTING


def test_entries_are_sorted_by_key():
    observations = (
        make_evidence(storage_value(256)),
        make_evidence(ram_value(8)),
    )

    attributes = AttributeSet.from_observations(SMARTPHONE_REGISTRY, observations)

    assert attributes.keys() == (RAM, STORAGE)
    assert [entry.key for entry in attributes.entries] == [RAM, STORAGE]


def test_entries_are_stored_as_an_immutable_tuple():
    attributes = AttributeSet.from_observations(
        SMARTPHONE_REGISTRY, [make_evidence(storage_value(256))]
    )

    assert isinstance(attributes.entries, tuple)

    with pytest.raises(FrozenInstanceError):
        attributes.entries = ()

    with pytest.raises((AttributeError, TypeError)):
        attributes.extra = "nope"


def test_registry_is_required():
    with pytest.raises(TypeError, match="AttributeRegistry"):
        AttributeSet(registry="not a registry")

    with pytest.raises(TypeError, match="AttributeRegistry"):
        AttributeSet.from_observations("not a registry", [])


def test_unregistered_key_is_rejected():
    value = AttributeValue(
        AttributeKey("not.registered"),
        (NormalizedText("x"),),
    )

    with pytest.raises(ValueError, match="not registered"):
        AttributeSet.from_observations(SMARTPHONE_REGISTRY, [make_evidence(value)])


def test_concrete_attribute_value_must_validate():
    invalid = AttributeValue(STORAGE, (Quantity(Decimal(1), Unit.MM),))

    with pytest.raises(ValueError, match="unit_not_allowed"):
        AttributeSet.from_observations(SMARTPHONE_REGISTRY, [make_evidence(invalid)])


def test_duplicate_evidence_is_preserved():
    same = make_evidence(storage_value(256))

    attributes = AttributeSet.from_observations(SMARTPHONE_REGISTRY, [same, same])

    resolution = attributes.require(STORAGE)
    assert len(resolution.evidence) == 2
    assert resolution.evidence[0] == resolution.evidence[1]


def test_shuffled_observations_produce_equal_sets():
    observations = (
        make_evidence(storage_value(256)),
        make_evidence(storage_value(512), ValueState.EXPLICIT, "description"),
        make_evidence(ram_value(8)),
        make_evidence(ram_value(12), ValueState.MANUAL, "manual"),
    )

    sets = [
        AttributeSet.from_observations(SMARTPHONE_REGISTRY, order)
        for order in permutations(observations)
    ]

    assert all(attributes == sets[0] for attributes in sets)
    assert len({hash(attributes) for attributes in sets}) == 1


def test_registry_differences_affect_equality_and_hashing():
    key = AttributeKey("shared")

    def registry(category: str, role: AttributeRole) -> AttributeRegistry:
        return AttributeRegistry(
            category,
            (
                AttributeDefinition(
                    key=key,
                    kind=AttributeValueKind.TEXT,
                    role=role,
                    allowed_scalar_types=(NormalizedText,),
                ),
            ),
        )

    observation = make_evidence(AttributeValue(key, (NormalizedText("x"),)))

    base = AttributeSet.from_observations(
        registry("category.a", AttributeRole.DESCRIPTIVE), [observation]
    )
    other_category = AttributeSet.from_observations(
        registry("category.b", AttributeRole.DESCRIPTIVE), [observation]
    )
    other_definition = AttributeSet.from_observations(
        registry("category.a", AttributeRole.VARIANT_DEFINING), [observation]
    )

    assert base != other_category
    assert base != other_definition
    assert hash(base) != hash(other_category)
    assert hash(base) != hash(other_definition)


# --- Payload / state orthogonality ---------------------------------------


@pytest.mark.parametrize(
    "state",
    [ValueState.EXPLICIT, ValueState.EXTRACTED, ValueState.MANUAL],
)
def test_invalid_payload_with_concrete_state_is_rejected(state):
    invalid = make_evidence(
        InvalidAttributeValue(STORAGE, "256 XB", "unknown_unit"),
        state,
    )

    with pytest.raises(ValueError, match="UNKNOWN or AMBIGUOUS"):
        AttributeSet.from_observations(SMARTPHONE_REGISTRY, [invalid])


@pytest.mark.parametrize(
    "state",
    [ValueState.UNKNOWN, ValueState.AMBIGUOUS],
)
def test_invalid_payload_with_uncertain_state_is_retained(state):
    invalid = make_evidence(
        InvalidAttributeValue(STORAGE, "256 XB", "unknown_unit"),
        state,
    )

    attributes = AttributeSet.from_observations(SMARTPHONE_REGISTRY, [invalid])

    assert attributes.invalid_observations == (invalid,)
    assert attributes.require(STORAGE).evidence == (invalid,)


@pytest.mark.parametrize(
    "state",
    [ValueState.UNKNOWN, ValueState.AMBIGUOUS],
)
def test_uncertain_attribute_value_is_retained_but_never_selected(state):
    uncertain = make_evidence(storage_value(256), state)
    valid = make_evidence(storage_value(512), ValueState.EXTRACTED, "description")

    attributes = AttributeSet.from_observations(SMARTPHONE_REGISTRY, [uncertain, valid])
    resolution = attributes.require(STORAGE)

    assert resolution.value == storage_value(512)
    assert resolution.state is ValueState.EXTRACTED
    assert uncertain in resolution.evidence

    only_uncertain = AttributeSet.from_observations(
        SMARTPHONE_REGISTRY, [uncertain]
    ).require(STORAGE)
    assert only_uncertain.value is None
    assert only_uncertain.state is state


def test_none_payload_is_rejected():
    evidence = make_evidence(None, ValueState.UNKNOWN)

    with pytest.raises(TypeError, match="payload"):
        AttributeSet.from_observations(SMARTPHONE_REGISTRY, [evidence])


def test_entry_key_must_match_payload_key():
    payload = storage_value(256)

    with pytest.raises(ValueError, match="match the entry key"):
        AttributeEntry(
            key=RAM,
            resolution=Provenanced(evidence=(make_evidence(payload),)),
        )


def test_duplicate_entry_keys_are_rejected():
    entry = AttributeEntry(
        key=STORAGE,
        resolution=Provenanced(evidence=(make_evidence(storage_value(256)),)),
    )

    with pytest.raises(ValueError, match="duplicate"):
        AttributeSet(registry=SMARTPHONE_REGISTRY, entries=(entry, entry))


# --- Deterministic sorting ------------------------------------------------


_SCALAR_SAMPLES = {
    NormalizedText: NormalizedText("x"),
    Quantity: Quantity(Decimal(1), Unit.GB),
    AttributeMeasure: AttributeMeasure(Decimal(1), AttributeUnit.G),
    bool: True,
    CategoricalValue: CategoricalValue("vocab", "term"),
    DisplayResolution: DisplayResolution(1, 2),
    Gtin: Gtin.parse("4006381333931"),
    Mpn: Mpn("X"),
    Version: Version(1, 2),
    OperatingSystem: OperatingSystem("android", Version(15)),
}


def test_scalar_sorting_covers_the_closed_union():
    members = set(get_args(AttributeScalar.__value__))

    assert members == set(_SCALAR_SAMPLES)

    for sample in _SCALAR_SAMPLES.values():
        assert isinstance(_scalar_sort_key(sample), tuple)


def test_decimal_equivalent_values_share_sort_components():
    assert _scalar_sort_key(Quantity(Decimal(1), Unit.GB)) == _scalar_sort_key(
        Quantity(Decimal("1.0"), Unit.GB)
    )

    assert _scalar_sort_key(
        AttributeMeasure(Decimal(1), AttributeUnit.G)
    ) == _scalar_sort_key(AttributeMeasure(Decimal("1.0"), AttributeUnit.G))


def test_unknown_scalar_and_payload_types_fail_explicitly():
    with pytest.raises(TypeError, match="unsupported"):
        _scalar_sort_key(object())

    with pytest.raises(TypeError, match="unsupported"):
        _payload_sort_key(object())


def test_version_sort_keys_have_a_fixed_shape():
    unversioned = OperatingSystem("android", original="Android")
    versioned = OperatingSystem("android", Version(15), "Android 15")

    keys = sorted([_scalar_sort_key(versioned), _scalar_sort_key(unversioned)])

    assert len(keys) == 2
    assert all(key[0] == "operating_system" for key in keys)


def test_operating_system_evidence_sorts_deterministically():
    os_key = AttributeKey("operating_system")
    observations = (
        make_evidence(
            AttributeValue(os_key, (OperatingSystem("android", original="Android"),)),
            field="b",
        ),
        make_evidence(
            AttributeValue(
                os_key,
                (OperatingSystem("android", Version(15), "Android 15"),),
            ),
            field="a",
        ),
    )

    forward = AttributeSet.from_observations(SMARTPHONE_REGISTRY, observations)
    reverse = AttributeSet.from_observations(
        SMARTPHONE_REGISTRY, tuple(reversed(observations))
    )

    assert forward == reverse
    assert len(forward.require(os_key).evidence) == 2


def test_sorting_preserves_resolution_and_disagreements():
    manual = make_evidence(color_value("black"), ValueState.MANUAL, "manual")
    extracted = make_evidence(color_value("white"), ValueState.EXTRACTED, "title")
    before = Provenanced(evidence=(extracted, manual))

    attributes = AttributeSet.from_observations(
        SMARTPHONE_REGISTRY, [extracted, manual]
    )
    after = attributes.require(COLOR)

    assert (after.value, after.state) == (before.value, before.state)
    assert set(after.disagreements) == set(before.disagreements)


def test_valid_values_and_invalid_observations_are_exposed():
    valid = make_evidence(storage_value(256))
    invalid = make_evidence(
        InvalidAttributeValue(STORAGE, "256 XB", "unknown_unit"),
        ValueState.UNKNOWN,
    )

    attributes = AttributeSet.from_observations(SMARTPHONE_REGISTRY, [valid, invalid])

    assert attributes.valid_values == ((STORAGE, storage_value(256)),)
    assert attributes.invalid_observations == (invalid,)
