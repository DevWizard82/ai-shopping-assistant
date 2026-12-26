from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PasswordResetOtp


class PasswordResetOtpRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        user_id: UUID,
        otp_hash: str,
        expires_at: datetime,
        requester_ip_hash: str | None,
    ) -> PasswordResetOtp:
        record = PasswordResetOtp(
            user_id=user_id,
            otp_hash=otp_hash,
            expires_at=expires_at,
            requester_ip_hash=requester_ip_hash,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def get_latest_active_for_update(
        self,
        user_id: UUID,
        now: datetime,
    ) -> PasswordResetOtp | None:
        result = await self.session.execute(
            select(PasswordResetOtp)
            .where(
                PasswordResetOtp.user_id == user_id,
                PasswordResetOtp.used_at.is_(None),
                PasswordResetOtp.expires_at > now,
            )
            .order_by(
                PasswordResetOtp.created_at.desc(),
                PasswordResetOtp.id.desc(),
            )
            .limit(1)
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def has_recent_for_user(
        self,
        user_id: UUID,
        since: datetime,
    ) -> bool:
        result = await self.session.execute(
            select(PasswordResetOtp.id)
            .where(
                PasswordResetOtp.user_id == user_id,
                PasswordResetOtp.created_at > since,
            )
            .limit(1)
        )
        return result.scalar_one_or_none() is not None

    async def count_for_user_since(
        self,
        user_id: UUID,
        since: datetime,
    ) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(PasswordResetOtp)
            .where(
                PasswordResetOtp.user_id == user_id,
                PasswordResetOtp.created_at >= since,
            )
        )
        return result.scalar_one()

    async def count_for_ip_since(
        self,
        requester_ip_hash: str,
        since: datetime,
    ) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(PasswordResetOtp)
            .where(
                PasswordResetOtp.requester_ip_hash == requester_ip_hash,
                PasswordResetOtp.created_at >= since,
            )
        )
        return result.scalar_one()

    async def increment_attempt_atomic(
        self,
        otp_id: UUID,
        max_attempts: int,
        now: datetime,
    ) -> bool:
        result = await self.session.execute(
            update(PasswordResetOtp)
            .where(
                PasswordResetOtp.id == otp_id,
                PasswordResetOtp.used_at.is_(None),
                PasswordResetOtp.expires_at > now,
                PasswordResetOtp.attempts < max_attempts,
            )
            .values(attempts=PasswordResetOtp.attempts + 1)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    async def consume_atomic(
        self,
        otp_id: UUID,
        user_id: UUID,
        now: datetime,
    ) -> bool:
        result = await self.session.execute(
            update(PasswordResetOtp)
            .where(
                PasswordResetOtp.id == otp_id,
                PasswordResetOtp.user_id == user_id,
                PasswordResetOtp.used_at.is_(None),
                PasswordResetOtp.expires_at > now,
            )
            .values(used_at=now)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    async def invalidate_active_for_user(
        self,
        user_id: UUID,
        now: datetime,
        exclude_id: UUID | None = None,
    ) -> None:
        statement = update(PasswordResetOtp).where(
            PasswordResetOtp.user_id == user_id,
            PasswordResetOtp.used_at.is_(None),
        )
        if exclude_id is not None:
            statement = statement.where(PasswordResetOtp.id != exclude_id)
        await self.session.execute(
            statement.values(used_at=now).execution_options(
                synchronize_session=False
            )
        )

    async def delete_expired_before(self, cutoff: datetime) -> None:
        await self.session.execute(
            delete(PasswordResetOtp)
            .where(PasswordResetOtp.expires_at < cutoff)
            .execution_options(synchronize_session=False)
        )
