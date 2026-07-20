"""增加不可变组合优化运行与人工决策证据

Revision ID: 20260719_0068
Revises: 20260719_0067
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0068"
down_revision: str | None = "20260719_0067"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "portfolio_optimization_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("source_target_portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("risk_snapshot_id", sa.String(length=36), nullable=False),
        sa.Column("investment_policy_id", sa.String(length=36), nullable=False),
        sa.Column("risk_budget_id", sa.String(length=36), nullable=False),
        sa.Column("adopted_target_portfolio_id", sa.String(length=36)),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("objective", sa.String(length=64), nullable=False),
        sa.Column("model_version", sa.String(length=100), nullable=False),
        sa.Column("solver", sa.String(length=40), nullable=False),
        sa.Column("solver_status", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("decision_status", sa.String(length=40), nullable=False),
        sa.Column("review_version", sa.Integer(), nullable=False),
        sa.Column("cash_target_weight", sa.Numeric(precision=12, scale=8), nullable=False),
        sa.Column("max_turnover", sa.Numeric(precision=12, scale=8), nullable=False),
        sa.Column("max_asset_weight", sa.Numeric(precision=12, scale=8), nullable=False),
        sa.Column("l2_gamma", sa.Numeric(precision=18, scale=8), nullable=False),
        sa.Column("account_ids", sa.JSON(), nullable=False),
        sa.Column("constraints", sa.JSON(), nullable=False),
        sa.Column("input_snapshot", sa.JSON(), nullable=False),
        sa.Column("candidate_weights", sa.JSON(), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("diagnostics", sa.JSON(), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("decision_reason", sa.Text()),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["adopted_target_portfolio_id"],
            ["target_portfolios.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["investment_policy_id"],
            ["investment_policies.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["portfolio_id"],
            ["portfolios.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["risk_budget_id"],
            ["risk_budgets.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["risk_snapshot_id"],
            ["risk_snapshots.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_target_portfolio_id"],
            ["target_portfolios.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_portfolio_optimization_runs_user_idempotency",
        ),
    )
    for column in (
        "user_id",
        "portfolio_id",
        "source_target_portfolio_id",
        "risk_snapshot_id",
        "investment_policy_id",
        "risk_budget_id",
        "adopted_target_portfolio_id",
        "as_of",
        "model_version",
        "status",
        "decision_status",
        "input_hash",
    ):
        op.create_index(
            op.f(f"ix_portfolio_optimization_runs_{column}"),
            "portfolio_optimization_runs",
            [column],
            unique=False,
        )


def downgrade() -> None:
    for column in reversed(
        (
            "user_id",
            "portfolio_id",
            "source_target_portfolio_id",
            "risk_snapshot_id",
            "investment_policy_id",
            "risk_budget_id",
            "adopted_target_portfolio_id",
            "as_of",
            "model_version",
            "status",
            "decision_status",
            "input_hash",
        )
    ):
        op.drop_index(
            op.f(f"ix_portfolio_optimization_runs_{column}"),
            table_name="portfolio_optimization_runs",
        )
    op.drop_table("portfolio_optimization_runs")
