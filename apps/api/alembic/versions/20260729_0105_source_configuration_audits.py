"""建立 Source 控制面只追加配置审计。

Revision ID: 20260729_0105
Revises: 20260729_0104
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0105"
down_revision: str | None = "20260729_0104"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    op.create_table(
        "source_configuration_audit_events",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("source_stream_id", sa.String(36)),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("changes", sa.JSON(), nullable=False),
        sa.Column("actor", sa.String(160), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "action IN ('source_created', 'source_updated', "
            "'source_stream_configured', 'source_stream_enabled', "
            "'source_stream_disabled')",
            name="ck_source_configuration_audits_action",
        ),
        sa.CheckConstraint(
            "(action IN ('source_created', 'source_updated') "
            "AND source_stream_id IS NULL) "
            "OR (action IN ('source_stream_configured', 'source_stream_enabled', "
            "'source_stream_disabled') AND source_stream_id IS NOT NULL)",
            name="ck_source_configuration_audits_action_context",
        ),
        sa.CheckConstraint(
            "length(actor) BETWEEN 1 AND 160",
            name="ck_source_configuration_audits_actor_length",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            [f"{SCHEMA}.data_sources.id"],
            name="fk_source_configuration_audits_source",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [
                f"{SCHEMA}.source_streams.id",
                f"{SCHEMA}.source_streams.source_id",
            ],
            name="fk_source_configuration_audits_stream",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name="pk_source_configuration_audit_events",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_source_configuration_audits_source_occurred",
        "source_configuration_audit_events",
        ["source_id", "occurred_at"],
        schema=SCHEMA,
    )
    _create_guards()


def downgrade() -> None:
    _drop_guards()
    op.drop_index(
        "ix_source_configuration_audits_source_occurred",
        table_name="source_configuration_audit_events",
        schema=SCHEMA,
    )
    op.drop_table("source_configuration_audit_events", schema=SCHEMA)


def _create_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.reject_source_configuration_audit_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION
                    'Source 配置审计是不可变追加事实，不能更新或删除';
            END;
            $$
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_source_configuration_audits_immutable
            BEFORE UPDATE OR DELETE
            ON {SCHEMA}.source_configuration_audit_events
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.reject_source_configuration_audit_mutation()
            """
        )
    elif dialect == "sqlite":
        for operation in ("UPDATE", "DELETE"):
            op.execute(
                f"""
                CREATE TRIGGER trg_source_configuration_audits_no_{operation.lower()}
                BEFORE {operation} ON source_configuration_audit_events
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        'Source 配置审计是不可变追加事实，不能更新或删除'
                    );
                END
                """
            )


def _drop_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            "DROP TRIGGER IF EXISTS trg_source_configuration_audits_immutable "
            f"ON {SCHEMA}.source_configuration_audit_events"
        )
        op.execute(
            f"DROP FUNCTION IF EXISTS {SCHEMA}.reject_source_configuration_audit_mutation()"
        )
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_source_configuration_audits_no_update")
        op.execute("DROP TRIGGER IF EXISTS trg_source_configuration_audits_no_delete")
