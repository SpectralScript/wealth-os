"""再平衡市场规则与执行约束证据

Revision ID: 20260718_0034
Revises: 20260718_0033
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0034"
down_revision: str | None = "20260718_0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("rebalance_legs") as batch_op:
        batch_op.add_column(
            sa.Column(
                "execution_constraints",
                sa.JSON(),
                nullable=False,
                server_default="{}",
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("rebalance_legs") as batch_op:
        batch_op.drop_column("execution_constraints")
