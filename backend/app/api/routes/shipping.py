from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db
from app.schemas.shipping import (
    ShippingProfileCreate,
    ShippingProfileRead,
    ShippingProfileUpdate,
)
from app.services import ShippingProfileService

router = APIRouter()


def get_shipping_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ShippingProfileService:
    return ShippingProfileService(session)


@router.get("/", response_model=list[ShippingProfileRead])
async def get_shipping_profiles(
    user_id: UUID,
    service: Annotated[ShippingProfileService, Depends(get_shipping_service)],
):
    return await service.get_user_profiles(user_id)


@router.get("/default", response_model=ShippingProfileRead)
async def get_default_shipping_profile(
    user_id: UUID,
    service: Annotated[ShippingProfileService, Depends(get_shipping_service)],
):
    return await service.get_default_profile(user_id)


@router.post(
    "/",
    response_model=ShippingProfileRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_shipping_profile(
    user_id: UUID,
    data: ShippingProfileCreate,
    service: Annotated[ShippingProfileService, Depends(get_shipping_service)],
):
    return await service.create_profile(user_id, data)


@router.patch("/{profile_id}", response_model=ShippingProfileRead)
async def update_shipping_profile(
    profile_id: UUID,
    user_id: UUID,
    data: ShippingProfileUpdate,
    service: Annotated[ShippingProfileService, Depends(get_shipping_service)],
):
    return await service.update_profile(profile_id, user_id, data)


@router.patch("/{profile_id}/default", response_model=ShippingProfileRead)
async def set_default_shipping_profile(
    profile_id: UUID,
    user_id: UUID,
    service: Annotated[ShippingProfileService, Depends(get_shipping_service)],
):
    return await service.set_default_profile(profile_id, user_id)


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_shipping_profile(
    profile_id: UUID,
    user_id: UUID,
    service: Annotated[ShippingProfileService, Depends(get_shipping_service)],
):
    await service.delete_profile(profile_id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
