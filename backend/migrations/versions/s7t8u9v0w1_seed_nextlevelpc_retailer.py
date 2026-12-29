"""seed the default NextLevelPC retailer configuration

Revision ID: s7t8u9v0w1
Revises: p7g8h9i0j1k2
Create Date: 2026-12-29 18:00:00.000000

"""

from collections.abc import Sequence
from uuid import UUID

import sqlalchemy as sa
from alembic import op

revision: str = "s7t8u9v0w1"
down_revision: str | Sequence[str] | None = "s1t2u3v4w5x6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RETAILER_ID = UUID("a1b2c3d4-e5f6-7890-abcd-ef1234567890")
_RETAILER_NAME = "NextLevelPC"
_ADAPTER_SLUG = "nextlevelpc"

_RETAILERS = sa.table(
    "retailers",
    sa.column("id", sa.Uuid()),
    sa.column("name", sa.String(length=150)),
    sa.column("website_url", sa.String(length=500)),
    sa.column("country_code", sa.String(length=2)),
    sa.column("adapter_slug", sa.String(length=50)),
    sa.column("is_active", sa.Boolean()),
)


def upgrade() -> None:
    """Create an active default retailer only when no NextLevelPC configuration exists."""
    bind = op.get_bind()

    configured_adapter = bind.execute(
        sa.select(_RETAILERS.c.id)
        .where(_RETAILERS.c.adapter_slug == _ADAPTER_SLUG)
        .limit(1)
    ).first()
    if configured_adapter is not None:
        return

    named_retailer = bind.execute(
        sa.select(_RETAILERS.c.id)
        .where(sa.func.lower(_RETAILERS.c.name) == _RETAILER_NAME.lower())
        .limit(1)
    ).first()
    if named_retailer is not None:
        return

    bind.execute(
        sa.insert(_RETAILERS).values(
            id=_RETAILER_ID,
            name=_RETAILER_NAME,
            website_url="https://www.nextlevelpc.ma",
            country_code="MA",
            adapter_slug=_ADAPTER_SLUG,
            is_active=True,
        )
    )


def downgrade() -> None:
    """Remove only the default retailer row created by this migration."""
    op.get_bind().execute(
        sa.delete(_RETAILERS).where(
            _RETAILERS.c.id == _RETAILER_ID,
            _RETAILERS.c.name == _RETAILER_NAME,
            _RETAILERS.c.adapter_slug == _ADAPTER_SLUG,
        )
    )
