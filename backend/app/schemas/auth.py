from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.user import UserRead


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class AuthSessionResponse(BaseModel):
    authenticated: bool
    user: UserRead | None = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    message: str
    expires_in_minutes: int
    delivery: Literal["smtp", "log"] = "log"
    dev_reset_url: str | None = None


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=2048)
    new_password: str = Field(min_length=8, max_length=128)


class ResetPasswordResponse(BaseModel):
    message: str


class GoogleAuthRequest(BaseModel):
    id_token: str = Field(min_length=20, max_length=8192)
    nonce: str | None = Field(default=None, min_length=8, max_length=128)


class PasswordResetOtpRequest(BaseModel):
    email: EmailStr


class PasswordResetOtpRequestResponse(BaseModel):
    message: str
    expires_in_minutes: int
    resend_after_seconds: int


class PasswordResetOtpVerifyRequest(BaseModel):
    email: EmailStr
    otp: str = Field(pattern=r"^\d{6}$")


class PasswordResetOtpVerifyResponse(BaseModel):
    reset_token: str
    expires_in_minutes: int


class PasswordResetOtpCompleteRequest(BaseModel):
    reset_token: str = Field(min_length=10, max_length=2048)
    new_password: str = Field(min_length=8, max_length=128)
