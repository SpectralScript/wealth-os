"""增加策略健康外部告警投递记录

Revision ID: 20260719_0075
Revises: 20260719_0074
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0075"
down_revision: str | None = "20260719_0074"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "strategy_health_alert_deliveries",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("scan_run_id", sa.String(length=36), nullable=False),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("consecutive_failure_count", sa.Integer(), nullable=False),
        sa.Column("failure_threshold", sa.Integer(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("endpoint_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("delivered_at", sa.DateTime(timezone=True)),
        sa.Column("response_status", sa.Integer()),
        sa.Column("error_message", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["scan_run_id"],
            ["strategy_health_scan_runs.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "scan_run_id",
            "event_type",
            name="uq_strategy_health_alert_deliveries_run_event",
        ),
    )
    for column in ("scan_run_id", "event_type", "status", "next_attempt_at"):
        op.create_index(
            op.f(f"ix_strategy_health_alert_deliveries_{column}"),
            "strategy_health_alert_deliveries",
            [column],
            unique=False,
        )
    op.create_index(
        "ix_strategy_health_alert_deliveries_retry",
        "strategy_health_alert_deliveries",
        ["status", "next_attempt_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_strategy_health_alert_deliveries_retry",
        table_name="strategy_health_alert_deliveries",
    )
    for column in reversed(("scan_run_id", "event_type", "status", "next_attempt_at")):
        op.drop_index(
            op.f(f"ix_strategy_health_alert_deliveries_{column}"),
            table_name="strategy_health_alert_deliveries",
        )
    op.drop_table("strategy_health_alert_deliveries")
