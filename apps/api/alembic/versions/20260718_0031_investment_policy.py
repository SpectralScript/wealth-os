"""版本化投资政策与再平衡约束

Revision ID: 20260718_0031
Revises: 20260718_0030
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0031"
down_revision: str | None = "20260718_0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "investment_policies",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("allowed_markets", sa.JSON(), nullable=False),
        sa.Column("min_cash_weight", sa.Numeric(12, 8), nullable=False),
        sa.Column("max_cash_weight", sa.Numeric(12, 8), nullable=False),
        sa.Column("max_position_weight", sa.Numeric(12, 8), nullable=False),
        sa.Column("max_turnover", sa.Numeric(12, 8), nullable=False),
        sa.Column("min_trade_weight", sa.Numeric(12, 8), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "portfolio_id",
            "version",
            name="uq_investment_policies_portfolio_version",
        ),
    )
    for column in ("user_id", "portfolio_id", "status", "effective_from"):
        op.create_index(
            f"ix_investment_policies_{column}",
            "investment_policies",
            [column],
        )

    with op.batch_alter_table("target_portfolios") as batch_op:
        batch_op.add_column(
            sa.Column("investment_policy_id", sa.String(length=36), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_target_portfolios_investment_policy_id",
            "investment_policies",
            ["investment_policy_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index(
            "ix_target_portfolios_investment_policy_id",
            ["investment_policy_id"],
        )

    with op.batch_alter_table("rebalance_proposals") as batch_op:
        batch_op.add_column(
            sa.Column("investment_policy_id", sa.String(length=36), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_rebalance_proposals_investment_policy_id",
            "investment_policies",
            ["investment_policy_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index(
            "ix_rebalance_proposals_investment_policy_id",
            ["investment_policy_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("rebalance_proposals") as batch_op:
        batch_op.drop_index("ix_rebalance_proposals_investment_policy_id")
        batch_op.drop_constraint(
            "fk_rebalance_proposals_investment_policy_id",
            type_="foreignkey",
        )
        batch_op.drop_column("investment_policy_id")

    with op.batch_alter_table("target_portfolios") as batch_op:
        batch_op.drop_index("ix_target_portfolios_investment_policy_id")
        batch_op.drop_constraint(
            "fk_target_portfolios_investment_policy_id",
            type_="foreignkey",
        )
        batch_op.drop_column("investment_policy_id")

    for column in ("effective_from", "status", "portfolio_id", "user_id"):
        op.drop_index(
            f"ix_investment_policies_{column}",
            table_name="investment_policies",
        )
    op.drop_table("investment_policies")
