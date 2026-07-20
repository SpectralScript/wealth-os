"""增加显式换汇计划与幂等结算记录

Revision ID: 20260719_0066
Revises: 20260719_0065
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0066"
down_revision: str | None = "20260719_0065"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fx_conversion_plans",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("source_account_id", sa.String(length=36), nullable=False),
        sa.Column("destination_account_id", sa.String(length=36), nullable=False),
        sa.Column("source_currency", sa.String(length=8), nullable=False),
        sa.Column("destination_currency", sa.String(length=8), nullable=False),
        sa.Column("sell_amount", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("reference_rate", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("spread_bps", sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column(
            "estimated_execution_rate",
            sa.Numeric(precision=24, scale=10),
            nullable=False,
        ),
        sa.Column("fee_amount", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column(
            "estimated_source_debit",
            sa.Numeric(precision=24, scale=4),
            nullable=False,
        ),
        sa.Column(
            "estimated_destination_credit",
            sa.Numeric(precision=24, scale=4),
            nullable=False,
        ),
        sa.Column("fx_rate_record_id", sa.String(length=36), nullable=False),
        sa.Column("pricing_date", sa.Date(), nullable=False),
        sa.Column("quote_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cost_policy_version", sa.String(length=80), nullable=False),
        sa.Column("rate_evidence", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("review_version", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("approval_reason", sa.Text()),
        sa.Column("cancellation_reason", sa.Text()),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("executed_at", sa.DateTime(timezone=True)),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "source_currency <> destination_currency",
            name="ck_fx_conversion_plans_distinct_currency",
        ),
        sa.CheckConstraint(
            "sell_amount > 0",
            name="ck_fx_conversion_plans_positive_sell_amount",
        ),
        sa.CheckConstraint(
            "reference_rate > 0 AND estimated_execution_rate > 0",
            name="ck_fx_conversion_plans_positive_rates",
        ),
        sa.CheckConstraint(
            "spread_bps >= 0 AND fee_amount >= 0",
            name="ck_fx_conversion_plans_nonnegative_costs",
        ),
        sa.ForeignKeyConstraint(
            ["destination_account_id"],
            ["accounts.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["fx_rate_record_id"],
            ["fx_rate_records.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["portfolio_id"],
            ["portfolios.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_account_id"],
            ["accounts.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_fx_conversion_plans_user_idempotency",
        ),
    )
    for column in (
        "user_id",
        "portfolio_id",
        "source_account_id",
        "destination_account_id",
        "fx_rate_record_id",
        "pricing_date",
        "quote_expires_at",
        "status",
    ):
        op.create_index(
            op.f(f"ix_fx_conversion_plans_{column}"),
            "fx_conversion_plans",
            [column],
            unique=False,
        )
    op.create_index(
        "ix_fx_conversion_plans_portfolio_status_created",
        "fx_conversion_plans",
        ["portfolio_id", "status", "created_at"],
        unique=False,
    )

    op.create_table(
        "fx_conversion_executions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("plan_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("settlement_date", sa.Date(), nullable=False),
        sa.Column("sell_amount", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("execution_rate", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("fee_amount", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("source_debit", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column(
            "destination_credit",
            sa.Numeric(precision=24, scale=4),
            nullable=False,
        ),
        sa.Column("source_cash_movement_id", sa.String(length=36)),
        sa.Column("destination_cash_movement_id", sa.String(length=36)),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("settlement_evidence", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "sell_amount > 0 AND execution_rate > 0",
            name="ck_fx_conversion_executions_positive_values",
        ),
        sa.CheckConstraint(
            "fee_amount >= 0 AND source_debit > 0 AND destination_credit > 0",
            name="ck_fx_conversion_executions_settlement_amounts",
        ),
        sa.ForeignKeyConstraint(
            ["destination_cash_movement_id"],
            ["cash_movements.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["fx_conversion_plans.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_cash_movement_id"],
            ["cash_movements.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "destination_cash_movement_id",
            name="uq_fx_conversion_executions_destination_cash_movement_id",
        ),
        sa.UniqueConstraint(
            "plan_id",
            name="uq_fx_conversion_executions_plan",
        ),
        sa.UniqueConstraint(
            "source_cash_movement_id",
            name="uq_fx_conversion_executions_source_cash_movement_id",
        ),
        sa.UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_fx_conversion_executions_user_idempotency",
        ),
    )
    for column in ("plan_id", "user_id", "settlement_date"):
        op.create_index(
            op.f(f"ix_fx_conversion_executions_{column}"),
            "fx_conversion_executions",
            [column],
            unique=False,
        )


def downgrade() -> None:
    for column in reversed(("plan_id", "user_id", "settlement_date")):
        op.drop_index(
            op.f(f"ix_fx_conversion_executions_{column}"),
            table_name="fx_conversion_executions",
        )
    op.drop_table("fx_conversion_executions")

    op.drop_index(
        "ix_fx_conversion_plans_portfolio_status_created",
        table_name="fx_conversion_plans",
    )
    for column in reversed(
        (
            "user_id",
            "portfolio_id",
            "source_account_id",
            "destination_account_id",
            "fx_rate_record_id",
            "pricing_date",
            "quote_expires_at",
            "status",
        )
    ):
        op.drop_index(
            op.f(f"ix_fx_conversion_plans_{column}"),
            table_name="fx_conversion_plans",
        )
    op.drop_table("fx_conversion_plans")
