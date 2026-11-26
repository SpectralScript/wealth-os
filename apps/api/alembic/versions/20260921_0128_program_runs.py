"""增加宿主运行聚合及不可变执行快照。

Revision ID: 20260921_0128
Revises: 20260820_0127
"""

import sqlalchemy as sa

from alembic import op

revision = "20260921_0128"
down_revision = "20260820_0127"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "program_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("lock_version", sa.Integer(), nullable=False),
        sa.Column("input_json", sa.Text(), nullable=False),
        sa.Column("environment_json", sa.Text(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.UniqueConstraint("owner_user_id", "idempotency_key", name="uq_program_runs_owner_key"),
        sa.CheckConstraint(
            "status IN ('QUEUED','RUNNING','SUCCEEDED','FAILED','CANCELLED')",
            name="ck_program_runs_status",
        ),
        sa.CheckConstraint("lock_version >= 1", name="ck_program_runs_version"),
    )
    op.create_index("ix_program_runs_owner_user_id", "program_runs", ["owner_user_id"])


def downgrade() -> None:
    op.drop_index("ix_program_runs_owner_user_id", table_name="program_runs")
    op.drop_table("program_runs")
