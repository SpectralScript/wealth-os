"""回测运行用户归属

Revision ID: 20260718_0023
Revises: 20260718_0022
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0023"
down_revision: str | None = "20260718_0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("backtest_runs") as batch_op:
        batch_op.add_column(
            sa.Column("owner_user_id", sa.String(length=36), nullable=True),
        )
        batch_op.create_foreign_key(
            "fk_backtest_runs_owner_user_id_users",
            "users",
            ["owner_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_backtest_runs_owner_user_id",
            ["owner_user_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("backtest_runs") as batch_op:
        batch_op.drop_index("ix_backtest_runs_owner_user_id")
        batch_op.drop_constraint(
            "fk_backtest_runs_owner_user_id_users",
            type_="foreignkey",
        )
        batch_op.drop_column("owner_user_id")
