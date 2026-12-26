from datetime import datetime

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ConsumedOidcNonce


class ConsumedOidcNonceRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def consume(
        self,
        *,
        provider: str,
        nonce_hash: str,
        expires_at: datetime,
        now: datetime,
    ) -> bool:
        """Atomically record a one-time OIDC nonce; returns False on replay."""
        await self.session.execute(
            delete(ConsumedOidcNonce).where(
                ConsumedOidcNonce.expires_at <= now
            )
        )
        try:
            async with self.session.begin_nested():
                self.session.add(
                    ConsumedOidcNonce(
                        provider=provider,
                        nonce_hash=nonce_hash,
                        expires_at=expires_at,
                    )
                )
                await self.session.flush()
            return True
        except IntegrityError:
            return False
