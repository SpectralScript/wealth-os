"""建立独立于量化数据事实库的 WealthOS 来源控制面。

Revision ID: 20260819_0126
Revises: 20260818_0125
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260819_0126"
down_revision: str | None = "20260818_0125"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "source_control_connections",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("connector_code", sa.String(length=96), nullable=False),
        sa.Column("connector_revision", sa.Integer(), nullable=False),
        sa.Column("source_key", sa.String(length=96), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("environment", sa.String(length=24), nullable=False),
        sa.Column("credential_ref", sa.String(length=500), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("health_status", sa.String(length=24), nullable=False),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("health_check_interval_seconds", sa.Integer(), nullable=False),
        sa.Column("quota_policy", sa.JSON(), nullable=False),
        sa.Column("compliance_policy", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=160), nullable=False),
        sa.Column("updated_by", sa.String(length=160), nullable=False),
        sa.Column("lock_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "environment IN ('development', 'test', 'staging', 'production')",
            name="ck_source_control_environment",
        ),
        sa.CheckConstraint(
            "health_status IN ('healthy', 'degraded', 'unhealthy', 'unknown')",
            name="ck_source_control_health_status",
        ),
        sa.CheckConstraint(
            "health_check_interval_seconds BETWEEN 300 AND 604800",
            name="ck_source_control_health_interval",
        ),
        sa.CheckConstraint("lock_version >= 1", name="ck_source_control_lock_version"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("connector_code", name="uq_source_control_connector"),
        sa.UniqueConstraint("source_key", name="uq_source_control_source_key"),
    )
    op.create_index(
        "ix_source_control_connections_connector_code",
        "source_control_connections",
        ["connector_code"],
    )
    op.create_table(
        "source_control_health_observations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("capability_code", sa.String(length=128), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("error_category", sa.String(length=32), nullable=True),
        sa.Column("error_code", sa.String(length=96), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('healthy', 'degraded', 'unhealthy')",
            name="ck_source_control_observation_status",
        ),
        sa.CheckConstraint("latency_ms >= 0", name="ck_source_control_observation_latency"),
        sa.ForeignKeyConstraint(
            ["source_id"], ["source_control_connections.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_source_control_health_observations_source_id",
        "source_control_health_observations",
        ["source_id"],
    )
    op.create_table(
        "source_control_audit_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("changed_fields", sa.JSON(), nullable=False),
        sa.Column("credential_binding_changed", sa.Boolean(), nullable=False),
        sa.Column("actor", sa.String(length=160), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_id"], ["source_control_connections.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_source_control_audit_events_source_id",
        "source_control_audit_events",
        ["source_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_source_control_audit_events_source_id",
        table_name="source_control_audit_events",
    )
    op.drop_table("source_control_audit_events")
    op.drop_index(
        "ix_source_control_health_observations_source_id",
        table_name="source_control_health_observations",
    )
    op.drop_table("source_control_health_observations")
    op.drop_index(
        "ix_source_control_connections_connector_code",
        table_name="source_control_connections",
    )
    op.drop_table("source_control_connections")
