"""目标组合与再平衡建议主链

Revision ID: 20260718_0030
Revises: 20260718_0029
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0030"
down_revision: str | None = "20260718_0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "target_portfolios",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("source_type", sa.String(length=80), nullable=False),
        sa.Column("source_id", sa.String(length=80), nullable=True),
        sa.Column("cash_target_weight", sa.Numeric(12, 8), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("input_snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "portfolio_id",
            "name",
            "version",
            name="uq_target_portfolios_name_version",
        ),
    )
    create_indexes(
        "target_portfolios",
        ("user_id", "portfolio_id", "as_of", "status", "source_type", "source_id"),
    )

    op.create_table(
        "target_positions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("target_portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("instrument_id", sa.String(length=36), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("target_weight", sa.Numeric(12, 8), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["instrument_id"], ["instruments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["target_portfolio_id"],
            ["target_portfolios.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "target_portfolio_id",
            "instrument_id",
            name="uq_target_positions_instrument",
        ),
    )
    create_indexes(
        "target_positions",
        ("target_portfolio_id", "instrument_id", "market", "symbol"),
    )

    op.create_table(
        "rebalance_proposals",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("target_portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("review_version", sa.Integer(), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("min_trade_weight", sa.Numeric(12, 8), nullable=False),
        sa.Column("total_equity", sa.Numeric(24, 4), nullable=False),
        sa.Column("available_cash", sa.Numeric(24, 4), nullable=False),
        sa.Column("gross_buy_amount", sa.Numeric(24, 4), nullable=False),
        sa.Column("gross_sell_amount", sa.Numeric(24, 4), nullable=False),
        sa.Column("estimated_turnover", sa.Numeric(12, 8), nullable=False),
        sa.Column("blocking_reason", sa.Text(), nullable=True),
        sa.Column("approval_note", sa.Text(), nullable=True),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("input_snapshot", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("converted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["target_portfolio_id"],
            ["target_portfolios.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "target_portfolio_id",
            "account_id",
            "input_hash",
            "generation",
            name="uq_rebalance_proposals_input",
        ),
    )
    create_indexes(
        "rebalance_proposals",
        (
            "user_id",
            "portfolio_id",
            "account_id",
            "target_portfolio_id",
            "as_of",
            "status",
            "input_hash",
            "expires_at",
        ),
    )

    op.create_table(
        "rebalance_legs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("proposal_id", sa.String(length=36), nullable=False),
        sa.Column("instrument_id", sa.String(length=36), nullable=False),
        sa.Column("order_plan_id", sa.String(length=36), nullable=True),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("side", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("current_quantity", sa.Numeric(24, 4), nullable=False),
        sa.Column("available_quantity", sa.Numeric(24, 4), nullable=False),
        sa.Column("suggested_quantity", sa.Numeric(24, 4), nullable=False),
        sa.Column("current_weight", sa.Numeric(12, 8), nullable=False),
        sa.Column("target_weight", sa.Numeric(12, 8), nullable=False),
        sa.Column("reference_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("current_value", sa.Numeric(24, 4), nullable=False),
        sa.Column("target_value", sa.Numeric(24, 4), nullable=False),
        sa.Column("delta_value", sa.Numeric(24, 4), nullable=False),
        sa.Column("estimated_amount", sa.Numeric(24, 4), nullable=False),
        sa.Column("lot_size", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["instrument_id"], ["instruments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["order_plan_id"], ["order_plans.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["proposal_id"],
            ["rebalance_proposals.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "proposal_id",
            "instrument_id",
            name="uq_rebalance_legs_instrument",
        ),
    )
    create_indexes(
        "rebalance_legs",
        (
            "proposal_id",
            "instrument_id",
            "order_plan_id",
            "market",
            "symbol",
            "side",
            "status",
        ),
    )


def create_indexes(table_name: str, columns: tuple[str, ...]) -> None:
    for column in columns:
        op.create_index(
            f"ix_{table_name}_{column}",
            table_name,
            [column],
        )


def downgrade() -> None:
    for table_name, columns in (
        (
            "rebalance_legs",
            (
                "proposal_id",
                "instrument_id",
                "order_plan_id",
                "market",
                "symbol",
                "side",
                "status",
            ),
        ),
        (
            "rebalance_proposals",
            (
                "user_id",
                "portfolio_id",
                "account_id",
                "target_portfolio_id",
                "as_of",
                "status",
                "input_hash",
                "expires_at",
            ),
        ),
        (
            "target_positions",
            ("target_portfolio_id", "instrument_id", "market", "symbol"),
        ),
        (
            "target_portfolios",
            ("user_id", "portfolio_id", "as_of", "status", "source_type", "source_id"),
        ),
    ):
        for column in columns:
            op.drop_index(f"ix_{table_name}_{column}", table_name=table_name)
        op.drop_table(table_name)
