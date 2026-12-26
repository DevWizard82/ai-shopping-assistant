"""add consumed oidc nonces

Revision ID: o6f7a8b9c0d1
Revises: n5e6f7a8b9c0
Create Date: 2026-12-25 21:15:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "o6f7a8b9c0d1"
down_revision: str | Sequence[str] | None = "n5e6f7a8b9c0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "consumed_oidc_nonces",
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("nonce_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "length(trim(provider)) > 0",
            name="ck_consumed_oidc_nonces_provider_not_blank",
        ),
        sa.CheckConstraint(
            "length(trim(nonce_hash)) = 64",
            name="ck_consumed_oidc_nonces_nonce_hash_len",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider",
            "nonce_hash",
            name="uq_consumed_oidc_nonces_provider_nonce_hash",
        ),
    )
    op.create_index(
        "ix_consumed_oidc_nonces_expires_at",
        "consumed_oidc_nonces",
        ["expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_consumed_oidc_nonces_expires_at",
        table_name="consumed_oidc_nonces",
    )
    op.drop_table("consumed_oidc_nonces")
