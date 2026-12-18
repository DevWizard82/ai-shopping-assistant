"""Value objects for deterministic product normalization.

These objects are framework-independent: no database, cache, HTTP or LLM
imports belong here. They carry values together with the evidence that
produced them so that a later stage can always explain a decision.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass
from decimal import Decimal
from enum import Enum, StrEnum
from uuid import UUID

__all__ = [
    "Evidence",
    "Provenanced",
    "SourceKind",
    "SourceRef",
    "ValueState",
]


class ValueState(StrEnum):
    """How a value came to be known, or why it is not known."""

    EXPLICIT = "explicit"
    EXTRACTED = "extracted"
    MANUAL = "manual"
    MISSING = "missing"
    UNKNOWN = "unknown"
    AMBIGUOUS = "ambiguous"
    CONFLICTING = "conflicting"


class SourceKind(StrEnum):
    """Where a piece of evidence came from."""

    PRODUCT_FIELD = "product_field"
    LISTING_TITLE = "listing_title"
    LISTING_FIELD = "listing_field"
    MANUAL = "manual"


# States that carry an actual claimed value. The remaining states describe the
# absence or the uncertainty of a value and are never evidence by themselves.
CONCRETE_STATES = frozenset(
    {
        ValueState.EXPLICIT,
        ValueState.EXTRACTED,
        ValueState.MANUAL,
    }
)

# States an individual evidence record may have. CONFLICTING is derived by
# Provenanced, and MISSING means "no evidence at all".
EVIDENCE_STATES = CONCRETE_STATES | {ValueState.UNKNOWN, ValueState.AMBIGUOUS}


def _coerce_state(state: object) -> ValueState:
    try:
        return ValueState(state)
    except ValueError as exc:
        raise ValueError(f"unknown value state: {state!r}") from exc


def _coerce_source_kind(kind: object) -> SourceKind:
    try:
        return SourceKind(kind)
    except ValueError as exc:
        raise ValueError(f"unknown source kind: {kind!r}") from exc


def _validate_text_span(span: object) -> tuple[int, int] | None:
    if span is None:
        return None

    if isinstance(span, list):
        span = tuple(span)

    if not isinstance(span, tuple) or len(span) != 2:
        raise TypeError("text_span must be a (start, end) tuple or None")

    start, end = span
    for boundary in (start, end):
        if isinstance(boundary, bool) or not isinstance(boundary, int):
            raise TypeError("text_span boundaries must be integers")

    if start < 0 or end <= start:
        raise ValueError(
            "text_span must be a non-empty half-open interval with 0 <= start < end"
        )

    return (start, end)


@dataclass(frozen=True, slots=True)
class SourceRef:
    """A pointer to the exact place a value was read from.

    ``text_span`` is a half-open ``[start, end)`` interval of **Python string
    character offsets** (Unicode code points), not byte offsets. It is only
    meaningful for text sources.
    """

    kind: SourceKind
    field: str
    listing_id: UUID | None = None
    text_span: tuple[int, int] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "kind", _coerce_source_kind(self.kind))

        if not isinstance(self.field, str):
            raise TypeError("field must be a string")

        field_name = self.field.strip()
        if not field_name:
            raise ValueError("field must not be empty")
        object.__setattr__(self, "field", field_name)

        if self.listing_id is not None and not isinstance(self.listing_id, UUID):
            raise TypeError("listing_id must be a UUID or None")

        object.__setattr__(
            self,
            "text_span",
            _validate_text_span(self.text_span),
        )


# Immutability contract for evidence values.
#
# Hashability alone is not enough: a custom object can define __hash__ and still
# expose mutable state. Evidence therefore accepts only a deliberate set of
# deeply immutable values: None, bool/int, str, Decimal, UUID, Enum members
# whose values are allowed, tuples/frozensets of allowed values, and frozen
# dataclasses whose fields are allowed (for example NormalizedText, SourceRef,
# Quantity or Money). Mappings, lists, sets, bytearrays, floats and arbitrary
# objects are rejected, even when hashable.

_ALLOWED_SCALARS = (str, int, Decimal, UUID)


def _ensure_deeply_immutable(
    value: object,
    *,
    path: str = "value",
    seen: set[int] | None = None,
) -> None:
    if value is None or isinstance(value, _ALLOWED_SCALARS):
        return

    if isinstance(value, Enum):
        _ensure_deeply_immutable(value.value, path=f"{path}.value", seen=seen)
        return

    if isinstance(value, (tuple, frozenset)):
        for index, item in enumerate(value):
            _ensure_deeply_immutable(item, path=f"{path}[{index}]", seen=seen)
        return

    if is_dataclass(value) and not isinstance(value, type):
        params = getattr(value, "__dataclass_params__", None)
        if params is not None and params.frozen:
            if seen is None:
                seen = set()
            if id(value) in seen:
                return
            seen.add(id(value))
            for item in fields(value):
                _ensure_deeply_immutable(
                    getattr(value, item.name),
                    path=f"{path}.{item.name}",
                    seen=seen,
                )
            return

    raise TypeError(
        f"{path} must be deeply immutable: allowed values are None, bool/int, "
        "str, Decimal, UUID, Enum members with allowed values, tuples or "
        "frozensets of allowed values, and frozen dataclasses whose fields are "
        f"allowed; got {type(value).__name__}"
    )


@dataclass(frozen=True, slots=True)
class Evidence[T]:
    """One source claiming one value.

    ``value`` must be deeply immutable, not merely hashable: mappings, lists,
    sets, bytearrays, floats and arbitrary objects are rejected. Supported
    values are None, bool/int, str, Decimal, UUID, Enum members whose values are
    supported, tuples/frozensets of supported values, and frozen dataclasses
    whose fields are supported (for example NormalizedText, SourceRef, Quantity
    or Money).

    ``state`` must be a concrete claim (explicit, extracted, manual) or an
    uncertainty (unknown, ambiguous); ``missing`` and ``conflicting`` are
    resolution outcomes, not evidence.
    """

    value: T | None
    state: ValueState
    source: SourceRef

    def __post_init__(self) -> None:
        state = _coerce_state(self.state)
        if state not in EVIDENCE_STATES:
            raise ValueError(f"{state.value!r} is a resolution outcome, not evidence")
        object.__setattr__(self, "state", state)

        if not isinstance(self.source, SourceRef):
            raise TypeError("source must be a SourceRef")

        if state in CONCRETE_STATES and self.value is None:
            raise ValueError(f"{state.value!r} evidence must carry a value")

        _ensure_deeply_immutable(self.value)

    @property
    def precedence(self) -> int:
        """Priority of this evidence: MANUAL > EXPLICIT > EXTRACTED > others."""
        if self.state is ValueState.MANUAL:
            return 3
        if self.state is ValueState.EXPLICIT:
            return 2
        if self.state is ValueState.EXTRACTED:
            return 1
        return 0


def _resolve[T](evidence: tuple[Evidence[T], ...]) -> tuple[T | None, ValueState]:
    concrete = tuple(item for item in evidence if item.state in CONCRETE_STATES)

    if concrete:
        top_priority = max(item.precedence for item in concrete)
        top = tuple(item for item in concrete if item.precedence == top_priority)

        top_values: list[T] = []
        for item in top:
            if item.value not in top_values:
                top_values.append(item.value)

        if len(top_values) == 1:
            selected = top_values[0]
            if any(item.value != selected for item in concrete):
                return selected, ValueState.CONFLICTING
            return selected, top[0].state

        return None, ValueState.CONFLICTING

    if any(item.state is ValueState.AMBIGUOUS for item in evidence):
        return None, ValueState.AMBIGUOUS

    if any(item.state is ValueState.UNKNOWN for item in evidence):
        return None, ValueState.UNKNOWN

    return None, ValueState.MISSING


@dataclass(frozen=True, slots=True)
class Provenanced[T]:
    """All evidence for one attribute, plus the resolved value and state.

    Resolution applies the precedence MANUAL > EXPLICIT > EXTRACTED. A unique
    highest-priority value is selected; a tie at the highest priority yields
    ``CONFLICTING`` with no value. Lower-priority disagreements are kept in
    ``evidence`` and exposed by ``disagreements``/``alternatives``.

    When ``value`` is set and the state is ``CONFLICTING``, the selected value
    won on precedence and the conflict is with lower-priority evidence. When
    ``value`` is ``None``, no value could be selected.
    """

    evidence: tuple[Evidence[T], ...]
    value: T | None = field(init=False)
    state: ValueState = field(init=False)

    def __post_init__(self) -> None:
        try:
            evidence = tuple(self.evidence)
        except TypeError as exc:
            raise TypeError("evidence must be an iterable of Evidence") from exc

        for item in evidence:
            if not isinstance(item, Evidence):
                raise TypeError("evidence must contain only Evidence records")

        object.__setattr__(self, "evidence", evidence)
        value, state = _resolve(evidence)
        object.__setattr__(self, "value", value)
        object.__setattr__(self, "state", state)

    @property
    def disagreements(self) -> tuple[Evidence[T], ...]:
        """Evidence whose value differs from the selected one."""
        if self.value is None:
            concrete = tuple(
                item for item in self.evidence if item.state in CONCRETE_STATES
            )
            distinct: list[T] = []
            for item in concrete:
                if item.value not in distinct:
                    distinct.append(item.value)
            return concrete if len(distinct) > 1 else ()

        return tuple(
            item
            for item in self.evidence
            if item.state in CONCRETE_STATES and item.value != self.value
        )

    @property
    def alternatives(self) -> tuple[T, ...]:
        """Distinct non-selected values, in evidence order."""
        alternatives: list[T] = []
        for item in self.disagreements:
            if item.value not in alternatives:
                alternatives.append(item.value)
        return tuple(alternatives)
