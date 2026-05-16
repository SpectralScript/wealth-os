"""订单草稿和模拟交易存储模型

Revision ID: 20260517_0009
Revises: 20260515_0008
Create Date: 2026-05-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260517_0009"
down_revision: str | None = "20260515_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "order_plans",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("source_type", sa.String(length=80), nullable=False),
        sa.Column("source_id", sa.String(length=80), nullable=True),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("side", sa.String(length=20), nullable=False),
        sa.Column("order_type", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Numeric(24, 4), nullable=False),
        sa.Column("limit_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("estimated_amount", sa.Numeric(24, 4), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("risk_status", sa.String(length=20), nullable=False),
        sa.Column("risk_result_id", sa.String(length=36), nullable=True),
        sa.Column("warn_reason", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["risk_result_id"], ["risk_check_results.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_order_plans_market"), "order_plans", ["market"])
    op.create_index(op.f("ix_order_plans_order_type"), "order_plans", ["order_type"])
    op.create_index(op.f("ix_order_plans_portfolio_id"), "order_plans", ["portfolio_id"])
    op.create_index(op.f("ix_order_plans_risk_status"), "order_plans", ["risk_status"])
    op.create_index(op.f("ix_order_plans_side"), "order_plans", ["side"])
    op.create_index(op.f("ix_order_plans_source_id"), "order_plans", ["source_id"])
    op.create_index(op.f("ix_order_plans_source_type"), "order_plans", ["source_type"])
    op.create_index(op.f("ix_order_plans_status"), "order_plans", ["status"])
    op.create_index(op.f("ix_order_plans_symbol"), "order_plans", ["symbol"])
    op.create_index(op.f("ix_order_plans_user_id"), "order_plans", ["user_id"])

    op.create_table(
        "orders",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("order_plan_id", sa.String(length=36), nullable=False),
        sa.Column("broker_type", sa.String(length=40), nullable=False),
        sa.Column("client_order_id", sa.String(length=120), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("side", sa.String(length=20), nullable=False),
        sa.Column("order_type", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Numeric(24, 4), nullable=False),
        sa.Column("limit_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("filled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.ForeignKeyConstraint(["order_plan_id"], ["order_plans.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "client_order_id", name="uq_orders_user_client_order"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_orders_user_idempotency_key"),
    )
    op.create_index(op.f("ix_orders_account_id"), "orders", ["account_id"])
    op.create_index(op.f("ix_orders_broker_type"), "orders", ["broker_type"])
    op.create_index(op.f("ix_orders_market"), "orders", ["market"])
    op.create_index(op.f("ix_orders_order_plan_id"), "orders", ["order_plan_id"])
    op.create_index(op.f("ix_orders_order_type"), "orders", ["order_type"])
    op.create_index(op.f("ix_orders_portfolio_id"), "orders", ["portfolio_id"])
    op.create_index(op.f("ix_orders_side"), "orders", ["side"])
    op.create_index(op.f("ix_orders_status"), "orders", ["status"])
    op.create_index(op.f("ix_orders_symbol"), "orders", ["symbol"])
    op.create_index(op.f("ix_orders_user_id"), "orders", ["user_id"])

    op.create_table(
        "trades",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("order_id", sa.String(length=36), nullable=False),
        sa.Column("broker_type", sa.String(length=40), nullable=False),
        sa.Column("execution_id", sa.String(length=120), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("side", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Numeric(24, 4), nullable=False),
        sa.Column("price", sa.Numeric(18, 4), nullable=False),
        sa.Column("amount", sa.Numeric(24, 4), nullable=False),
        sa.Column("fee", sa.Numeric(24, 4), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("traded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("broker_type", "execution_id", name="uq_trades_broker_execution"),
    )
    op.create_index(op.f("ix_trades_account_id"), "trades", ["account_id"])
    op.create_index(op.f("ix_trades_broker_type"), "trades", ["broker_type"])
    op.create_index(op.f("ix_trades_market"), "trades", ["market"])
    op.create_index(op.f("ix_trades_order_id"), "trades", ["order_id"])
    op.create_index(op.f("ix_trades_portfolio_id"), "trades", ["portfolio_id"])
    op.create_index(op.f("ix_trades_side"), "trades", ["side"])
    op.create_index(op.f("ix_trades_symbol"), "trades", ["symbol"])
    op.create_index(op.f("ix_trades_traded_at"), "trades", ["traded_at"])
    op.create_index(op.f("ix_trades_user_id"), "trades", ["user_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_trades_user_id"), table_name="trades")
    op.drop_index(op.f("ix_trades_traded_at"), table_name="trades")
    op.drop_index(op.f("ix_trades_symbol"), table_name="trades")
    op.drop_index(op.f("ix_trades_side"), table_name="trades")
    op.drop_index(op.f("ix_trades_portfolio_id"), table_name="trades")
    op.drop_index(op.f("ix_trades_order_id"), table_name="trades")
    op.drop_index(op.f("ix_trades_market"), table_name="trades")
    op.drop_index(op.f("ix_trades_broker_type"), table_name="trades")
    op.drop_index(op.f("ix_trades_account_id"), table_name="trades")
    op.drop_table("trades")
    op.drop_index(op.f("ix_orders_user_id"), table_name="orders")
    op.drop_index(op.f("ix_orders_symbol"), table_name="orders")
    op.drop_index(op.f("ix_orders_status"), table_name="orders")
    op.drop_index(op.f("ix_orders_side"), table_name="orders")
    op.drop_index(op.f("ix_orders_portfolio_id"), table_name="orders")
    op.drop_index(op.f("ix_orders_order_type"), table_name="orders")
    op.drop_index(op.f("ix_orders_order_plan_id"), table_name="orders")
    op.drop_index(op.f("ix_orders_market"), table_name="orders")
    op.drop_index(op.f("ix_orders_broker_type"), table_name="orders")
    op.drop_index(op.f("ix_orders_account_id"), table_name="orders")
    op.drop_table("orders")
    op.drop_index(op.f("ix_order_plans_user_id"), table_name="order_plans")
    op.drop_index(op.f("ix_order_plans_symbol"), table_name="order_plans")
    op.drop_index(op.f("ix_order_plans_status"), table_name="order_plans")
    op.drop_index(op.f("ix_order_plans_source_type"), table_name="order_plans")
    op.drop_index(op.f("ix_order_plans_source_id"), table_name="order_plans")
    op.drop_index(op.f("ix_order_plans_side"), table_name="order_plans")
    op.drop_index(op.f("ix_order_plans_risk_status"), table_name="order_plans")
    op.drop_index(op.f("ix_order_plans_portfolio_id"), table_name="order_plans")
    op.drop_index(op.f("ix_order_plans_order_type"), table_name="order_plans")
    op.drop_index(op.f("ix_order_plans_market"), table_name="order_plans")
    op.drop_table("order_plans")
