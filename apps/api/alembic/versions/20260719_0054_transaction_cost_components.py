"""增加交易费用组件明细

Revision ID: 20260719_0054
Revises: 20260719_0053
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0054"
down_revision: str | None = "20260719_0053"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("order_plans") as batch_op:
        batch_op.add_column(
            sa.Column(
                "estimated_fee_breakdown",
                sa.JSON(),
                server_default="[]",
                nullable=False,
            )
        )
    with op.batch_alter_table("rebalance_legs") as batch_op:
        batch_op.add_column(
            sa.Column(
                "estimated_fee_breakdown",
                sa.JSON(),
                server_default="[]",
                nullable=False,
            )
        )
    with op.batch_alter_table("trades") as batch_op:
        batch_op.add_column(
            sa.Column(
                "fee_breakdown",
                sa.JSON(),
                server_default="[]",
                nullable=False,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("trades") as batch_op:
        batch_op.drop_column("fee_breakdown")
    with op.batch_alter_table("rebalance_legs") as batch_op:
        batch_op.drop_column("estimated_fee_breakdown")
    with op.batch_alter_table("order_plans") as batch_op:
        batch_op.drop_column("estimated_fee_breakdown")
