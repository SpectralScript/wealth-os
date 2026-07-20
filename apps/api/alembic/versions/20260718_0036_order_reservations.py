"""订单资金与可卖数量预占

Revision ID: 20260718_0036
Revises: 20260718_0035
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0036"
down_revision: str | None = "20260718_0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("orders") as batch_op:
        batch_op.add_column(
            sa.Column(
                "reserved_cash",
                sa.Numeric(24, 4),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "reserved_quantity",
                sa.Numeric(24, 4),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "reservation_status",
                sa.String(length=40),
                nullable=False,
                server_default="none",
            )
        )
        batch_op.add_column(
            sa.Column("reserved_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "reservation_released_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )
        batch_op.create_index(
            "ix_orders_reservation_status",
            ["reservation_status"],
        )


def downgrade() -> None:
    with op.batch_alter_table("orders") as batch_op:
        batch_op.drop_index("ix_orders_reservation_status")
        batch_op.drop_column("reservation_released_at")
        batch_op.drop_column("reserved_at")
        batch_op.drop_column("reservation_status")
        batch_op.drop_column("reserved_quantity")
        batch_op.drop_column("reserved_cash")
