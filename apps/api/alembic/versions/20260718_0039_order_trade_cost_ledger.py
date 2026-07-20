"""贯通订单计划与成交成本账本

Revision ID: 20260718_0039
Revises: 20260718_0038
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0039"
down_revision: str | None = "20260718_0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("order_plans") as batch_op:
        batch_op.add_column(
            sa.Column(
                "cost_model_version",
                sa.String(length=80),
                server_default="legacy-no-cost",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column("cost_profile", sa.JSON(), server_default="{}", nullable=False)
        )
        batch_op.add_column(
            sa.Column(
                "estimated_execution_price",
                sa.Numeric(18, 4),
                server_default="0",
                nullable=False,
            )
        )
        for column in (
            "estimated_gross_amount",
            "estimated_commission",
            "estimated_tax",
            "estimated_fee",
            "estimated_slippage",
            "estimated_net_cash_effect",
        ):
            batch_op.add_column(
                sa.Column(
                    column,
                    sa.Numeric(24, 4),
                    server_default="0",
                    nullable=False,
                )
            )

    op.execute(
        """
        UPDATE order_plans
        SET estimated_execution_price = COALESCE(limit_price, 0),
            estimated_gross_amount = estimated_amount,
            estimated_net_cash_effect = CASE
                WHEN side = 'buy' THEN -estimated_amount
                ELSE estimated_amount
            END
        """
    )

    with op.batch_alter_table("trades") as batch_op:
        batch_op.add_column(
            sa.Column(
                "reference_price",
                sa.Numeric(18, 4),
                server_default="0",
                nullable=False,
            )
        )
        for column in (
            "gross_amount",
            "commission",
            "tax",
            "slippage",
            "net_cash_effect",
        ):
            batch_op.add_column(
                sa.Column(
                    column,
                    sa.Numeric(24, 4),
                    server_default="0",
                    nullable=False,
                )
            )
        batch_op.add_column(
            sa.Column(
                "cost_model_version",
                sa.String(length=80),
                server_default="legacy-no-cost",
                nullable=False,
            )
        )

    op.execute(
        """
        UPDATE trades
        SET reference_price = price,
            gross_amount = amount,
            commission = fee,
            net_cash_effect = CASE
                WHEN side = 'buy' THEN -(amount + fee)
                ELSE amount - fee
            END
        """
    )


def downgrade() -> None:
    with op.batch_alter_table("trades") as batch_op:
        for column in (
            "cost_model_version",
            "net_cash_effect",
            "slippage",
            "tax",
            "commission",
            "gross_amount",
            "reference_price",
        ):
            batch_op.drop_column(column)

    with op.batch_alter_table("order_plans") as batch_op:
        for column in (
            "estimated_net_cash_effect",
            "estimated_slippage",
            "estimated_fee",
            "estimated_tax",
            "estimated_commission",
            "estimated_gross_amount",
            "estimated_execution_price",
            "cost_profile",
            "cost_model_version",
        ):
            batch_op.drop_column(column)
