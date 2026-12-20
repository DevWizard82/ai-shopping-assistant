"""Read schemas for normalization results."""

from uuid import UUID

from pydantic import BaseModel


class NormalizationResultRead(BaseModel):
    """Explicit API representation of ``NormalizationResult``."""

    product_id: UUID
    generation: int
    rules_rank: int
    normalization_version: str
    attribute_keys: list[str]
    gtin_claim_count: int
    mpn_claim_count: int
    rejected_identifier_count: int
    listing_ids: list[UUID]
