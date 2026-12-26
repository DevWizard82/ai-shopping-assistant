"""add password reset OTP challenges

Revision ID: m4d5e6f7a8b9
Revises: l3c4d5e6f7a8
Create Date: 2026-12-25 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "m4d5e6f7a8b9"
down_revision: str | Sequence[str] | None = "l3c4d5e6f7a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "password_reset_otps",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("otp_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "attempts",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column("requester_ip_hash", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "attempts >= 0",
            name="ck_password_reset_otps_attempts",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_password_reset_otps_expires_at",
        "password_reset_otps",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_password_reset_otps_ip_created",
        "password_reset_otps",
        ["requester_ip_hash", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_password_reset_otps_user_created",
        "password_reset_otps",
        ["user_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_password_reset_otps_user_created",
        table_name="password_reset_otps",
    )
    op.drop_index(
        "ix_password_reset_otps_ip_created",
        table_name="password_reset_otps",
    )
    op.drop_index(
        "ix_password_reset_otps_expires_at",
        table_name="password_reset_otps",
    )
    op.drop_table("password_reset_otps")
