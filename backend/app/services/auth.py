import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    RateLimitError,
    UnauthorizedError,
)
from app.core.security import (
    create_password_reset_token,
    create_password_reset_verification_token,
    decode_password_reset_token,
    decode_password_reset_verification_token,
    generate_otp,
    hash_oidc_nonce,
    hash_otp,
    hash_password,
    hash_requester_ip,
    verify_otp_hash,
    verify_password,
)
from app.models import ExternalIdentity, User
from app.repositories import (
    ConsumedOidcNonceRepository,
    ExternalIdentityRepository,
    PasswordResetOtpRepository,
    UserRepository,
)
from app.schemas.auth import (
    ForgotPasswordResponse,
    PasswordResetOtpRequestResponse,
    PasswordResetOtpVerifyResponse,
)
from app.schemas.user import UserCreate
from app.services.email import EmailService
from app.services.google_auth import GoogleIdentity, InvalidGoogleTokenError
from app.services.user import UserService

logger = logging.getLogger(__name__)

_GOOGLE_PROVIDER = "google"
_LINK_REQUIRED_MESSAGE = (
    "An account with this email already exists. Sign in with your password; "
    "Google Sign-In does not link automatically."
)


class AuthService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.users = UserRepository(session)
        self.external_identities = ExternalIdentityRepository(session)
        self.consumed_nonces = ConsumedOidcNonceRepository(session)
        self.password_reset_otps = PasswordResetOtpRepository(session)
        self.user_service = UserService(session)
        self.email_service = EmailService()

    async def register(self, user_data: UserCreate) -> User:
        return await self.user_service.create_user(
            user_data,
            hash_password(user_data.password),
        )

    async def authenticate(self, email: str, password: str) -> User:
        user = await self.users.get_by_email(email)

        if (
            user is None
            or not user.is_active
            or not verify_password(password, user.hashed_password)
        ):
            raise UnauthorizedError("Incorrect email or password")

        return user

    async def _consume_google_nonce(self, identity: GoogleIdentity) -> None:
        if identity.nonce is None:
            return
        now = datetime.now(UTC)
        expires_at = identity.token_expires_at or (now + timedelta(hours=1))
        consumed = await self.consumed_nonces.consume(
            provider=_GOOGLE_PROVIDER,
            nonce_hash=hash_oidc_nonce(_GOOGLE_PROVIDER, identity.nonce),
            expires_at=expires_at,
            now=now,
        )
        if not consumed:
            raise InvalidGoogleTokenError(
                "Google ID token nonce has already been used."
            )

    async def login_with_google(self, identity: GoogleIdentity) -> User:
        if not identity.email_verified:
            raise ForbiddenError("Google account email is not verified.")

        await self._consume_google_nonce(identity)

        existing = await self.external_identities.get_by_provider_subject(
            _GOOGLE_PROVIDER,
            identity.subject,
        )
        if existing is not None:
            return await self._resolve_existing_identity(existing, identity)

        if await self.users.get_by_email(identity.email) is not None:
            # Another first login for the same Google account may have
            # committed between the identity lookup and the email lookup.
            existing = await self.external_identities.get_by_provider_subject(
                _GOOGLE_PROVIDER,
                identity.subject,
            )
            if existing is not None:
                return await self._resolve_existing_identity(
                    existing,
                    identity,
                )
            raise ConflictError(_LINK_REQUIRED_MESSAGE)

        try:
            user = await self.users.create_external(
                email=identity.email,
                full_name=identity.name,
            )
            await self.external_identities.create(
                user_id=user.id,
                provider=_GOOGLE_PROVIDER,
                subject=identity.subject,
                email=identity.email,
                email_verified=identity.email_verified,
            )
            await self.session.commit()
            return user
        except IntegrityError:
            await self.session.rollback()
            await self._consume_google_nonce(identity)

            existing = await self.external_identities.get_by_provider_subject(
                _GOOGLE_PROVIDER,
                identity.subject,
            )
            if existing is not None:
                return await self._resolve_existing_identity(
                    existing,
                    identity,
                )

            if await self.users.get_by_email(identity.email) is not None:
                raise ConflictError(_LINK_REQUIRED_MESSAGE)

            raise

    async def _resolve_existing_identity(
        self,
        existing: ExternalIdentity,
        identity: GoogleIdentity,
    ) -> User:
        user = await self.users.get_by_id(existing.user_id)
        if user is None:
            raise UnauthorizedError("Google sign-in failed.")
        if not user.is_active:
            raise ForbiddenError("This account is disabled.")

        if (
            existing.email != identity.email
            or existing.email_verified != identity.email_verified
        ):
            existing.email = identity.email
            existing.email_verified = identity.email_verified
            await self.session.commit()
        return user

    async def request_password_reset(self, email: str) -> ForgotPasswordResponse:
        user = await self.users.get_by_email(email)
        expires = settings.password_reset_expire_minutes
        delivery = "smtp" if settings.smtp_host else "log"
        dev_reset_url: str | None = None

        if user is not None and user.is_active:
            token = create_password_reset_token(user.id)
            base_url = settings.frontend_url.rstrip("/")
            reset_url = f"{base_url}/reset-password?{urlencode({'token': token})}"
            delivery = await self.email_service.send_password_reset_email(
                to_email=user.email,
                reset_url=reset_url,
                expires_minutes=expires,
            )
            if delivery == "log" and settings.environment in {"development", "test"}:
                dev_reset_url = reset_url

        return ForgotPasswordResponse(
            message=(
                "If an account exists for that address, a password reset link "
                "has been sent to your email."
            ),
            expires_in_minutes=expires,
            delivery=delivery,
            dev_reset_url=dev_reset_url,
        )

    async def reset_password(self, token: str, new_password: str) -> None:
        user_id = decode_password_reset_token(token)
        user = await self.users.get_by_id(user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("Invalid or expired password reset link")

        user.hashed_password = hash_password(new_password)
        await self.session.commit()

    async def request_password_reset_otp(
        self,
        email: str,
        requester_ip: str,
    ) -> PasswordResetOtpRequestResponse:
        expires_minutes = settings.password_reset_otp_expire_minutes
        response = PasswordResetOtpRequestResponse(
            message=(
                "If an account exists for that address, a password reset code "
                "has been sent to your email."
            ),
            expires_in_minutes=expires_minutes,
            resend_after_seconds=(
                settings.password_reset_otp_resend_cooldown_seconds
            ),
        )
        now = datetime.now(UTC)

        user = await self.users.get_by_email(email)
        if user is None or not user.is_active:
            return response

        # Serialize concurrent requests for the same account so cooldown,
        # per-account rate limits and active-code invalidation stay consistent.
        locked_user = await self.users.get_by_id_for_update(user.id)
        if locked_user is None or not locked_user.is_active:
            return response

        window_start = now - timedelta(
            minutes=settings.password_reset_otp_request_window_minutes
        )
        cooldown_start = now - timedelta(
            seconds=settings.password_reset_otp_resend_cooldown_seconds
        )
        requester_ip_hash = hash_requester_ip(requester_ip)

        if await self.password_reset_otps.has_recent_for_user(
            locked_user.id,
            cooldown_start,
        ):
            return response
        if (
            await self.password_reset_otps.count_for_user_since(
                locked_user.id,
                window_start,
            )
            >= settings.password_reset_otp_max_requests_per_account
        ):
            return response
        if (
            await self.password_reset_otps.count_for_ip_since(
                requester_ip_hash,
                window_start,
            )
            >= settings.password_reset_otp_max_requests_per_ip
        ):
            return response

        await self.password_reset_otps.delete_expired_before(
            now
            - timedelta(hours=settings.password_reset_otp_retention_hours)
        )

        otp = generate_otp()
        record = await self.password_reset_otps.create(
            user_id=locked_user.id,
            otp_hash=hash_otp(locked_user.id, otp),
            expires_at=now + timedelta(minutes=expires_minutes),
            requester_ip_hash=requester_ip_hash,
        )

        try:
            await self.email_service.send_password_reset_otp_email(
                to_email=locked_user.email,
                otp=otp,
                expires_minutes=expires_minutes,
            )
        except Exception as exc:  # noqa: BLE001 - delivery failure must stay generic
            await self.session.rollback()
            logger.warning(
                "Password reset OTP email delivery failed (%s)",
                type(exc).__name__,
            )
            return response

        await self.password_reset_otps.invalidate_active_for_user(
            locked_user.id,
            now=now,
            exclude_id=record.id,
        )
        await self.session.commit()
        return response

    async def verify_password_reset_otp(
        self,
        email: str,
        otp: str,
    ) -> PasswordResetOtpVerifyResponse:
        generic_error = "Invalid or expired verification code."
        user = await self.users.get_by_email(email)
        if user is None or not user.is_active:
            raise BusinessRuleError(generic_error)

        now = datetime.now(UTC)
        record = await self.password_reset_otps.get_latest_active_for_update(
            user.id,
            now,
        )
        if record is None:
            raise BusinessRuleError(generic_error)

        if not await self.password_reset_otps.increment_attempt_atomic(
            record.id,
            settings.password_reset_otp_max_attempts,
            now=now,
        ):
            raise RateLimitError(
                "Too many verification attempts. Request a new code.",
                retry_after_seconds=(
                    settings.password_reset_otp_resend_cooldown_seconds or None
                ),
            )

        if not verify_otp_hash(user.id, otp, record.otp_hash):
            await self.session.commit()
            raise BusinessRuleError(generic_error)

        reset_token = create_password_reset_verification_token(
            user.id,
            record.id,
            expires_at=record.expires_at,
        )
        await self.session.commit()

        return PasswordResetOtpVerifyResponse(
            reset_token=reset_token,
            expires_in_minutes=settings.password_reset_otp_expire_minutes,
        )

    async def complete_password_reset(
        self,
        reset_token: str,
        new_password: str,
    ) -> None:
        user_id, otp_id = decode_password_reset_verification_token(reset_token)
        now = datetime.now(UTC)
        hashed_password = hash_password(new_password)

        user = await self.users.get_by_id_for_update(user_id)
        if user is None or not user.is_active:
            await self.session.rollback()
            raise BusinessRuleError("Invalid or expired password reset session.")

        consumed = await self.password_reset_otps.consume_atomic(
            otp_id=otp_id,
            user_id=user_id,
            now=now,
        )
        if not consumed:
            await self.session.rollback()
            raise BusinessRuleError("Invalid or expired password reset session.")

        user.hashed_password = hashed_password
        await self.password_reset_otps.invalidate_active_for_user(
            user_id,
            now=now,
        )
        await self.session.commit()
