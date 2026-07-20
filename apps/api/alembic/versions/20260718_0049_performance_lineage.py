"""增加绩效快照版本与数据血缘

Revision ID: 20260718_0049
Revises: 20260718_0048
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0049"
down_revision: str | None = "20260718_0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("performance_daily") as batch_op:
        batch_op.add_column(
            sa.Column(
                "status",
                sa.String(length=40),
                nullable=False,
                server_default="legacy",
            )
        )
        batch_op.add_column(
            sa.Column(
                "model_version",
                sa.String(length=80),
                nullable=False,
                server_default="manual-v0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "input_hash",
                sa.String(length=64),
                nullable=False,
                server_default="",
            )
        )
        batch_op.add_column(
            sa.Column(
                "generation",
                sa.Integer(),
                nullable=False,
                server_default="1",
            )
        )
        batch_op.add_column(
            sa.Column(
                "data_lineage",
                sa.JSON(),
                nullable=False,
                server_default="{}",
            )
        )
        batch_op.add_column(
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            )
        )
        batch_op.create_index(
            "ix_performance_daily_input_hash",
            ["input_hash"],
        )
        batch_op.create_index(
            "ix_performance_daily_status",
            ["status"],
        )


def downgrade() -> None:
    with op.batch_alter_table("performance_daily") as batch_op:
        batch_op.drop_index("ix_performance_daily_status")
        batch_op.drop_index("ix_performance_daily_input_hash")
        batch_op.drop_column("updated_at")
        batch_op.drop_column("data_lineage")
        batch_op.drop_column("generation")
        batch_op.drop_column("input_hash")
        batch_op.drop_column("model_version")
        batch_op.drop_column("status")
