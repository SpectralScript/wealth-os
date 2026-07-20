"""增加协方差与流动性风险门禁

Revision ID: 20260718_0048
Revises: 20260718_0047
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0048"
down_revision: str | None = "20260718_0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("risk_budgets") as batch_op:
        batch_op.add_column(
            sa.Column(
                "enforce_covariance_risk",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(
            sa.Column(
                "max_annualized_volatility",
                sa.Numeric(12, 8),
                nullable=False,
                server_default="0.30000000",
            )
        )
        batch_op.add_column(
            sa.Column(
                "max_daily_var_ratio",
                sa.Numeric(12, 8),
                nullable=False,
                server_default="0.03000000",
            )
        )
        batch_op.add_column(
            sa.Column(
                "max_concentration_hhi",
                sa.Numeric(12, 8),
                nullable=False,
                server_default="0.30000000",
            )
        )
        batch_op.add_column(
            sa.Column(
                "enforce_liquidity",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(
            sa.Column(
                "liquidity_lookback_days",
                sa.Integer(),
                nullable=False,
                server_default="20",
            )
        )
        batch_op.add_column(
            sa.Column(
                "max_daily_participation",
                sa.Numeric(12, 8),
                nullable=False,
                server_default="0.10000000",
            )
        )
        batch_op.add_column(
            sa.Column(
                "max_position_exit_days",
                sa.Numeric(12, 4),
                nullable=False,
                server_default="5.0000",
            )
        )
    with op.batch_alter_table("risk_snapshots") as batch_op:
        batch_op.add_column(
            sa.Column("target_portfolio_id", sa.String(length=36), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_risk_snapshots_target_portfolio_id",
            "target_portfolios",
            ["target_portfolio_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_risk_snapshots_target_portfolio_id",
            ["target_portfolio_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("risk_snapshots") as batch_op:
        batch_op.drop_index("ix_risk_snapshots_target_portfolio_id")
        batch_op.drop_constraint(
            "fk_risk_snapshots_target_portfolio_id",
            type_="foreignkey",
        )
        batch_op.drop_column("target_portfolio_id")
    with op.batch_alter_table("risk_budgets") as batch_op:
        batch_op.drop_column("max_position_exit_days")
        batch_op.drop_column("max_daily_participation")
        batch_op.drop_column("liquidity_lookback_days")
        batch_op.drop_column("enforce_liquidity")
        batch_op.drop_column("max_concentration_hhi")
        batch_op.drop_column("max_daily_var_ratio")
        batch_op.drop_column("max_annualized_volatility")
        batch_op.drop_column("enforce_covariance_risk")
