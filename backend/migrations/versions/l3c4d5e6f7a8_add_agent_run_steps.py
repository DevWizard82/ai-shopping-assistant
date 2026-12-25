"""add agent run steps and lifecycle constraint

Revision ID: l3c4d5e6f7a8
Revises: k2b3c4d5e6f7
Create Date: 2026-12-24 00:00:00.000000

Existing runs with an unrecognised status are normalised to ``failed`` before
the lifecycle check constraint is added.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "l3c4d5e6f7a8"
down_revision: str | Sequence[str] | None = "k2b3c4d5e6f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE agent_runs SET status = 'failed' "
            "WHERE status NOT IN ('pending', 'running', 'completed', 'failed', 'cancelled')"
        )
    )
    op.create_check_constraint(
        "ck_agent_runs_status",
        "agent_runs",
        "status IN ('pending', 'running', 'completed', 'failed', 'cancelled')",
    )
    op.create_index(
        op.f("ix_agent_runs_started_at"),
        "agent_runs",
        ["started_at"],
        unique=False,
    )

    op.create_table(
        "agent_run_steps",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("tool_name", sa.String(length=100), nullable=True),
        sa.Column("tool_call_id", sa.String(length=200), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("arguments", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "result_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column("error", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('llm', 'tool')",
            name="ck_agent_run_steps_kind",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed')",
            name="ck_agent_run_steps_status",
        ),
        sa.CheckConstraint(
            "step_index >= 0",
            name="ck_agent_run_steps_step_index",
        ),
        sa.CheckConstraint(
            "latency_ms IS NULL OR latency_ms >= 0",
            name="ck_agent_run_steps_latency",
        ),
        sa.CheckConstraint(
            "input_tokens IS NULL OR input_tokens >= 0",
            name="ck_agent_run_steps_input_tokens",
        ),
        sa.CheckConstraint(
            "output_tokens IS NULL OR output_tokens >= 0",
            name="ck_agent_run_steps_output_tokens",
        ),
        sa.ForeignKeyConstraint(["run_id"], ["agent_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "run_id",
            "step_index",
            name="uq_agent_run_steps_run_step",
        ),
    )
    op.create_index(
        op.f("ix_agent_run_steps_run_id"),
        "agent_run_steps",
        ["run_id"],
        unique=False,
    )
    op.create_index(
        "ix_agent_run_steps_run_step",
        "agent_run_steps",
        ["run_id", "step_index"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_agent_run_steps_run_step", table_name="agent_run_steps")
    op.drop_index(
        op.f("ix_agent_run_steps_run_id"),
        table_name="agent_run_steps",
    )
    op.drop_table("agent_run_steps")
    op.drop_index(op.f("ix_agent_runs_started_at"), table_name="agent_runs")
    op.drop_constraint("ck_agent_runs_status", "agent_runs", type_="check")
