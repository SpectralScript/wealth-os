"""版本化交易成本与再平衡成本证据

Revision ID: 20260718_0033
Revises: 20260718_0032
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0033"
down_revision: str | None = "20260718_0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("investment_policies") as batch_op:
        batch_op.add_column(
            sa.Column("transaction_costs", sa.JSON(), nullable=True)
        )
    policies = sa.table(
        "investment_policies",
        sa.column("id", sa.String()),
        sa.column("allowed_markets", sa.JSON()),
        sa.column("transaction_costs", sa.JSON()),
    )
    bind = op.get_bind()
    for row in bind.execute(
        sa.select(policies.c.id, policies.c.allowed_markets)
    ).mappings():
        zero_costs = [
            {
                "market": str(market).upper(),
                "commission_bps": "0",
                "min_commission": "0",
                "buy_tax_bps": "0",
                "sell_tax_bps": "0",
                "slippage_bps": "0",
            }
            for market in (row["allowed_markets"] or [])
        ]
        bind.execute(
            sa.update(policies)
            .where(policies.c.id == row["id"])
            .values(transaction_costs=zero_costs)
        )
    with op.batch_alter_table("investment_policies") as batch_op:
        batch_op.alter_column("transaction_costs", nullable=False)

    with op.batch_alter_table("rebalance_proposals") as batch_op:
        batch_op.add_column(
            sa.Column(
                "estimated_fee_amount",
                sa.Numeric(24, 4),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "estimated_slippage_amount",
                sa.Numeric(24, 4),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "estimated_net_cash_change",
                sa.Numeric(24, 4),
                nullable=False,
                server_default="0",
            )
        )

    with op.batch_alter_table("rebalance_legs") as batch_op:
        batch_op.add_column(
            sa.Column(
                "estimated_execution_price",
                sa.Numeric(18, 4),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "estimated_fee",
                sa.Numeric(24, 4),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "estimated_slippage",
                sa.Numeric(24, 4),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "estimated_net_cash_effect",
                sa.Numeric(24, 4),
                nullable=False,
                server_default="0",
            )
        )

    proposals = sa.table(
        "rebalance_proposals",
        sa.column("gross_buy_amount", sa.Numeric(24, 4)),
        sa.column("gross_sell_amount", sa.Numeric(24, 4)),
        sa.column("estimated_net_cash_change", sa.Numeric(24, 4)),
    )
    legs = sa.table(
        "rebalance_legs",
        sa.column("side", sa.String()),
        sa.column("reference_price", sa.Numeric(18, 4)),
        sa.column("estimated_amount", sa.Numeric(24, 4)),
        sa.column("estimated_execution_price", sa.Numeric(18, 4)),
        sa.column("estimated_net_cash_effect", sa.Numeric(24, 4)),
    )
    bind.execute(
        sa.update(proposals).values(
            estimated_net_cash_change=(
                proposals.c.gross_sell_amount - proposals.c.gross_buy_amount
            )
        )
    )
    bind.execute(
        sa.update(legs).values(
            estimated_execution_price=legs.c.reference_price,
            estimated_net_cash_effect=sa.case(
                (legs.c.side == "buy", -legs.c.estimated_amount),
                (legs.c.side == "sell", legs.c.estimated_amount),
                else_=sa.literal(0),
            ),
        )
    )


def downgrade() -> None:
    with op.batch_alter_table("rebalance_legs") as batch_op:
        batch_op.drop_column("estimated_net_cash_effect")
        batch_op.drop_column("estimated_slippage")
        batch_op.drop_column("estimated_fee")
        batch_op.drop_column("estimated_execution_price")

    with op.batch_alter_table("rebalance_proposals") as batch_op:
        batch_op.drop_column("estimated_net_cash_change")
        batch_op.drop_column("estimated_slippage_amount")
        batch_op.drop_column("estimated_fee_amount")

    with op.batch_alter_table("investment_policies") as batch_op:
        batch_op.drop_column("transaction_costs")
