"""版本化风险预算与再平衡压力证据

Revision ID: 20260718_0035
Revises: 20260718_0034
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0035"
down_revision: str | None = "20260718_0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "risk_budgets",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column(
            "max_portfolio_stress_loss",
            sa.Numeric(12, 8),
            nullable=False,
        ),
        sa.Column(
            "max_position_stress_contribution",
            sa.Numeric(12, 8),
            nullable=False,
        ),
        sa.Column("market_shocks", sa.JSON(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "portfolio_id",
            "version",
            name="uq_risk_budgets_portfolio_version",
        ),
    )
    for column in ("user_id", "portfolio_id", "status", "effective_from"):
        op.create_index(
            f"ix_risk_budgets_{column}",
            "risk_budgets",
            [column],
        )

    with op.batch_alter_table("target_portfolios") as batch_op:
        batch_op.add_column(
            sa.Column("risk_budget_id", sa.String(length=36), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_target_portfolios_risk_budget_id",
            "risk_budgets",
            ["risk_budget_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index(
            "ix_target_portfolios_risk_budget_id",
            ["risk_budget_id"],
        )

    with op.batch_alter_table("rebalance_proposals") as batch_op:
        batch_op.add_column(
            sa.Column("risk_budget_id", sa.String(length=36), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_rebalance_proposals_risk_budget_id",
            "risk_budgets",
            ["risk_budget_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index(
            "ix_rebalance_proposals_risk_budget_id",
            ["risk_budget_id"],
        )
        for column in (
            "current_stress_loss",
            "target_stress_loss",
            "max_position_stress_contribution",
        ):
            batch_op.add_column(
                sa.Column(
                    column,
                    sa.Numeric(12, 8),
                    nullable=False,
                    server_default="0",
                )
            )


def downgrade() -> None:
    with op.batch_alter_table("rebalance_proposals") as batch_op:
        for column in (
            "max_position_stress_contribution",
            "target_stress_loss",
            "current_stress_loss",
        ):
            batch_op.drop_column(column)
        batch_op.drop_index("ix_rebalance_proposals_risk_budget_id")
        batch_op.drop_constraint(
            "fk_rebalance_proposals_risk_budget_id",
            type_="foreignkey",
        )
        batch_op.drop_column("risk_budget_id")

    with op.batch_alter_table("target_portfolios") as batch_op:
        batch_op.drop_index("ix_target_portfolios_risk_budget_id")
        batch_op.drop_constraint(
            "fk_target_portfolios_risk_budget_id",
            type_="foreignkey",
        )
        batch_op.drop_column("risk_budget_id")

    for column in ("effective_from", "status", "portfolio_id", "user_id"):
        op.drop_index(f"ix_risk_budgets_{column}", table_name="risk_budgets")
    op.drop_table("risk_budgets")
