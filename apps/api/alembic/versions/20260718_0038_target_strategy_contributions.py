"""增加多策略目标贡献证据

Revision ID: 20260718_0038
Revises: 20260718_0037
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0038"
down_revision: str | None = "20260718_0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "target_strategy_contributions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("target_portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("target_position_id", sa.String(length=36), nullable=False),
        sa.Column("strategy_id", sa.String(length=36), nullable=False),
        sa.Column("strategy_version_id", sa.String(length=36), nullable=False),
        sa.Column("strategy_run_id", sa.String(length=36), nullable=True),
        sa.Column("strategy_code", sa.String(length=80), nullable=False),
        sa.Column("strategy_version", sa.String(length=40), nullable=False),
        sa.Column("sleeve_weight", sa.Numeric(12, 8), nullable=False),
        sa.Column("instrument_weight", sa.Numeric(12, 8), nullable=False),
        sa.Column("contribution_weight", sa.Numeric(12, 8), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["strategy_id"],
            ["strategies.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["strategy_run_id"],
            ["strategy_runs.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["strategy_version_id"],
            ["strategy_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["target_portfolio_id"],
            ["target_portfolios.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_position_id"],
            ["target_positions.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "target_position_id",
            "strategy_version_id",
            name="uq_target_strategy_contributions_position_version",
        ),
    )
    for column in (
        "strategy_id",
        "strategy_run_id",
        "strategy_version_id",
        "target_portfolio_id",
        "target_position_id",
    ):
        op.create_index(
            f"ix_target_strategy_contributions_{column}",
            "target_strategy_contributions",
            [column],
        )


def downgrade() -> None:
    op.drop_table("target_strategy_contributions")
