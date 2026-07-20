"""增加经审查的历史券商账单导入

Revision ID: 20260719_0069
Revises: 20260719_0068
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0069"
down_revision: str | None = "20260719_0068"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "broker_statement_imports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("broker_type", sa.String(length=40), nullable=False),
        sa.Column("environment", sa.String(length=40), nullable=False),
        sa.Column("external_account_id", sa.String(length=160)),
        sa.Column("source_format", sa.String(length=80), nullable=False),
        sa.Column("source_file_name", sa.String(length=255), nullable=False),
        sa.Column("source_sha256", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("review_version", sa.Integer(), nullable=False),
        sa.Column("period_start", sa.Date()),
        sa.Column("period_end", sa.Date()),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("snapshot_count", sa.Integer(), nullable=False),
        sa.Column("trade_count", sa.Integer(), nullable=False),
        sa.Column("cash_flow_count", sa.Integer(), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column("applied_snapshot_ids", sa.JSON(), nullable=False),
        sa.Column("decision_reason", sa.Text()),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["portfolio_id"],
            ["portfolios.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "account_id",
            "source_sha256",
            name="uq_broker_statement_imports_account_source",
        ),
        sa.UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_broker_statement_imports_user_idempotency",
        ),
    )
    for column in (
        "user_id",
        "portfolio_id",
        "account_id",
        "broker_type",
        "environment",
        "source_format",
        "source_sha256",
        "status",
        "period_start",
        "period_end",
    ):
        op.create_index(
            op.f(f"ix_broker_statement_imports_{column}"),
            "broker_statement_imports",
            [column],
            unique=False,
        )

    op.create_table(
        "broker_statement_entries",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("statement_import_id", sa.String(length=36), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("record_type", sa.String(length=40), nullable=False),
        sa.Column("record_date", sa.Date(), nullable=False),
        sa.Column("source_row_hash", sa.String(length=64), nullable=False),
        sa.Column("raw_data", sa.JSON(), nullable=False),
        sa.Column("normalized_data", sa.JSON(), nullable=False),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column("materialized_order_plan_id", sa.String(length=36)),
        sa.Column("materialized_order_id", sa.String(length=36)),
        sa.Column("materialized_trade_id", sa.String(length=36)),
        sa.Column("materialized_cash_movement_id", sa.String(length=36)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["materialized_cash_movement_id"],
            ["cash_movements.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["materialized_order_id"],
            ["orders.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["materialized_order_plan_id"],
            ["order_plans.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["materialized_trade_id"],
            ["trades.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["statement_import_id"],
            ["broker_statement_imports.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "statement_import_id",
            "row_number",
            name="uq_broker_statement_entries_import_row",
        ),
        sa.UniqueConstraint(
            "statement_import_id",
            "source_row_hash",
            name="uq_broker_statement_entries_import_hash",
        ),
    )
    for column in (
        "statement_import_id",
        "record_type",
        "record_date",
        "materialized_order_plan_id",
        "materialized_order_id",
        "materialized_trade_id",
        "materialized_cash_movement_id",
    ):
        op.create_index(
            op.f(f"ix_broker_statement_entries_{column}"),
            "broker_statement_entries",
            [column],
            unique=False,
        )


def downgrade() -> None:
    for column in reversed(
        (
            "statement_import_id",
            "record_type",
            "record_date",
            "materialized_order_plan_id",
            "materialized_order_id",
            "materialized_trade_id",
            "materialized_cash_movement_id",
        )
    ):
        op.drop_index(
            op.f(f"ix_broker_statement_entries_{column}"),
            table_name="broker_statement_entries",
        )
    op.drop_table("broker_statement_entries")

    for column in reversed(
        (
            "user_id",
            "portfolio_id",
            "account_id",
            "broker_type",
            "environment",
            "source_format",
            "source_sha256",
            "status",
            "period_start",
            "period_end",
        )
    ):
        op.drop_index(
            op.f(f"ix_broker_statement_imports_{column}"),
            table_name="broker_statement_imports",
        )
    op.drop_table("broker_statement_imports")
