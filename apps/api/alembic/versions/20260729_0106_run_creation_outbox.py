"""建立 Run 来源版本快照与数据平台 transactional outbox。

Revision ID: 20260729_0106
Revises: 20260729_0105
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0106"
down_revision: str | None = "20260729_0105"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    op.create_table(
        "data_run_source_bindings",
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("policy_entry_priority", sa.Integer(), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("source_selection_policy_id", sa.String(36), nullable=False),
        sa.Column("materialization_definition_id", sa.String(36), nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("source_lock_version", sa.Integer(), nullable=False),
        sa.Column("source_stream_id", sa.String(36)),
        sa.Column("source_stream_lock_version", sa.Integer()),
        sa.CheckConstraint(
            "policy_entry_priority >= 1",
            name="ck_data_run_source_bindings_priority_positive",
        ),
        sa.CheckConstraint(
            "source_lock_version >= 1",
            name="ck_data_run_source_bindings_source_lock_version_positive",
        ),
        sa.CheckConstraint(
            "(source_stream_id IS NULL AND source_stream_lock_version IS NULL) "
            "OR (source_stream_id IS NOT NULL AND source_stream_lock_version >= 1)",
            name="ck_data_run_source_bindings_stream_version_context",
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "data_contract_id", "source_selection_policy_id"],
            [
                f"{SCHEMA}.data_runs.id",
                f"{SCHEMA}.data_runs.data_contract_id",
                f"{SCHEMA}.data_runs.source_selection_policy_id",
            ],
            name="fk_data_run_source_bindings_run_context",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_selection_policy_id", "policy_entry_priority"],
            [
                f"{SCHEMA}.source_selection_policy_entries.source_selection_policy_id",
                f"{SCHEMA}.source_selection_policy_entries.priority",
            ],
            name="fk_data_run_source_bindings_policy_entry",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["materialization_definition_id", "data_contract_id"],
            [
                f"{SCHEMA}.materialization_definitions.id",
                f"{SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_data_run_source_bindings_definition",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            [f"{SCHEMA}.data_sources.id"],
            name="fk_data_run_source_bindings_source",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [
                f"{SCHEMA}.source_streams.id",
                f"{SCHEMA}.source_streams.source_id",
            ],
            name="fk_data_run_source_bindings_stream",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "run_id",
            "policy_entry_priority",
            name="pk_data_run_source_bindings",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_data_run_source_bindings_materialization_definition_id",
        "data_run_source_bindings",
        ["materialization_definition_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_data_run_source_bindings_source_id",
        "data_run_source_bindings",
        ["source_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_data_run_source_bindings_source_stream_id",
        "data_run_source_bindings",
        ["source_stream_id"],
        schema=SCHEMA,
    )

    op.create_table(
        "outbox_events",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("aggregate_type", sa.String(32), nullable=False),
        sa.Column("aggregate_id", sa.String(36), nullable=False),
        sa.Column("event_type", sa.String(96), nullable=False),
        sa.Column("event_version", sa.Integer(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("payload_hash", sa.String(71), nullable=False),
        sa.Column(
            "status",
            sa.String(24),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("claimed_by", sa.String(160)),
        sa.Column("claim_expires_at", sa.DateTime(timezone=True)),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column(
            "attempt_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("last_error_code", sa.String(96)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "lock_version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.CheckConstraint(
            "aggregate_type IN ('data_run')",
            name="ck_outbox_events_aggregate_type",
        ),
        sa.CheckConstraint(
            "event_type IN ('data_run.queued')",
            name="ck_outbox_events_event_type",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'publishing', 'published', 'dead_letter')",
            name="ck_outbox_events_status",
        ),
        sa.CheckConstraint(
            "event_version >= 1",
            name="ck_outbox_events_event_version_positive",
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name="ck_outbox_events_attempt_count_non_negative",
        ),
        sa.CheckConstraint(
            "lock_version >= 1",
            name="ck_outbox_events_lock_version_positive",
        ),
        sa.CheckConstraint(
            "(status = 'publishing' AND claimed_by IS NOT NULL "
            "AND claim_expires_at IS NOT NULL AND published_at IS NULL) "
            "OR (status <> 'publishing' AND claimed_by IS NULL "
            "AND claim_expires_at IS NULL)",
            name="ck_outbox_events_claim_status",
        ),
        sa.CheckConstraint(
            "(status = 'published' AND published_at IS NOT NULL "
            "AND last_error_code IS NULL) "
            "OR (status <> 'published' AND published_at IS NULL)",
            name="ck_outbox_events_published_status",
        ),
        sa.CheckConstraint(
            "status <> 'dead_letter' OR last_error_code IS NOT NULL",
            name="ck_outbox_events_dead_letter_error",
        ),
        sa.ForeignKeyConstraint(
            ["aggregate_id"],
            [f"{SCHEMA}.data_runs.id"],
            name="fk_outbox_events_data_run",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_outbox_events"),
        sa.UniqueConstraint(
            "aggregate_type",
            "aggregate_id",
            "event_type",
            "event_version",
            name="uq_outbox_events_aggregate_event_version",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_outbox_events_aggregate_id",
        "outbox_events",
        ["aggregate_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_outbox_events_status",
        "outbox_events",
        ["status"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_outbox_events_available",
        "outbox_events",
        ["status", "available_at"],
        schema=SCHEMA,
    )
    _create_guards()


def downgrade() -> None:
    _drop_guards()
    op.drop_index(
        "ix_outbox_events_available",
        table_name="outbox_events",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_outbox_events_status",
        table_name="outbox_events",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_outbox_events_aggregate_id",
        table_name="outbox_events",
        schema=SCHEMA,
    )
    op.drop_table("outbox_events", schema=SCHEMA)
    op.drop_index(
        "ix_data_run_source_bindings_source_stream_id",
        table_name="data_run_source_bindings",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_data_run_source_bindings_source_id",
        table_name="data_run_source_bindings",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_data_run_source_bindings_materialization_definition_id",
        table_name="data_run_source_bindings",
        schema=SCHEMA,
    )
    op.drop_table("data_run_source_bindings", schema=SCHEMA)


def _create_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.reject_run_source_binding_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'Run 来源版本快照不可更新或删除';
            END;
            $$
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_data_run_source_bindings_immutable
            BEFORE UPDATE OR DELETE
            ON {SCHEMA}.data_run_source_bindings
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.reject_run_source_binding_mutation()
            """
        )
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.protect_outbox_event_identity()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                IF TG_OP = 'DELETE' THEN
                    RAISE EXCEPTION 'outbox 事件不可删除';
                END IF;
                IF NEW.id IS DISTINCT FROM OLD.id
                   OR NEW.aggregate_type IS DISTINCT FROM OLD.aggregate_type
                   OR NEW.aggregate_id IS DISTINCT FROM OLD.aggregate_id
                   OR NEW.event_type IS DISTINCT FROM OLD.event_type
                   OR NEW.event_version IS DISTINCT FROM OLD.event_version
                   OR NEW.payload IS DISTINCT FROM OLD.payload
                   OR NEW.payload_hash IS DISTINCT FROM OLD.payload_hash
                   OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
                    RAISE EXCEPTION 'outbox 的业务身份、载荷和创建证据不可修改';
                END IF;
                IF NEW.status IS DISTINCT FROM OLD.status
                   AND NOT (
                       (OLD.status = 'pending' AND NEW.status = 'publishing')
                       OR (
                           OLD.status = 'publishing'
                           AND NEW.status IN ('pending', 'published', 'dead_letter')
                       )
                   ) THEN
                    RAISE EXCEPTION 'outbox 投递状态转移非法';
                END IF;
                RETURN NEW;
            END;
            $$
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_outbox_events_protect_identity
            BEFORE UPDATE OR DELETE
            ON {SCHEMA}.outbox_events
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.protect_outbox_event_identity()
            """
        )
    elif dialect == "sqlite":
        for operation in ("UPDATE", "DELETE"):
            op.execute(
                f"""
                CREATE TRIGGER trg_data_run_source_bindings_no_{operation.lower()}
                BEFORE {operation} ON data_run_source_bindings
                BEGIN
                    SELECT RAISE(ABORT, 'Run 来源版本快照不可更新或删除');
                END
                """
            )
        op.execute(
            """
            CREATE TRIGGER trg_outbox_events_no_delete
            BEFORE DELETE ON outbox_events
            BEGIN
                SELECT RAISE(ABORT, 'outbox 事件不可删除');
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_outbox_events_protect_identity
            BEFORE UPDATE ON outbox_events
            WHEN NEW.id <> OLD.id
              OR NEW.aggregate_type <> OLD.aggregate_type
              OR NEW.aggregate_id <> OLD.aggregate_id
              OR NEW.event_type <> OLD.event_type
              OR NEW.event_version <> OLD.event_version
              OR NEW.payload <> OLD.payload
              OR NEW.payload_hash <> OLD.payload_hash
              OR NEW.created_at <> OLD.created_at
            BEGIN
                SELECT RAISE(ABORT, 'outbox 的业务身份、载荷和创建证据不可修改');
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_outbox_events_protect_transition
            BEFORE UPDATE ON outbox_events
            WHEN NEW.status <> OLD.status
             AND NOT (
                (OLD.status = 'pending' AND NEW.status = 'publishing')
                OR (
                    OLD.status = 'publishing'
                    AND NEW.status IN ('pending', 'published', 'dead_letter')
                )
             )
            BEGIN
                SELECT RAISE(ABORT, 'outbox 投递状态转移非法');
            END
            """
        )


def _drop_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_outbox_events_protect_identity "
            f"ON {SCHEMA}.outbox_events"
        )
        op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.protect_outbox_event_identity()")
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_data_run_source_bindings_immutable "
            f"ON {SCHEMA}.data_run_source_bindings"
        )
        op.execute(
            f"DROP FUNCTION IF EXISTS {SCHEMA}.reject_run_source_binding_mutation()"
        )
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_outbox_events_protect_identity")
        op.execute("DROP TRIGGER IF EXISTS trg_outbox_events_protect_transition")
        op.execute("DROP TRIGGER IF EXISTS trg_outbox_events_no_delete")
        op.execute("DROP TRIGGER IF EXISTS trg_data_run_source_bindings_no_update")
        op.execute("DROP TRIGGER IF EXISTS trg_data_run_source_bindings_no_delete")
