"""增加券商订单事件与对账差异

Revision ID: 20260718_0042
Revises: 20260718_0041
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0042"
down_revision: str | None = "20260718_0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("orders") as batch_op:
        batch_op.add_column(
            sa.Column(
                "environment",
                sa.String(length=40),
                server_default="sandbox",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column("broker_order_id", sa.String(length=160), nullable=True)
        )
        batch_op.add_column(
            sa.Column("broker_status", sa.String(length=40), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "broker_last_event_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )
        batch_op.create_unique_constraint(
            "uq_orders_broker_external_id",
            ["user_id", "broker_type", "environment", "broker_order_id"],
        )
    for column in (
        "broker_last_event_at",
        "broker_order_id",
        "broker_status",
        "environment",
    ):
        op.create_index(f"ix_orders_{column}", "orders", [column])

    op.create_table(
        "broker_order_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("order_id", sa.String(length=36), nullable=False),
        sa.Column("broker_type", sa.String(length=40), nullable=False),
        sa.Column("environment", sa.String(length=40), nullable=False),
        sa.Column("broker_order_id", sa.String(length=160), nullable=False),
        sa.Column("event_id", sa.String(length=160), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("broker_status", sa.String(length=40), nullable=False),
        sa.Column("execution_id", sa.String(length=160), nullable=True),
        sa.Column(
            "cumulative_filled_quantity",
            sa.Numeric(precision=24, scale=4),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "last_fill_quantity",
            sa.Numeric(precision=24, scale=4),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "fill_price",
            sa.Numeric(precision=18, scale=4),
            nullable=True,
        ),
        sa.Column(
            "commission",
            sa.Numeric(precision=24, scale=4),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "tax",
            sa.Numeric(precision=24, scale=4),
            server_default="0",
            nullable=False,
        ),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("raw_payload", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("apply_status", sa.String(length=40), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("apply_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(
            ["portfolio_id"],
            ["portfolios.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "broker_type",
            "environment",
            "broker_order_id",
            "event_id",
            name="uq_broker_order_events_external_event",
        ),
    )
    for column in (
        "account_id",
        "apply_status",
        "broker_order_id",
        "broker_status",
        "broker_type",
        "environment",
        "event_type",
        "execution_id",
        "occurred_at",
        "order_id",
        "portfolio_id",
        "received_at",
        "user_id",
    ):
        op.create_index(
            f"ix_broker_order_events_{column}",
            "broker_order_events",
            [column],
        )

    op.create_table(
        "reconciliation_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("broker_type", sa.String(length=40), nullable=False),
        sa.Column("environment", sa.String(length=40), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("expected_snapshot", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("broker_snapshot", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("summary", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(
            ["portfolio_id"],
            ["portfolios.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "account_id",
        "as_of",
        "broker_type",
        "environment",
        "portfolio_id",
        "status",
        "user_id",
    ):
        op.create_index(
            f"ix_reconciliation_runs_{column}",
            "reconciliation_runs",
            [column],
        )

    op.create_table(
        "reconciliation_issues",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("order_id", sa.String(length=36), nullable=True),
        sa.Column("issue_type", sa.String(length=80), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("expected", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("actual", sa.JSON(), server_default="{}", nullable=False),
        sa.Column(
            "blocks_submission",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["reconciliation_runs.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(
            ["portfolio_id"],
            ["portfolios.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "account_id",
        "issue_type",
        "order_id",
        "portfolio_id",
        "run_id",
        "severity",
        "status",
        "user_id",
    ):
        op.create_index(
            f"ix_reconciliation_issues_{column}",
            "reconciliation_issues",
            [column],
        )


def downgrade() -> None:
    op.drop_table("reconciliation_issues")
    op.drop_table("reconciliation_runs")
    op.drop_table("broker_order_events")
    for column in (
        "broker_last_event_at",
        "broker_order_id",
        "broker_status",
        "environment",
    ):
        op.drop_index(f"ix_orders_{column}", table_name="orders")
    with op.batch_alter_table("orders") as batch_op:
        batch_op.drop_constraint(
            "uq_orders_broker_external_id",
            type_="unique",
        )
        batch_op.drop_column("broker_last_event_at")
        batch_op.drop_column("broker_status")
        batch_op.drop_column("broker_order_id")
        batch_op.drop_column("environment")
