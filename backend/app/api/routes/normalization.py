"""Normalization API routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CacheDep, CuratorUser, get_db
from app.api.mappers.normalization import normalization_result_to_read
from app.schemas.normalization import NormalizationResultRead
from app.services.normalization import (
    ConcurrentNormalizationError,
    NormalizationService,
    RankDowngradeDenied,
    UnsupportedCategoryError,
)

router = APIRouter()


@router.post(
    "/{product_id}/normalize",
    response_model=NormalizationResultRead,
)
async def normalize_product(
    product_id: UUID,
    current_user: CuratorUser,
    session: Annotated[AsyncSession, Depends(get_db)],
    cache: CacheDep,
):
    """Run normalization for one product as a curator or admin.

    The service owns the transaction. No client-controlled version, rank or
    recovery capability is accepted.
    """
    service = NormalizationService(session, cache)

    try:
        result = await service.normalize_product(product_id)
    except UnsupportedCategoryError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ConcurrentNormalizationError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Normalization generation changed",
                "observed_generation": exc.observed_generation,
                "current_generation": exc.current_generation,
            },
        ) from exc
    except RankDowngradeDenied as exc:
        raise HTTPException(
            status_code=403,
            detail="Rules rank downgrade is not permitted",
        ) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Product not found") from exc

    return normalization_result_to_read(result)
