"""券商适配基础存储模型

Revision ID: 20260517_0012
Revises: 20260517_0011
Create Date: 2026-05-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260517_0012"
down_revision: str | None = "20260517_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "broker_connections",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("broker_type", sa.String(length=40), nullable=False),
        sa.Column("environment", sa.String(length=40), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("capabilities", sa.JSON(), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "broker_type",
            "environment",
            name="uq_broker_connections_user_type_env",
        ),
    )
    op.create_index(
        op.f("ix_broker_connections_broker_type"),
        "broker_connections",
        ["broker_type"],
    )
    op.create_index(
        op.f("ix_broker_connections_environment"),
        "broker_connections",
        ["environment"],
    )
    op.create_index(op.f("ix_broker_connections_status"), "broker_connections", ["status"])
    op.create_index(op.f("ix_broker_connections_user_id"), "broker_connections", ["user_id"])

    op.create_table(
        "broker_credentials",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("connection_id", sa.String(length=36), nullable=False),
        sa.Column("key_name", sa.String(length=80), nullable=False),
        sa.Column("encrypted_secret_ref", sa.String(length=255), nullable=False),
        sa.Column("secret_hint", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["connection_id"], ["broker_connections.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "connection_id",
            "key_name",
            name="uq_broker_credentials_connection_key",
        ),
    )
    op.create_index(
        op.f("ix_broker_credentials_connection_id"),
        "broker_credentials",
        ["connection_id"],
    )
    op.create_index(op.f("ix_broker_credentials_key_name"), "broker_credentials", ["key_name"])
    op.create_index(op.f("ix_broker_credentials_status"), "broker_credentials", ["status"])

    op.create_table(
        "broker_safety_switches",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=True),
        sa.Column("scope_type", sa.String(length=40), nullable=False),
        sa.Column("scope_id", sa.String(length=120), nullable=False),
        sa.Column("broker_type", sa.String(length=40), nullable=False),
        sa.Column("environment", sa.String(length=40), nullable=False),
        sa.Column("switch_code", sa.String(length=80), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "scope_type",
            "scope_id",
            "broker_type",
            "environment",
            "switch_code",
            name="uq_broker_safety_switch_scope",
        ),
    )
    op.create_index(
        op.f("ix_broker_safety_switches_portfolio_id"),
        "broker_safety_switches",
        ["portfolio_id"],
    )
    op.create_index(
        op.f("ix_broker_safety_switches_scope_type"),
        "broker_safety_switches",
        ["scope_type"],
    )
    op.create_index(
        op.f("ix_broker_safety_switches_switch_code"),
        "broker_safety_switches",
        ["switch_code"],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_broker_safety_switches_switch_code"),
        table_name="broker_safety_switches",
    )
    op.drop_index(op.f("ix_broker_safety_switches_scope_type"), table_name="broker_safety_switches")
    op.drop_index(
        op.f("ix_broker_safety_switches_portfolio_id"),
        table_name="broker_safety_switches",
    )
    op.drop_table("broker_safety_switches")

    op.drop_index(op.f("ix_broker_credentials_status"), table_name="broker_credentials")
    op.drop_index(op.f("ix_broker_credentials_key_name"), table_name="broker_credentials")
    op.drop_index(op.f("ix_broker_credentials_connection_id"), table_name="broker_credentials")
    op.drop_table("broker_credentials")

    op.drop_index(op.f("ix_broker_connections_user_id"), table_name="broker_connections")
    op.drop_index(op.f("ix_broker_connections_status"), table_name="broker_connections")
    op.drop_index(op.f("ix_broker_connections_environment"), table_name="broker_connections")
    op.drop_index(op.f("ix_broker_connections_broker_type"), table_name="broker_connections")
    op.drop_table("broker_connections")
