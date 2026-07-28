"""冻结绩效重建的数据产品 Snapshot 引用

Revision ID: 20260724_0090
Revises: 20260724_0089
Create Date: 2026-07-24
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260724_0090"
down_revision: str | None = "20260724_0089"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("performance_daily") as batch_op:
        batch_op.add_column(sa.Column("dataset_snapshot_id", sa.String(36), nullable=True))
        batch_op.add_column(sa.Column("dataset_release_id", sa.String(36), nullable=True))
        batch_op.add_column(
            sa.Column(
                "dataset_read_mode",
                sa.String(40),
                nullable=False,
                server_default="legacy_hot_projection",
            )
        )
        batch_op.add_column(
            sa.Column(
                "dataset_query_summary",
                sa.JSON(),
                nullable=False,
                server_default="{}",
            )
        )
        batch_op.create_foreign_key(
            "fk_performance_daily_dataset_snapshot_id",
            "dataset_snapshots",
            ["dataset_snapshot_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_foreign_key(
            "fk_performance_daily_dataset_release_id",
            "dataset_releases",
            ["dataset_release_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index(
            "ix_performance_daily_dataset_snapshot_id",
            ["dataset_snapshot_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("performance_daily") as batch_op:
        batch_op.drop_index("ix_performance_daily_dataset_snapshot_id")
        batch_op.drop_constraint(
            "fk_performance_daily_dataset_release_id",
            type_="foreignkey",
        )
        batch_op.drop_constraint(
            "fk_performance_daily_dataset_snapshot_id",
            type_="foreignkey",
        )
        batch_op.drop_column("dataset_query_summary")
        batch_op.drop_column("dataset_read_mode")
        batch_op.drop_column("dataset_release_id")
        batch_op.drop_column("dataset_snapshot_id")
