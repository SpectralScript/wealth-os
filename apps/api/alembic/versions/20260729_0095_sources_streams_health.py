"""建立 Source、SourceStream 与健康检查事实

Revision ID: 20260729_0095
Revises: 20260729_0094
Create Date: 2026-07-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0095"
down_revision: str | None = "20260729_0094"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    op.create_table(
        "data_sources",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("source_connector_id", sa.String(36), nullable=False),
        sa.Column("source_key", sa.String(96), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("environment", sa.String(24), nullable=False),
        sa.Column("credential_ref", sa.String(500), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "health_status",
            sa.String(24),
            server_default=sa.text("'unknown'"),
            nullable=False,
        ),
        sa.Column("last_checked_at", sa.DateTime(timezone=True)),
        sa.Column("quota_policy", sa.JSON(), nullable=False),
        sa.Column("compliance_policy", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(160), nullable=False),
        sa.Column("updated_by", sa.String(160), nullable=False),
        sa.Column("lock_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "credential_ref LIKE 'vault://%/%' "
            "AND credential_ref NOT LIKE '%?%' "
            "AND credential_ref NOT LIKE '%#%' "
            "AND credential_ref NOT LIKE '%@%'",
            name="ck_data_sources_vault_credential_ref",
        ),
        sa.CheckConstraint(
            "environment IN ('development', 'test', 'staging', 'production')",
            name="ck_data_sources_environment",
        ),
        sa.CheckConstraint(
            "health_status IN ('healthy', 'degraded', 'unhealthy', 'unknown')",
            name="ck_data_sources_health_status",
        ),
        sa.CheckConstraint(
            "lock_version >= 1",
            name="ck_data_sources_lock_version_positive",
        ),
        sa.ForeignKeyConstraint(
            ["source_connector_id"],
            [f"{SCHEMA}.source_connectors.id"],
            name="fk_data_sources_source_connector_id_source_connectors",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_data_sources"),
        sa.UniqueConstraint(
            "id",
            "source_connector_id",
            name="uq_data_sources_id_source_connector_id",
        ),
        sa.UniqueConstraint("source_key", name="uq_data_sources_source_key"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_data_sources_source_connector_id",
        "data_sources",
        ["source_connector_id"],
        schema=SCHEMA,
    )

    op.create_table(
        "source_streams",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("stream_definition_id", sa.String(36), nullable=False),
        sa.Column("source_connector_id", sa.String(36), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("rate_limit_override", sa.JSON(), nullable=False),
        sa.Column("timeout_override", sa.JSON(), nullable=False),
        sa.Column("coverage_constraints", sa.JSON(), nullable=False),
        sa.Column("permission_evidence", sa.JSON(), nullable=False),
        sa.Column(
            "health_status",
            sa.String(24),
            server_default=sa.text("'unknown'"),
            nullable=False,
        ),
        sa.Column("last_schema_probe_at", sa.DateTime(timezone=True)),
        sa.Column("lock_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "health_status IN ('healthy', 'degraded', 'unhealthy', 'unknown')",
            name="ck_source_streams_health_status",
        ),
        sa.CheckConstraint(
            "lock_version >= 1",
            name="ck_source_streams_lock_version_positive",
        ),
        sa.ForeignKeyConstraint(
            ["source_id", "source_connector_id"],
            [
                f"{SCHEMA}.data_sources.id",
                f"{SCHEMA}.data_sources.source_connector_id",
            ],
            name="fk_source_streams_source_connector_source",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stream_definition_id", "source_connector_id"],
            [
                f"{SCHEMA}.stream_definitions.id",
                f"{SCHEMA}.stream_definitions.source_connector_id",
            ],
            name="fk_source_streams_connector_stream_definition",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_source_streams"),
        sa.UniqueConstraint(
            "id",
            "source_id",
            name="uq_source_streams_id_source_id",
        ),
        sa.UniqueConstraint(
            "source_id",
            "stream_definition_id",
            name="uq_source_streams_source_id_stream_definition_id",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_source_streams_source_id",
        "source_streams",
        ["source_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_source_streams_stream_definition_id",
        "source_streams",
        ["stream_definition_id"],
        schema=SCHEMA,
    )

    op.create_table(
        "source_health_checks",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("source_stream_id", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("error_category", sa.String(32)),
        sa.Column("error_code", sa.String(96)),
        sa.Column("quota_summary", sa.JSON(), nullable=False),
        sa.Column("observed_schema_hash", sa.String(71)),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(status = 'healthy' AND error_category IS NULL AND error_code IS NULL) "
            "OR (status <> 'healthy' AND error_category IS NOT NULL)",
            name="ck_source_health_checks_error_consistency",
        ),
        sa.CheckConstraint(
            "kind IN ('connectivity', 'authentication', 'capability', 'schema', 'quota')",
            name="ck_source_health_checks_kind",
        ),
        sa.CheckConstraint(
            "latency_ms >= 0 AND latency_ms <= 86400000",
            name="ck_source_health_checks_latency_range",
        ),
        sa.CheckConstraint(
            "status IN ('healthy', 'degraded', 'unhealthy')",
            name="ck_source_health_checks_status",
        ),
        sa.ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [
                f"{SCHEMA}.source_streams.id",
                f"{SCHEMA}.source_streams.source_id",
            ],
            name="fk_source_health_checks_source_stream",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_source_health_checks"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_source_health_checks_stream_checked",
        "source_health_checks",
        ["source_stream_id", "checked_at"],
        schema=SCHEMA,
    )
    _create_health_fact_guards()


def downgrade() -> None:
    _drop_health_fact_guards()
    op.drop_index(
        "ix_source_health_checks_stream_checked",
        table_name="source_health_checks",
        schema=SCHEMA,
    )
    op.drop_table("source_health_checks", schema=SCHEMA)
    op.drop_index(
        "ix_source_streams_stream_definition_id",
        table_name="source_streams",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_source_streams_source_id",
        table_name="source_streams",
        schema=SCHEMA,
    )
    op.drop_table("source_streams", schema=SCHEMA)
    op.drop_index(
        "ix_data_sources_source_connector_id",
        table_name="data_sources",
        schema=SCHEMA,
    )
    op.drop_table("data_sources", schema=SCHEMA)


def _create_health_fact_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.reject_source_health_check_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'source_health_checks 是不可变追加事实';
            END;
            $$
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_source_health_checks_immutable
            BEFORE UPDATE OR DELETE ON {SCHEMA}.source_health_checks
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.reject_source_health_check_mutation()
            """
        )
    elif dialect == "sqlite":
        op.execute(
            """
            CREATE TRIGGER trg_source_health_checks_no_update
            BEFORE UPDATE ON source_health_checks
            BEGIN
                SELECT RAISE(ABORT, 'source_health_checks 是不可变追加事实');
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_source_health_checks_no_delete
            BEFORE DELETE ON source_health_checks
            BEGIN
                SELECT RAISE(ABORT, 'source_health_checks 是不可变追加事实');
            END
            """
        )


def _drop_health_fact_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_source_health_checks_immutable "
            f"ON {SCHEMA}.source_health_checks"
        )
        op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.reject_source_health_check_mutation()")
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_source_health_checks_no_update")
        op.execute("DROP TRIGGER IF EXISTS trg_source_health_checks_no_delete")
