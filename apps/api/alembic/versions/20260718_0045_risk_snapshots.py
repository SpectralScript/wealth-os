"""增加不可变协方差风险快照

Revision ID: 20260718_0045
Revises: 20260718_0044
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0045"
down_revision: str | None = "20260718_0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "risk_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("window_start", sa.Date(), nullable=False),
        sa.Column("window_end", sa.Date(), nullable=False),
        sa.Column("lookback_days", sa.Integer(), nullable=False),
        sa.Column("minimum_observations", sa.Integer(), nullable=False),
        sa.Column("observation_count", sa.Integer(), nullable=False),
        sa.Column("model_version", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("total_equity", sa.Numeric(24, 4), nullable=False),
        sa.Column("annualized_volatility", sa.Numeric(18, 10), nullable=False),
        sa.Column("daily_var_95", sa.Numeric(24, 4), nullable=False),
        sa.Column(
            "daily_expected_shortfall_95",
            sa.Numeric(24, 4),
            nullable=False,
        ),
        sa.Column("concentration_hhi", sa.Numeric(18, 10), nullable=False),
        sa.Column("holdings", sa.JSON(), nullable=False),
        sa.Column("contributions", sa.JSON(), nullable=False),
        sa.Column("covariance", sa.JSON(), nullable=False),
        sa.Column("correlation", sa.JSON(), nullable=False),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column("data_lineage", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(
            ["portfolio_id"],
            ["portfolios.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "portfolio_id",
            "as_of",
            "model_version",
            "input_hash",
            name="uq_risk_snapshots_portfolio_input",
        ),
    )
    for column in (
        "as_of",
        "input_hash",
        "model_version",
        "portfolio_id",
        "status",
        "user_id",
    ):
        op.create_index(
            f"ix_risk_snapshots_{column}",
            "risk_snapshots",
            [column],
        )


def downgrade() -> None:
    op.drop_table("risk_snapshots")
