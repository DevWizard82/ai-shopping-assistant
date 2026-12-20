"""Matching API routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser, get_db
from app.api.mappers.matching import product_match_to_read
from app.schemas.matching import ProductMatchRequest, ProductMatchResultRead
from app.services.matching import MatchingService
from app.services.registries import UnsupportedCategoryError

router = APIRouter()


@router.post("/product", response_model=ProductMatchResultRead)
async def match_product(
    payload: ProductMatchRequest,
    current_user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_db)],
):
    """Match two persisted products. Read-only and compute-only."""
    service = MatchingService(session)

    try:
        result = await service.match_products(
            payload.left_product_id,
            payload.right_product_id,
        )
    except UnsupportedCategoryError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Product not found") from exc

    return product_match_to_read(result)
