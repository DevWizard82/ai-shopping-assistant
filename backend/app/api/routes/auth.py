from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    AUTH_COOKIE_NAME,
    CacheDep,
    CurrentUser,
    bearer_scheme,
    get_db,
    get_google_verifier,
)
from app.cache.keys import google_auth_rate_limit
from app.core.config import settings
from app.core.exceptions import RateLimitError, UnauthorizedError
from app.core.security import create_access_token, decode_access_token, hash_requester_ip
from app.repositories import UserRepository
from app.schemas.auth import (
    AuthSessionResponse,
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


def _set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.environment == "production",
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )


def _clear_auth_cookie(response: Response) -> None:
    response.delete_cookie(
        key=AUTH_COOKIE_NAME,
        path="/",
        samesite="lax",
        httponly=True,
        secure=settings.environment == "production",
    )


@router.post("/login", response_model=Token)
async def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    service: Annotated[AuthService, Depends(get_auth_service)],
):
    user = await service.authenticate(data.email, data.password)
    token = create_access_token(user.id, role=user.role)
    if request.headers.get("x-auth-cookie") == "1":
        _set_auth_cookie(response, token)
    return Token(access_token=token)


@router.post("/google", response_model=Token)
async def google_login(
    data: GoogleAuthRequest,
    request: Request,
    response: Response,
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
    token = create_access_token(user.id, role=user.role)
    if request.headers.get("x-auth-cookie") == "1":
        _set_auth_cookie(response, token)
    return Token(access_token=token)


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(response: Response):
    _clear_auth_cookie(response)
    return {"message": "Signed out"}


@router.get("/me", response_model=UserRead)
async def get_me(current_user: CurrentUser):
    return current_user


@router.get("/session", response_model=AuthSessionResponse)
async def get_session_status(
    request: Request,
    response: Response,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    raw_token = (
        credentials.credentials
        if credentials and credentials.credentials
        else request.cookies.get(AUTH_COOKIE_NAME)
    )
    if not raw_token:
        return AuthSessionResponse(authenticated=False, user=None)

    try:
        user_id = decode_access_token(raw_token)
    except UnauthorizedError:
        if request.cookies.get(AUTH_COOKIE_NAME):
            _clear_auth_cookie(response)
        return AuthSessionResponse(authenticated=False, user=None)

    user = await UserRepository(session).get_by_id(user_id)
    if user is None or not user.is_active:
        if request.cookies.get(AUTH_COOKIE_NAME):
            _clear_auth_cookie(response)
        return AuthSessionResponse(authenticated=False, user=None)

    return AuthSessionResponse(authenticated=True, user=UserRead.model_validate(user))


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
