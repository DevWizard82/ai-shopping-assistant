from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    CacheDep,
    CurrentUser,
    get_db,
    get_google_verifier,
)
from app.cache.keys import google_auth_rate_limit
from app.core.config import settings
from app.core.exceptions import RateLimitError
from app.core.security import create_access_token, hash_requester_ip
from app.schemas.auth import (
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    GoogleAuthRequest,
    LoginRequest,
    PasswordResetOtpCompleteRequest,
    PasswordResetOtpRequest,
    PasswordResetOtpRequestResponse,
    PasswordResetOtpVerifyRequest,
    PasswordResetOtpVerifyResponse,
    ResetPasswordRequest,
    ResetPasswordResponse,
    Token,
)
from app.schemas.user import UserCreate, UserRead
from app.services import AuthService
from app.services.google_auth import GoogleTokenVerifier

router = APIRouter()


def get_auth_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> AuthService:
    return AuthService(session)


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    data: UserCreate,
    service: Annotated[AuthService, Depends(get_auth_service)],
):
    return await service.register(data)


@router.post("/login", response_model=Token)
async def login(
    data: LoginRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
):
    user = await service.authenticate(data.email, data.password)
    return Token(access_token=create_access_token(user.id, role=user.role))


@router.post("/google", response_model=Token)
async def google_login(
    data: GoogleAuthRequest,
    request: Request,
    service: Annotated[AuthService, Depends(get_auth_service)],
    verifier: Annotated[GoogleTokenVerifier, Depends(get_google_verifier)],
    cache: CacheDep,
):
    requester_ip = request.client.host if request.client else "unknown"
    ip_hash = hash_requester_ip(requester_ip, purpose="google-auth-ip")
    count, retry_after = await cache.increment_rate_limit(
        google_auth_rate_limit(ip_hash),
        window_seconds=settings.google_auth_rate_limit_window_seconds,
    )
    if count > settings.google_auth_rate_limit_requests:
        raise RateLimitError(
            "Too many Google sign-in attempts. Please try again later.",
            retry_after_seconds=retry_after,
        )

    identity = await verifier.verify(data.id_token, data.nonce)
    user = await service.login_with_google(identity)
    return Token(access_token=create_access_token(user.id, role=user.role))


@router.get("/me", response_model=UserRead)
async def get_me(current_user: CurrentUser):
    return current_user


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
async def forgot_password(
    data: ForgotPasswordRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
):
    return await service.request_password_reset(data.email)


@router.post("/reset-password", response_model=ResetPasswordResponse)
async def reset_password(
    data: ResetPasswordRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
):
    await service.reset_password(data.token, data.new_password)
    return ResetPasswordResponse(
        message="Your password has been updated. You can now sign in."
    )


@router.post(
    "/password-reset/request",
    response_model=PasswordResetOtpRequestResponse,
)
async def request_password_reset_otp(
    data: PasswordResetOtpRequest,
    request: Request,
    service: Annotated[AuthService, Depends(get_auth_service)],
):
    requester_ip = request.client.host if request.client else "unknown"
    return await service.request_password_reset_otp(data.email, requester_ip)


@router.post(
    "/password-reset/verify",
    response_model=PasswordResetOtpVerifyResponse,
)
async def verify_password_reset_otp(
    data: PasswordResetOtpVerifyRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
):
    return await service.verify_password_reset_otp(data.email, data.otp)


@router.post(
    "/password-reset/complete",
    response_model=ResetPasswordResponse,
)
async def complete_password_reset(
    data: PasswordResetOtpCompleteRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
):
    await service.complete_password_reset(data.reset_token, data.new_password)
    return ResetPasswordResponse(
        message="Your password has been updated. You can now sign in."
    )
