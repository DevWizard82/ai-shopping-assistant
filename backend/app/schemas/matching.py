"""Read schemas for matching results.

Every field maps explicitly to an existing domain field. No generic
serialization or ORM access is involved.
"""

from uuid import UUID

from pydantic import BaseModel

from app.domain.matching.results import (
    MatchOutcome,
    OverallRelation,
    SignalDirection,
    SignalKind,
    SignalStrength,
)


class ProductMatchRequest(BaseModel):
    left_product_id: UUID
    right_product_id: UUID


class MatchSignalRead(BaseModel):
    kind: SignalKind
    direction: SignalDirection
    strength: SignalStrength
    attribute_key: str | None
    explanation: str


class KeyComponentRead(BaseModel):
    key: str
    tokens: list[str]


class FamilyKeyRead(BaseModel):
    category: str
    components: list[KeyComponentRead]
    unresolved: list[str]


class VariantKeyRead(BaseModel):
    family: FamilyKeyRead
    components: list[KeyComponentRead]
    unresolved: list[str]


class FamilyMatchResultRead(BaseModel):
    outcome: MatchOutcome
    left_family_key: FamilyKeyRead
    right_family_key: FamilyKeyRead
    signals: list[MatchSignalRead]
    configuration_issues: list[str]


class VariantMatchResultRead(BaseModel):
    outcome: MatchOutcome
    left_variant_key: VariantKeyRead
    right_variant_key: VariantKeyRead
    signals: list[MatchSignalRead]
    unresolved_attributes: list[str]
    configuration_issues: list[str]


class ProductMatchResultRead(BaseModel):
    relation: OverallRelation
    family: FamilyMatchResultRead
    variant: VariantMatchResultRead | None
    signals: list[MatchSignalRead]
    explanation: list[str]
    configuration_issues: list[str]
