"""增加订单部分成交进度

Revision ID: 20260718_0040
Revises: 20260718_0039
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0040"
down_revision: str | None = "20260718_0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("orders") as batch_op:
        batch_op.add_column(
            sa.Column(
                "filled_quantity",
                sa.Numeric(24, 4),
                server_default="0",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "remaining_quantity",
                sa.Numeric(24, 4),
                server_default="0",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "average_fill_price",
                sa.Numeric(18, 4),
                server_default="0",
                nullable=False,
            )
        )

    op.execute(
        """
        UPDATE orders
        SET filled_quantity = CASE
                WHEN status = 'filled' THEN quantity
                ELSE 0
            END,
            remaining_quantity = CASE
                WHEN status = 'filled' THEN 0
                ELSE quantity
            END,
            average_fill_price = COALESCE(
                (
                    SELECT SUM(trades.price * trades.quantity)
                           / NULLIF(SUM(trades.quantity), 0)
                    FROM trades
                    WHERE trades.order_id = orders.id
                ),
                0
            )
        """
    )


def downgrade() -> None:
    with op.batch_alter_table("orders") as batch_op:
        batch_op.drop_column("average_fill_price")
        batch_op.drop_column("remaining_quantity")
        batch_op.drop_column("filled_quantity")
