from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser, get_db
from app.schemas.search_result import SearchResultCreate, SearchResultRead
from app.services import SearchResultService

router = APIRouter()


def get_search_result_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> SearchResultService:
    return SearchResultService(session)


@router.post(
    "/",
    response_model=SearchResultRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_search_result(
    data: SearchResultCreate,
    current_user: CurrentUser,
    service: Annotated[
        SearchResultService,
        Depends(get_search_result_service),
    ],
):
    return await service.create_result(
        session_id=data.session_id,
        user_id=current_user.id,
        listing_id=data.listing_id,
        rank=data.rank,
        relevance_score=data.relevance_score,
        notes=data.notes,
        captured_price=data.captured_price,
        captured_currency=data.captured_currency,
    )


@router.get(
    "/session/{session_id}",
    response_model=list[SearchResultRead],
)
async def get_session_search_results(
    session_id: UUID,
    current_user: CurrentUser,
    service: Annotated[
        SearchResultService,
        Depends(get_search_result_service),
    ],
):
    return await service.get_session_results(session_id, current_user.id)


@router.get("/{result_id}", response_model=SearchResultRead)
async def get_search_result(
    result_id: UUID,
    current_user: CurrentUser,
    service: Annotated[
        SearchResultService,
        Depends(get_search_result_service),
    ],
):
    return await service.get_result(result_id, current_user.id)


@router.delete("/{result_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_search_result(
    result_id: UUID,
    current_user: CurrentUser,
    service: Annotated[
        SearchResultService,
        Depends(get_search_result_service),
    ],
):
    await service.delete_result(result_id, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
