"""增加每日组合账本快照

Revision ID: 20260718_0052
Revises: 20260718_0051
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0052"
down_revision: str | None = "20260718_0051"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "portfolio_ledger_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("snapshot_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("model_version", sa.String(length=80), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("base_currency", sa.String(length=8), nullable=False),
        sa.Column("account_count", sa.Integer(), nullable=False),
        sa.Column("position_count", sa.Integer(), nullable=False),
        sa.Column("lot_count", sa.Integer(), nullable=False),
        sa.Column("data_lineage", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["portfolio_id"],
            ["portfolios.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "portfolio_id",
            "snapshot_date",
            "generation",
            name="uq_portfolio_ledger_snapshots_generation",
        ),
        sa.UniqueConstraint(
            "portfolio_id",
            "snapshot_date",
            "input_hash",
            name="uq_portfolio_ledger_snapshots_input",
        ),
    )
    op.create_index(
        "ix_portfolio_ledger_snapshots_portfolio_id",
        "portfolio_ledger_snapshots",
        ["portfolio_id"],
    )
    op.create_index(
        "ix_portfolio_ledger_snapshots_snapshot_date",
        "portfolio_ledger_snapshots",
        ["snapshot_date"],
    )
    op.create_index(
        "ix_portfolio_ledger_snapshots_status",
        "portfolio_ledger_snapshots",
        ["status"],
    )
    op.create_index(
        "ix_portfolio_ledger_snapshots_input_hash",
        "portfolio_ledger_snapshots",
        ["input_hash"],
    )
    op.create_index(
        "ix_portfolio_ledger_snapshots_latest",
        "portfolio_ledger_snapshots",
        ["portfolio_id", "snapshot_date", "generation"],
    )

    op.create_table(
        "account_ledger_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("ledger_snapshot_id", sa.String(length=36), nullable=False),
        sa.Column("source_account_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("account_type", sa.String(length=40), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("cash_balance", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("available_cash", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["ledger_snapshot_id"],
            ["portfolio_ledger_snapshots.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "ledger_snapshot_id",
            "source_account_id",
            name="uq_account_ledger_snapshots_source",
        ),
    )
    op.create_index(
        "ix_account_ledger_snapshots_ledger_snapshot_id",
        "account_ledger_snapshots",
        ["ledger_snapshot_id"],
    )
    op.create_index(
        "ix_account_ledger_snapshots_source_account_id",
        "account_ledger_snapshots",
        ["source_account_id"],
    )

    op.create_table(
        "position_ledger_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("ledger_snapshot_id", sa.String(length=36), nullable=False),
        sa.Column("account_snapshot_id", sa.String(length=36), nullable=False),
        sa.Column("source_position_id", sa.String(length=36), nullable=False),
        sa.Column("source_account_id", sa.String(length=36), nullable=False),
        sa.Column("instrument_id", sa.String(length=36), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("available_quantity", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("average_cost", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("last_price", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("market_value", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("industry", sa.String(length=120), nullable=True),
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_snapshot_id"],
            ["account_ledger_snapshots.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["instrument_id"],
            ["instruments.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ledger_snapshot_id"],
            ["portfolio_ledger_snapshots.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "ledger_snapshot_id",
            "source_position_id",
            name="uq_position_ledger_snapshots_source",
        ),
    )
    for column in (
        "ledger_snapshot_id",
        "account_snapshot_id",
        "source_position_id",
        "source_account_id",
        "instrument_id",
        "market",
        "symbol",
    ):
        op.create_index(
            f"ix_position_ledger_snapshots_{column}",
            "position_ledger_snapshots",
            [column],
        )

    op.create_table(
        "position_lot_ledger_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("ledger_snapshot_id", sa.String(length=36), nullable=False),
        sa.Column("account_snapshot_id", sa.String(length=36), nullable=False),
        sa.Column("source_position_lot_id", sa.String(length=36), nullable=False),
        sa.Column("source_account_id", sa.String(length=36), nullable=False),
        sa.Column("instrument_id", sa.String(length=36), nullable=False),
        sa.Column("opened_by_trade_id", sa.String(length=36), nullable=True),
        sa.Column("source_type", sa.String(length=80), nullable=False),
        sa.Column("source_id", sa.String(length=80), nullable=True),
        sa.Column("strategy_id", sa.String(length=36), nullable=True),
        sa.Column("strategy_version_id", sa.String(length=36), nullable=True),
        sa.Column("strategy_run_id", sa.String(length=36), nullable=True),
        sa.Column("strategy_code", sa.String(length=80), nullable=True),
        sa.Column("strategy_version", sa.String(length=40), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("original_quantity", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("remaining_quantity", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=24, scale=8), nullable=False),
        sa.Column(
            "original_cost_basis",
            sa.Numeric(precision=24, scale=4),
            nullable=False,
        ),
        sa.Column(
            "remaining_cost_basis",
            sa.Numeric(precision=24, scale=4),
            nullable=False,
        ),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "original_quantity > 0",
            name="ck_position_lot_ledger_snapshots_original_quantity",
        ),
        sa.CheckConstraint(
            "remaining_quantity >= 0 AND remaining_quantity <= original_quantity",
            name="ck_position_lot_ledger_snapshots_remaining_quantity",
        ),
        sa.ForeignKeyConstraint(
            ["account_snapshot_id"],
            ["account_ledger_snapshots.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["instrument_id"],
            ["instruments.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ledger_snapshot_id"],
            ["portfolio_ledger_snapshots.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "ledger_snapshot_id",
            "source_position_lot_id",
            name="uq_position_lot_ledger_snapshots_source",
        ),
    )
    for column in (
        "ledger_snapshot_id",
        "account_snapshot_id",
        "source_position_lot_id",
        "source_account_id",
        "instrument_id",
        "opened_by_trade_id",
        "source_type",
        "source_id",
        "strategy_id",
        "strategy_version_id",
        "strategy_run_id",
        "opened_at",
        "status",
    ):
        op.create_index(
            f"ix_position_lot_ledger_snapshots_{column}",
            "position_lot_ledger_snapshots",
            [column],
        )


def downgrade() -> None:
    op.drop_table("position_lot_ledger_snapshots")
    op.drop_table("position_ledger_snapshots")
    op.drop_table("account_ledger_snapshots")
    op.drop_table("portfolio_ledger_snapshots")
