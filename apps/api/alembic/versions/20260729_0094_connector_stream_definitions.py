"""建立 Connector 与 StreamDefinition 代码目录

Revision ID: 20260729_0094
Revises: 20260728_0093
Create Date: 2026-07-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0094"
down_revision: str | None = "20260728_0093"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    op.create_table(
        "source_connectors",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("code", sa.String(96), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("implementation_ref", sa.String(96), nullable=False),
        sa.Column("connector_version", sa.String(64), nullable=False),
        sa.Column("capability_schema", sa.JSON(), nullable=False),
        sa.Column("config_schema", sa.JSON(), nullable=False),
        sa.Column("credential_schema", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deprecated_at", sa.DateTime(timezone=True)),
        sa.Column("retired_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "implementation_ref NOT LIKE '%:%' AND implementation_ref NOT LIKE '%.%'",
            name="ck_source_connectors_implementation_registry_key",
        ),
        sa.CheckConstraint(
            "revision >= 1",
            name="ck_source_connectors_revision_positive",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'deprecated', 'retired')",
            name="ck_source_connectors_published_status",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_source_connectors"),
        sa.UniqueConstraint(
            "code",
            "connector_version",
            name="uq_source_connectors_code_connector_version",
        ),
        sa.UniqueConstraint(
            "code",
            "revision",
            name="uq_source_connectors_code_revision",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "uq_source_connectors_active_code",
        "source_connectors",
        ["code"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status = 'active'"),
        sqlite_where=sa.text("status = 'active'"),
    )

    op.create_table(
        "stream_definitions",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("source_connector_id", sa.String(36), nullable=False),
        sa.Column("stream_key", sa.String(128), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("capability_code", sa.String(96), nullable=False),
        sa.Column("request_schema", sa.JSON(), nullable=False),
        sa.Column("response_schema_hash", sa.String(71), nullable=False),
        sa.Column("pagination_mode", sa.String(24), nullable=False),
        sa.Column("page_limit", sa.Integer()),
        sa.Column("default_rate_limit_policy", sa.JSON(), nullable=False),
        sa.Column("timeout_policy", sa.JSON(), nullable=False),
        sa.Column("retry_policy", sa.JSON(), nullable=False),
        sa.Column("supports_incremental", sa.Boolean(), nullable=False),
        sa.Column("supports_backfill", sa.Boolean(), nullable=False),
        sa.Column("license_scope", sa.JSON(), nullable=False),
        sa.Column("retention_constraints", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deprecated_at", sa.DateTime(timezone=True)),
        sa.Column("retired_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "pagination_mode <> 'none' OR page_limit IS NULL",
            name="ck_stream_definitions_none_pagination_without_limit",
        ),
        sa.CheckConstraint(
            "page_limit IS NULL OR page_limit >= 1",
            name="ck_stream_definitions_page_limit_positive",
        ),
        sa.CheckConstraint(
            "pagination_mode IN ('none', 'offset', 'page', 'cursor', 'token', 'time_window')",
            name="ck_stream_definitions_pagination_mode",
        ),
        sa.CheckConstraint(
            "revision >= 1",
            name="ck_stream_definitions_revision_positive",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'deprecated', 'retired')",
            name="ck_stream_definitions_published_status",
        ),
        sa.ForeignKeyConstraint(
            ["source_connector_id"],
            [f"{SCHEMA}.source_connectors.id"],
            name="fk_stream_definitions_source_connector_id_source_connectors",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_stream_definitions"),
        sa.UniqueConstraint(
            "id",
            "source_connector_id",
            name="uq_stream_definitions_id_source_connector_id",
        ),
        sa.UniqueConstraint(
            "source_connector_id",
            "stream_key",
            "revision",
            name="uq_stream_definitions_source_connector_id_stream_key_revision",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "uq_stream_definitions_active_key",
        "stream_definitions",
        ["source_connector_id", "stream_key"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status = 'active'"),
        sqlite_where=sa.text("status = 'active'"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_stream_definitions_active_key",
        table_name="stream_definitions",
        schema=SCHEMA,
    )
    op.drop_table("stream_definitions", schema=SCHEMA)
    op.drop_index(
        "uq_source_connectors_active_code",
        table_name="source_connectors",
        schema=SCHEMA,
    )
    op.drop_table("source_connectors", schema=SCHEMA)
