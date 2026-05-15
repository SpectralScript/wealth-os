"""回测存储模型

Revision ID: 20260515_0007
Revises: 20260515_0006
Create Date: 2026-05-15
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260515_0007"
down_revision: str | None = "20260515_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "backtest_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("strategy_version_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("universe", sa.JSON(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("initial_cash", sa.Numeric(24, 4), nullable=False),
        sa.Column("cash", sa.Numeric(24, 4), nullable=False),
        sa.Column("holdings", sa.JSON(), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("fee_model", sa.JSON(), nullable=False),
        sa.Column("slippage_model", sa.JSON(), nullable=False),
        sa.Column("rule_snapshot", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["strategy_version_id"], ["strategy_versions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_backtest_runs_end_date"), "backtest_runs", ["end_date"])
    op.create_index(op.f("ix_backtest_runs_market"), "backtest_runs", ["market"])
    op.create_index(op.f("ix_backtest_runs_start_date"), "backtest_runs", ["start_date"])
    op.create_index(op.f("ix_backtest_runs_status"), "backtest_runs", ["status"])
    op.create_index(
        op.f("ix_backtest_runs_strategy_version_id"),
        "backtest_runs",
        ["strategy_version_id"],
    )

    op.create_table(
        "backtest_equity_points",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("backtest_run_id", sa.String(length=36), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("cash", sa.Numeric(24, 4), nullable=False),
        sa.Column("market_value", sa.Numeric(24, 4), nullable=False),
        sa.Column("total_equity", sa.Numeric(24, 4), nullable=False),
        sa.Column("daily_return", sa.Numeric(18, 8), nullable=False),
        sa.Column("drawdown", sa.Numeric(18, 8), nullable=False),
        sa.Column("positions", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["backtest_run_id"], ["backtest_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "backtest_run_id",
            "trade_date",
            name="uq_backtest_equity_points_date",
        ),
    )
    op.create_index(
        op.f("ix_backtest_equity_points_backtest_run_id"),
        "backtest_equity_points",
        ["backtest_run_id"],
    )
    op.create_index(
        op.f("ix_backtest_equity_points_trade_date"),
        "backtest_equity_points",
        ["trade_date"],
    )

    op.create_table(
        "backtest_trades",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("backtest_run_id", sa.String(length=36), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("side", sa.String(length=20), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("price", sa.Numeric(18, 4), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("gross_amount", sa.Numeric(24, 4), nullable=False),
        sa.Column("fee", sa.Numeric(24, 4), nullable=False),
        sa.Column("slippage", sa.Numeric(24, 4), nullable=False),
        sa.Column("net_amount", sa.Numeric(24, 4), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("signal_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["backtest_run_id"], ["backtest_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["signal_id"], ["signals.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_backtest_trades_backtest_run_id"),
        "backtest_trades",
        ["backtest_run_id"],
    )
    op.create_index(op.f("ix_backtest_trades_market"), "backtest_trades", ["market"])
    op.create_index(op.f("ix_backtest_trades_side"), "backtest_trades", ["side"])
    op.create_index(op.f("ix_backtest_trades_signal_id"), "backtest_trades", ["signal_id"])
    op.create_index(op.f("ix_backtest_trades_symbol"), "backtest_trades", ["symbol"])
    op.create_index(op.f("ix_backtest_trades_trade_date"), "backtest_trades", ["trade_date"])

    op.create_table(
        "backtest_reports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("backtest_run_id", sa.String(length=36), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["backtest_run_id"], ["backtest_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_backtest_reports_backtest_run_id"),
        "backtest_reports",
        ["backtest_run_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_backtest_reports_backtest_run_id"), table_name="backtest_reports")
    op.drop_table("backtest_reports")
    op.drop_index(op.f("ix_backtest_trades_trade_date"), table_name="backtest_trades")
    op.drop_index(op.f("ix_backtest_trades_symbol"), table_name="backtest_trades")
    op.drop_index(op.f("ix_backtest_trades_signal_id"), table_name="backtest_trades")
    op.drop_index(op.f("ix_backtest_trades_side"), table_name="backtest_trades")
    op.drop_index(op.f("ix_backtest_trades_market"), table_name="backtest_trades")
    op.drop_index(op.f("ix_backtest_trades_backtest_run_id"), table_name="backtest_trades")
    op.drop_table("backtest_trades")
    op.drop_index(
        op.f("ix_backtest_equity_points_trade_date"),
        table_name="backtest_equity_points",
    )
    op.drop_index(
        op.f("ix_backtest_equity_points_backtest_run_id"),
        table_name="backtest_equity_points",
    )
    op.drop_table("backtest_equity_points")
    op.drop_index(op.f("ix_backtest_runs_strategy_version_id"), table_name="backtest_runs")
    op.drop_index(op.f("ix_backtest_runs_status"), table_name="backtest_runs")
    op.drop_index(op.f("ix_backtest_runs_start_date"), table_name="backtest_runs")
    op.drop_index(op.f("ix_backtest_runs_market"), table_name="backtest_runs")
    op.drop_index(op.f("ix_backtest_runs_end_date"), table_name="backtest_runs")
    op.drop_table("backtest_runs")
