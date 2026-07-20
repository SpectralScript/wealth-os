"""增加策略健康扫描批次与不可变检查记录

Revision ID: 20260719_0065
Revises: 20260719_0064
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0065"
down_revision: str | None = "20260719_0064"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "strategy_health_scan_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("policy_version", sa.String(length=80), nullable=False),
        sa.Column("scheduled_for", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("scanned_count", sa.Integer(), nullable=False),
        sa.Column("healthy_count", sa.Integer(), nullable=False),
        sa.Column("attention_count", sa.Integer(), nullable=False),
        sa.Column("blocked_count", sa.Integer(), nullable=False),
        sa.Column("auto_paused_count", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("error_message", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "policy_version",
            "scheduled_for",
            name="uq_strategy_health_scan_runs_schedule",
        ),
    )
    op.create_index(
        op.f("ix_strategy_health_scan_runs_scheduled_for"),
        "strategy_health_scan_runs",
        ["scheduled_for"],
        unique=False,
    )
    op.create_index(
        op.f("ix_strategy_health_scan_runs_status"),
        "strategy_health_scan_runs",
        ["status"],
        unique=False,
    )

    op.create_table(
        "strategy_health_checks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("scan_run_id", sa.String(length=36)),
        sa.Column("owner_user_id", sa.String(length=36), nullable=False),
        sa.Column("strategy_version_id", sa.String(length=36), nullable=False),
        sa.Column("policy_version", sa.String(length=80), nullable=False),
        sa.Column("trigger", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column("lifecycle_status_before", sa.String(length=32), nullable=False),
        sa.Column("lifecycle_status_after", sa.String(length=32), nullable=False),
        sa.Column("lifecycle_version", sa.Integer(), nullable=False),
        sa.Column("auto_action", sa.String(length=40), nullable=False),
        sa.Column("checked_on", sa.Date(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["scan_run_id"],
            ["strategy_health_scan_runs.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["strategy_version_id"],
            ["strategy_versions.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "scan_run_id",
            "strategy_version_id",
            name="uq_strategy_health_checks_scan_version",
        ),
    )
    for column in (
        "scan_run_id",
        "owner_user_id",
        "strategy_version_id",
        "trigger",
        "status",
        "checked_on",
    ):
        op.create_index(
            op.f(f"ix_strategy_health_checks_{column}"),
            "strategy_health_checks",
            [column],
            unique=False,
        )
    op.create_index(
        "ix_strategy_health_checks_owner_version_checked",
        "strategy_health_checks",
        ["owner_user_id", "strategy_version_id", "checked_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_strategy_health_checks_owner_version_checked",
        table_name="strategy_health_checks",
    )
    for column in reversed(
        (
            "scan_run_id",
            "owner_user_id",
            "strategy_version_id",
            "trigger",
            "status",
            "checked_on",
        )
    ):
        op.drop_index(
            op.f(f"ix_strategy_health_checks_{column}"),
            table_name="strategy_health_checks",
        )
    op.drop_table("strategy_health_checks")
    op.drop_index(
        op.f("ix_strategy_health_scan_runs_status"),
        table_name="strategy_health_scan_runs",
    )
    op.drop_index(
        op.f("ix_strategy_health_scan_runs_scheduled_for"),
        table_name="strategy_health_scan_runs",
    )
    op.drop_table("strategy_health_scan_runs")
