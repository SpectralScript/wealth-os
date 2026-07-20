"""增加真实券商换汇提交与结算回报证据

Revision ID: 20260720_0078
Revises: 20260720_0077
Create Date: 2026-07-20
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260720_0078"
down_revision: str | None = "20260720_0077"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("broker_account_bindings") as batch_op:
        batch_op.drop_constraint(
            "uq_broker_account_bindings_external_account",
            type_="unique",
        )

    with op.batch_alter_table("fx_conversion_plans") as batch_op:
        batch_op.add_column(
            sa.Column(
                "execution_mode",
                sa.String(length=32),
                server_default="simulated",
                nullable=False,
            )
        )
        batch_op.create_index(
            "ix_fx_conversion_plans_execution_mode",
            ["execution_mode"],
        )

    with op.batch_alter_table("fx_conversion_executions") as batch_op:
        batch_op.add_column(
            sa.Column(
                "execution_mode",
                sa.String(length=32),
                server_default="simulated",
                nullable=False,
            )
        )
        batch_op.create_index(
            "ix_fx_conversion_executions_execution_mode",
            ["execution_mode"],
        )

    op.create_table(
        "fx_conversion_submissions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("plan_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("connection_id", sa.String(length=36), nullable=False),
        sa.Column("source_binding_id", sa.String(length=36), nullable=False),
        sa.Column("destination_binding_id", sa.String(length=36), nullable=False),
        sa.Column("external_account_id", sa.String(length=160), nullable=False),
        sa.Column("broker_type", sa.String(length=40), nullable=False),
        sa.Column("environment", sa.String(length=40), nullable=False),
        sa.Column("client_order_id", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("request_payload", sa.JSON(), nullable=False),
        sa.Column(
            "reserved_source_cash",
            sa.Numeric(precision=24, scale=4),
            nullable=False,
        ),
        sa.Column("reservation_status", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("broker_order_id", sa.String(length=160)),
        sa.Column("broker_status", sa.String(length=80)),
        sa.Column("confirmation_id", sa.String(length=160)),
        sa.Column("confirmation_message", sa.Text()),
        sa.Column("baseline_ledger", sa.JSON(), nullable=False),
        sa.Column("latest_ledger", sa.JSON(), nullable=False),
        sa.Column("execution_evidence", sa.JSON(), nullable=False),
        sa.Column("broker_response", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("last_checked_at", sa.DateTime(timezone=True)),
        sa.Column("settled_at", sa.DateTime(timezone=True)),
        sa.Column("reservation_released_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["connection_id"],
            ["broker_connections.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["destination_binding_id"],
            ["broker_account_bindings.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["fx_conversion_plans.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_binding_id"],
            ["broker_account_bindings.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "connection_id",
            "client_order_id",
            name="uq_fx_conversion_submissions_connection_client_order",
        ),
        sa.UniqueConstraint(
            "plan_id",
            name="uq_fx_conversion_submissions_plan",
        ),
        sa.UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_fx_conversion_submissions_user_idempotency",
        ),
    )
    for column in (
        "plan_id",
        "user_id",
        "connection_id",
        "source_binding_id",
        "destination_binding_id",
        "external_account_id",
        "broker_type",
        "environment",
        "status",
        "broker_order_id",
        "last_checked_at",
    ):
        op.create_index(
            op.f(f"ix_fx_conversion_submissions_{column}"),
            "fx_conversion_submissions",
            [column],
        )
    op.create_index(
        "ix_fx_conversion_submissions_status_updated",
        "fx_conversion_submissions",
        ["status", "updated_at"],
    )

    op.create_table(
        "fx_conversion_broker_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("submission_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("source_event_id", sa.String(length=180), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["fx_conversion_submissions.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "submission_id",
            "source_event_id",
            name="uq_fx_conversion_broker_events_source",
        ),
    )
    for column in (
        "submission_id",
        "user_id",
        "event_type",
        "occurred_at",
        "received_at",
    ):
        op.create_index(
            op.f(f"ix_fx_conversion_broker_events_{column}"),
            "fx_conversion_broker_events",
            [column],
        )


def downgrade() -> None:
    op.drop_table("fx_conversion_broker_events")
    op.drop_table("fx_conversion_submissions")

    with op.batch_alter_table("fx_conversion_executions") as batch_op:
        batch_op.drop_index("ix_fx_conversion_executions_execution_mode")
        batch_op.drop_column("execution_mode")

    with op.batch_alter_table("fx_conversion_plans") as batch_op:
        batch_op.drop_index("ix_fx_conversion_plans_execution_mode")
        batch_op.drop_column("execution_mode")

    with op.batch_alter_table("broker_account_bindings") as batch_op:
        batch_op.create_unique_constraint(
            "uq_broker_account_bindings_external_account",
            ["connection_id", "external_account_id"],
        )
