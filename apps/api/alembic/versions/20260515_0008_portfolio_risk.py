"""组合和风控存储模型

Revision ID: 20260515_0008
Revises: 20260515_0007
Create Date: 2026-05-15
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260515_0008"
down_revision: str | None = "20260515_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "portfolios",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("base_currency", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "name", name="uq_portfolios_user_name"),
    )
    op.create_index(op.f("ix_portfolios_status"), "portfolios", ["status"])
    op.create_index(op.f("ix_portfolios_user_id"), "portfolios", ["user_id"])

    op.create_table(
        "accounts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("account_type", sa.String(length=40), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("cash_balance", sa.Numeric(24, 4), nullable=False),
        sa.Column("available_cash", sa.Numeric(24, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("portfolio_id", "name", name="uq_accounts_portfolio_name"),
    )
    op.create_index(op.f("ix_accounts_account_type"), "accounts", ["account_type"])
    op.create_index(op.f("ix_accounts_portfolio_id"), "accounts", ["portfolio_id"])

    op.create_table(
        "risk_rules",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("rule_code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("severity", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "portfolio_id",
            "rule_code",
            "effective_from",
            name="uq_risk_rules_portfolio_version",
        ),
    )
    op.create_index(op.f("ix_risk_rules_effective_from"), "risk_rules", ["effective_from"])
    op.create_index(op.f("ix_risk_rules_effective_to"), "risk_rules", ["effective_to"])
    op.create_index(op.f("ix_risk_rules_portfolio_id"), "risk_rules", ["portfolio_id"])
    op.create_index(op.f("ix_risk_rules_rule_code"), "risk_rules", ["rule_code"])
    op.create_index(op.f("ix_risk_rules_severity"), "risk_rules", ["severity"])
    op.create_index(op.f("ix_risk_rules_status"), "risk_rules", ["status"])

    op.create_table(
        "positions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("quantity", sa.Numeric(24, 4), nullable=False),
        sa.Column("available_quantity", sa.Numeric(24, 4), nullable=False),
        sa.Column("average_cost", sa.Numeric(18, 4), nullable=False),
        sa.Column("last_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("market_value", sa.Numeric(24, 4), nullable=False),
        sa.Column("industry", sa.String(length=120), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "account_id",
            "market",
            "symbol",
            name="uq_positions_account_identity",
        ),
    )
    op.create_index(op.f("ix_positions_account_id"), "positions", ["account_id"])
    op.create_index(op.f("ix_positions_market"), "positions", ["market"])
    op.create_index(op.f("ix_positions_portfolio_id"), "positions", ["portfolio_id"])
    op.create_index(op.f("ix_positions_symbol"), "positions", ["symbol"])

    op.create_table(
        "cash_movements",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("movement_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(24, 4), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("movement_type", sa.String(length=40), nullable=False),
        sa.Column("reference_type", sa.String(length=80), nullable=True),
        sa.Column("reference_id", sa.String(length=80), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_cash_movements_account_id"), "cash_movements", ["account_id"])
    op.create_index(op.f("ix_cash_movements_movement_date"), "cash_movements", ["movement_date"])
    op.create_index(op.f("ix_cash_movements_movement_type"), "cash_movements", ["movement_type"])

    op.create_table(
        "risk_check_results",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("risk_rule_id", sa.String(length=36), nullable=True),
        sa.Column("check_type", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("severity", sa.String(length=40), nullable=False),
        sa.Column("subject_type", sa.String(length=80), nullable=False),
        sa.Column("subject_id", sa.String(length=80), nullable=True),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["risk_rule_id"], ["risk_rules.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_risk_check_results_check_type"),
        "risk_check_results",
        ["check_type"],
    )
    op.create_index(
        op.f("ix_risk_check_results_portfolio_id"),
        "risk_check_results",
        ["portfolio_id"],
    )
    op.create_index(
        op.f("ix_risk_check_results_risk_rule_id"),
        "risk_check_results",
        ["risk_rule_id"],
    )
    op.create_index(
        op.f("ix_risk_check_results_severity"),
        "risk_check_results",
        ["severity"],
    )
    op.create_index(op.f("ix_risk_check_results_status"), "risk_check_results", ["status"])
    op.create_index(
        op.f("ix_risk_check_results_subject_id"),
        "risk_check_results",
        ["subject_id"],
    )
    op.create_index(
        op.f("ix_risk_check_results_subject_type"),
        "risk_check_results",
        ["subject_type"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_risk_check_results_subject_type"), table_name="risk_check_results")
    op.drop_index(op.f("ix_risk_check_results_subject_id"), table_name="risk_check_results")
    op.drop_index(op.f("ix_risk_check_results_status"), table_name="risk_check_results")
    op.drop_index(op.f("ix_risk_check_results_severity"), table_name="risk_check_results")
    op.drop_index(op.f("ix_risk_check_results_risk_rule_id"), table_name="risk_check_results")
    op.drop_index(op.f("ix_risk_check_results_portfolio_id"), table_name="risk_check_results")
    op.drop_index(op.f("ix_risk_check_results_check_type"), table_name="risk_check_results")
    op.drop_table("risk_check_results")
    op.drop_index(op.f("ix_cash_movements_movement_type"), table_name="cash_movements")
    op.drop_index(op.f("ix_cash_movements_movement_date"), table_name="cash_movements")
    op.drop_index(op.f("ix_cash_movements_account_id"), table_name="cash_movements")
    op.drop_table("cash_movements")
    op.drop_index(op.f("ix_positions_symbol"), table_name="positions")
    op.drop_index(op.f("ix_positions_portfolio_id"), table_name="positions")
    op.drop_index(op.f("ix_positions_market"), table_name="positions")
    op.drop_index(op.f("ix_positions_account_id"), table_name="positions")
    op.drop_table("positions")
    op.drop_index(op.f("ix_risk_rules_status"), table_name="risk_rules")
    op.drop_index(op.f("ix_risk_rules_severity"), table_name="risk_rules")
    op.drop_index(op.f("ix_risk_rules_rule_code"), table_name="risk_rules")
    op.drop_index(op.f("ix_risk_rules_portfolio_id"), table_name="risk_rules")
    op.drop_index(op.f("ix_risk_rules_effective_to"), table_name="risk_rules")
    op.drop_index(op.f("ix_risk_rules_effective_from"), table_name="risk_rules")
    op.drop_table("risk_rules")
    op.drop_index(op.f("ix_accounts_portfolio_id"), table_name="accounts")
    op.drop_index(op.f("ix_accounts_account_type"), table_name="accounts")
    op.drop_table("accounts")
    op.drop_index(op.f("ix_portfolios_user_id"), table_name="portfolios")
    op.drop_index(op.f("ix_portfolios_status"), table_name="portfolios")
    op.drop_table("portfolios")
