"""Explicit mappers from normalization domain results to API schemas."""

from app.schemas.normalization import NormalizationResultRead
from app.services.normalization import NormalizationResult

__all__ = ["normalization_result_to_read"]


def normalization_result_to_read(
    result: NormalizationResult,
) -> NormalizationResultRead:
    if not isinstance(result, NormalizationResult):
        raise TypeError("result must be a NormalizationResult")

    return NormalizationResultRead(
        product_id=result.product_id,
        generation=result.generation,
        rules_rank=result.rules_rank,
        normalization_version=result.normalization_version,
        attribute_keys=[key.value for key in result.attribute_keys],
        gtin_claim_count=result.gtin_claim_count,
        mpn_claim_count=result.mpn_claim_count,
        rejected_identifier_count=result.rejected_identifier_count,
        listing_ids=list(result.listing_ids),
    )
