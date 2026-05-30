"""数据原始快照审计

Revision ID: 20260530_0016
Revises: 20260517_0015
Create Date: 2026-05-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260530_0016"
down_revision: str | None = "20260517_0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_raw_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("job_id", sa.String(length=36), nullable=True),
        sa.Column("provider_code", sa.String(length=80), nullable=False),
        sa.Column("api_name", sa.String(length=160), nullable=False),
        sa.Column("dataset", sa.String(length=120), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("fields", sa.JSON(), nullable=False),
        sa.Column("row_count", sa.BigInteger(), nullable=False),
        sa.Column("payload_hash", sa.String(length=160), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["data_jobs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_data_raw_snapshots_api_name"),
        "data_raw_snapshots",
        ["api_name"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_raw_snapshots_created_at"),
        "data_raw_snapshots",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_raw_snapshots_dataset"),
        "data_raw_snapshots",
        ["dataset"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_raw_snapshots_job_id"),
        "data_raw_snapshots",
        ["job_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_raw_snapshots_payload_hash"),
        "data_raw_snapshots",
        ["payload_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_raw_snapshots_provider_code"),
        "data_raw_snapshots",
        ["provider_code"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_data_raw_snapshots_provider_code"), table_name="data_raw_snapshots")
    op.drop_index(op.f("ix_data_raw_snapshots_payload_hash"), table_name="data_raw_snapshots")
    op.drop_index(op.f("ix_data_raw_snapshots_job_id"), table_name="data_raw_snapshots")
    op.drop_index(op.f("ix_data_raw_snapshots_dataset"), table_name="data_raw_snapshots")
    op.drop_index(op.f("ix_data_raw_snapshots_created_at"), table_name="data_raw_snapshots")
    op.drop_index(op.f("ix_data_raw_snapshots_api_name"), table_name="data_raw_snapshots")
    op.drop_table("data_raw_snapshots")
