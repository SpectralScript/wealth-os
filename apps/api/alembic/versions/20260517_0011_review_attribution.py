"""复盘和收益归因存储模型

Revision ID: 20260517_0011
Revises: 20260517_0009
Create Date: 2026-05-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260517_0011"
down_revision: str | None = "20260517_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "daily_reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("review_date", sa.Date(), nullable=False),
        sa.Column("market_summary", sa.Text(), nullable=True),
        sa.Column("discipline_score", sa.Integer(), nullable=True),
        sa.Column("mood_score", sa.Integer(), nullable=True),
        sa.Column("key_decisions", sa.JSON(), nullable=False),
        sa.Column("action_items", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "portfolio_id",
            "review_date",
            name="uq_daily_reviews_user_portfolio_date",
        ),
    )
    op.create_index(op.f("ix_daily_reviews_portfolio_id"), "daily_reviews", ["portfolio_id"])
    op.create_index(op.f("ix_daily_reviews_review_date"), "daily_reviews", ["review_date"])
    op.create_index(op.f("ix_daily_reviews_user_id"), "daily_reviews", ["user_id"])

    op.create_table(
        "weekly_reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("week_end", sa.Date(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("wins", sa.JSON(), nullable=False),
        sa.Column("issues", sa.JSON(), nullable=False),
        sa.Column("action_items", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "portfolio_id",
            "week_start",
            name="uq_weekly_reviews_user_portfolio_week",
        ),
    )
    op.create_index(op.f("ix_weekly_reviews_portfolio_id"), "weekly_reviews", ["portfolio_id"])
    op.create_index(op.f("ix_weekly_reviews_user_id"), "weekly_reviews", ["user_id"])
    op.create_index(op.f("ix_weekly_reviews_week_start"), "weekly_reviews", ["week_start"])

    op.create_table(
        "drawdown_reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("started_on", sa.Date(), nullable=False),
        sa.Column("ended_on", sa.Date(), nullable=True),
        sa.Column("peak_equity", sa.Numeric(24, 4), nullable=False),
        sa.Column("trough_equity", sa.Numeric(24, 4), nullable=False),
        sa.Column("drawdown_rate", sa.Numeric(18, 8), nullable=False),
        sa.Column("root_causes", sa.JSON(), nullable=False),
        sa.Column("lessons", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "portfolio_id",
            "started_on",
            name="uq_drawdown_reviews_portfolio_started_on",
        ),
    )
    op.create_index(op.f("ix_drawdown_reviews_ended_on"), "drawdown_reviews", ["ended_on"])
    op.create_index(op.f("ix_drawdown_reviews_portfolio_id"), "drawdown_reviews", ["portfolio_id"])
    op.create_index(op.f("ix_drawdown_reviews_started_on"), "drawdown_reviews", ["started_on"])
    op.create_index(op.f("ix_drawdown_reviews_status"), "drawdown_reviews", ["status"])
    op.create_index(op.f("ix_drawdown_reviews_user_id"), "drawdown_reviews", ["user_id"])

    op.create_table(
        "monthly_reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("performance_summary", sa.JSON(), nullable=False),
        sa.Column("attribution_summary", sa.JSON(), nullable=False),
        sa.Column("mistake_summary", sa.JSON(), nullable=False),
        sa.Column("action_items", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "portfolio_id",
            "year",
            "month",
            name="uq_monthly_reviews_user_portfolio_month",
        ),
    )
    op.create_index(op.f("ix_monthly_reviews_month"), "monthly_reviews", ["month"])
    op.create_index(op.f("ix_monthly_reviews_portfolio_id"), "monthly_reviews", ["portfolio_id"])
    op.create_index(op.f("ix_monthly_reviews_user_id"), "monthly_reviews", ["user_id"])
    op.create_index(op.f("ix_monthly_reviews_year"), "monthly_reviews", ["year"])

    op.create_table(
        "performance_daily",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("performance_date", sa.Date(), nullable=False),
        sa.Column("attribution_type", sa.String(length=80), nullable=False),
        sa.Column("beginning_equity", sa.Numeric(24, 4), nullable=False),
        sa.Column("ending_equity", sa.Numeric(24, 4), nullable=False),
        sa.Column("cash_flow", sa.Numeric(24, 4), nullable=False),
        sa.Column("realized_pnl", sa.Numeric(24, 4), nullable=False),
        sa.Column("unrealized_pnl", sa.Numeric(24, 4), nullable=False),
        sa.Column("fee", sa.Numeric(24, 4), nullable=False),
        sa.Column("return_rate", sa.Numeric(18, 8), nullable=False),
        sa.Column("attribution", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "portfolio_id",
            "performance_date",
            "attribution_type",
            name="uq_performance_daily_portfolio_date_type",
        ),
    )
    op.create_index(
        op.f("ix_performance_daily_attribution_type"),
        "performance_daily",
        ["attribution_type"],
    )
    op.create_index(
        op.f("ix_performance_daily_performance_date"),
        "performance_daily",
        ["performance_date"],
    )
    op.create_index(
        op.f("ix_performance_daily_portfolio_id"),
        "performance_daily",
        ["portfolio_id"],
    )

    op.create_table(
        "trade_reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("trade_id", sa.String(length=36), nullable=False),
        sa.Column("review_date", sa.Date(), nullable=False),
        sa.Column("thesis", sa.Text(), nullable=True),
        sa.Column("execution_notes", sa.Text(), nullable=True),
        sa.Column("outcome", sa.String(length=80), nullable=False),
        sa.Column("lessons", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["trade_id"], ["trades.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("trade_id", name="uq_trade_reviews_trade_id"),
    )
    op.create_index(op.f("ix_trade_reviews_outcome"), "trade_reviews", ["outcome"])
    op.create_index(op.f("ix_trade_reviews_portfolio_id"), "trade_reviews", ["portfolio_id"])
    op.create_index(op.f("ix_trade_reviews_review_date"), "trade_reviews", ["review_date"])
    op.create_index(op.f("ix_trade_reviews_trade_id"), "trade_reviews", ["trade_id"])
    op.create_index(op.f("ix_trade_reviews_user_id"), "trade_reviews", ["user_id"])

    op.create_table(
        "mistake_reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("trade_review_id", sa.String(length=36), nullable=True),
        sa.Column("mistake_type", sa.String(length=80), nullable=False),
        sa.Column("severity", sa.String(length=40), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("root_cause", sa.Text(), nullable=True),
        sa.Column("prevention", sa.Text(), nullable=True),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["trade_review_id"], ["trade_reviews.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_mistake_reviews_mistake_type"), "mistake_reviews", ["mistake_type"])
    op.create_index(op.f("ix_mistake_reviews_occurred_on"), "mistake_reviews", ["occurred_on"])
    op.create_index(op.f("ix_mistake_reviews_portfolio_id"), "mistake_reviews", ["portfolio_id"])
    op.create_index(op.f("ix_mistake_reviews_severity"), "mistake_reviews", ["severity"])
    op.create_index(
        op.f("ix_mistake_reviews_trade_review_id"),
        "mistake_reviews",
        ["trade_review_id"],
    )
    op.create_index(op.f("ix_mistake_reviews_user_id"), "mistake_reviews", ["user_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_mistake_reviews_user_id"), table_name="mistake_reviews")
    op.drop_index(op.f("ix_mistake_reviews_trade_review_id"), table_name="mistake_reviews")
    op.drop_index(op.f("ix_mistake_reviews_severity"), table_name="mistake_reviews")
    op.drop_index(op.f("ix_mistake_reviews_portfolio_id"), table_name="mistake_reviews")
    op.drop_index(op.f("ix_mistake_reviews_occurred_on"), table_name="mistake_reviews")
    op.drop_index(op.f("ix_mistake_reviews_mistake_type"), table_name="mistake_reviews")
    op.drop_table("mistake_reviews")
    op.drop_index(op.f("ix_trade_reviews_user_id"), table_name="trade_reviews")
    op.drop_index(op.f("ix_trade_reviews_trade_id"), table_name="trade_reviews")
    op.drop_index(op.f("ix_trade_reviews_review_date"), table_name="trade_reviews")
    op.drop_index(op.f("ix_trade_reviews_portfolio_id"), table_name="trade_reviews")
    op.drop_index(op.f("ix_trade_reviews_outcome"), table_name="trade_reviews")
    op.drop_table("trade_reviews")
    op.drop_index(op.f("ix_performance_daily_portfolio_id"), table_name="performance_daily")
    op.drop_index(op.f("ix_performance_daily_performance_date"), table_name="performance_daily")
    op.drop_index(op.f("ix_performance_daily_attribution_type"), table_name="performance_daily")
    op.drop_table("performance_daily")
    op.drop_index(op.f("ix_monthly_reviews_year"), table_name="monthly_reviews")
    op.drop_index(op.f("ix_monthly_reviews_user_id"), table_name="monthly_reviews")
    op.drop_index(op.f("ix_monthly_reviews_portfolio_id"), table_name="monthly_reviews")
    op.drop_index(op.f("ix_monthly_reviews_month"), table_name="monthly_reviews")
    op.drop_table("monthly_reviews")
    op.drop_index(op.f("ix_drawdown_reviews_user_id"), table_name="drawdown_reviews")
    op.drop_index(op.f("ix_drawdown_reviews_status"), table_name="drawdown_reviews")
    op.drop_index(op.f("ix_drawdown_reviews_started_on"), table_name="drawdown_reviews")
    op.drop_index(op.f("ix_drawdown_reviews_portfolio_id"), table_name="drawdown_reviews")
    op.drop_index(op.f("ix_drawdown_reviews_ended_on"), table_name="drawdown_reviews")
    op.drop_table("drawdown_reviews")
    op.drop_index(op.f("ix_weekly_reviews_week_start"), table_name="weekly_reviews")
    op.drop_index(op.f("ix_weekly_reviews_user_id"), table_name="weekly_reviews")
    op.drop_index(op.f("ix_weekly_reviews_portfolio_id"), table_name="weekly_reviews")
    op.drop_table("weekly_reviews")
    op.drop_index(op.f("ix_daily_reviews_user_id"), table_name="daily_reviews")
    op.drop_index(op.f("ix_daily_reviews_review_date"), table_name="daily_reviews")
    op.drop_index(op.f("ix_daily_reviews_portfolio_id"), table_name="daily_reviews")
    op.drop_table("daily_reviews")
