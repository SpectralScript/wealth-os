"""增加 RawObject 跨存储可恢复写入意图。

Revision ID: 20260729_0110
Revises: 20260729_0109
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0110"
down_revision: str | None = "20260729_0109"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    op.create_table(
        "raw_object_write_intents",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("idempotency_key", sa.String(500), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("task_run_id", sa.String(36), nullable=False),
        sa.Column("run_partition_id", sa.String(36), nullable=False),
        sa.Column("extraction_event_id", sa.String(36), nullable=False),
        sa.Column("staging_key", sa.String(500), nullable=False),
        sa.Column("object_key", sa.String(500), nullable=False),
        sa.Column("object_uri", sa.String(2000), nullable=False),
        sa.Column("sha256", sa.String(71), nullable=False),
        sa.Column("media_type", sa.String(255), nullable=False),
        sa.Column("content_encoding", sa.String(40), nullable=False),
        sa.Column("byte_size", sa.BigInteger(), nullable=False),
        sa.Column("retention_class", sa.String(24), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("raw_object_id", sa.String(36)),
        sa.Column("object_committed_at", sa.DateTime(timezone=True)),
        sa.Column("finalized_at", sa.DateTime(timezone=True)),
        sa.Column("reclaimed_at", sa.DateTime(timezone=True)),
        sa.Column("reclaim_after", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_error_code", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lock_version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "status IN ('staged', 'object_committed', 'reclaiming', 'finalized', 'reclaimed')",
            name="ck_raw_object_write_intents_status",
        ),
        sa.CheckConstraint(
            "byte_size >= 0",
            name="ck_raw_object_write_intents_byte_size_non_negative",
        ),
        sa.CheckConstraint(
            "lock_version >= 1",
            name="ck_raw_object_write_intents_lock_version_positive",
        ),
        sa.CheckConstraint(
            "reclaim_after > created_at",
            name="ck_raw_object_write_intents_reclaim_time_order",
        ),
        sa.CheckConstraint(
            "updated_at >= created_at",
            name="ck_raw_object_write_intents_updated_time_order",
        ),
        sa.CheckConstraint(
            "(status = 'staged' AND raw_object_id IS NULL "
            "AND object_committed_at IS NULL AND finalized_at IS NULL "
            "AND reclaimed_at IS NULL) OR "
            "(status = 'object_committed' AND raw_object_id IS NULL "
            "AND object_committed_at IS NOT NULL AND finalized_at IS NULL "
            "AND reclaimed_at IS NULL) OR "
            "(status = 'reclaiming' AND raw_object_id IS NULL "
            "AND finalized_at IS NULL AND reclaimed_at IS NULL) OR "
            "(status = 'finalized' AND raw_object_id IS NOT NULL "
            "AND object_committed_at IS NOT NULL AND finalized_at IS NOT NULL "
            "AND reclaimed_at IS NULL) OR "
            "(status = 'reclaimed' AND raw_object_id IS NULL "
            "AND finalized_at IS NULL AND reclaimed_at IS NOT NULL)",
            name="ck_raw_object_write_intents_state_evidence",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            [f"{SCHEMA}.data_runs.id"],
            name="fk_raw_object_write_intents_run",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["task_run_id"],
            [f"{SCHEMA}.data_task_runs.id"],
            name="fk_raw_object_write_intents_task",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_partition_id", "run_id"],
            [f"{SCHEMA}.run_partitions.id", f"{SCHEMA}.run_partitions.run_id"],
            name="fk_raw_object_write_intents_partition_run",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["raw_object_id"],
            [f"{SCHEMA}.raw_objects.id"],
            name="fk_raw_object_write_intents_raw_object",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_raw_object_write_intents"),
        sa.UniqueConstraint(
            "idempotency_key",
            name="uq_raw_object_write_intents_idempotency",
        ),
        sa.UniqueConstraint(
            "extraction_event_id",
            name="uq_raw_object_write_intents_event",
        ),
        schema=SCHEMA,
    )
    for name, columns in (
        ("ix_raw_object_write_intents_run_id", ["run_id"]),
        ("ix_raw_object_write_intents_task_run_id", ["task_run_id"]),
        ("ix_raw_object_write_intents_run_partition_id", ["run_partition_id"]),
        (
            "ix_raw_object_write_intents_reclaim",
            ["status", "reclaim_after", "id"],
        ),
    ):
        op.create_index(name, "raw_object_write_intents", columns, schema=SCHEMA)
    _create_guards()


def downgrade() -> None:
    _drop_guards()
    for name in (
        "ix_raw_object_write_intents_reclaim",
        "ix_raw_object_write_intents_run_partition_id",
        "ix_raw_object_write_intents_task_run_id",
        "ix_raw_object_write_intents_run_id",
    ):
        op.drop_index(name, table_name="raw_object_write_intents", schema=SCHEMA)
    op.drop_table("raw_object_write_intents", schema=SCHEMA)


def _create_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.protect_raw_object_write_intent()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                IF TG_OP = 'DELETE' THEN
                    RAISE EXCEPTION 'RawObjectWriteIntent 不能删除';
                END IF;
                IF (
                    NEW.id IS DISTINCT FROM OLD.id
                    OR NEW.idempotency_key IS DISTINCT FROM OLD.idempotency_key
                    OR NEW.run_id IS DISTINCT FROM OLD.run_id
                    OR NEW.task_run_id IS DISTINCT FROM OLD.task_run_id
                    OR NEW.run_partition_id IS DISTINCT FROM OLD.run_partition_id
                    OR NEW.extraction_event_id IS DISTINCT FROM OLD.extraction_event_id
                    OR NEW.staging_key IS DISTINCT FROM OLD.staging_key
                    OR NEW.object_key IS DISTINCT FROM OLD.object_key
                    OR NEW.object_uri IS DISTINCT FROM OLD.object_uri
                    OR NEW.sha256 IS DISTINCT FROM OLD.sha256
                    OR NEW.media_type IS DISTINCT FROM OLD.media_type
                    OR NEW.content_encoding IS DISTINCT FROM OLD.content_encoding
                    OR NEW.byte_size IS DISTINCT FROM OLD.byte_size
                    OR NEW.retention_class IS DISTINCT FROM OLD.retention_class
                    OR NEW.reclaim_after IS DISTINCT FROM OLD.reclaim_after
                    OR NEW.created_at IS DISTINCT FROM OLD.created_at
                ) THEN
                    RAISE EXCEPTION 'RawObjectWriteIntent 冻结上下文不可修改';
                END IF;
                IF NEW.lock_version <> OLD.lock_version + 1 THEN
                    RAISE EXCEPTION 'RawObjectWriteIntent lock_version 必须严格加一';
                END IF;
                IF NOT (
                    (OLD.status = 'staged' AND NEW.status IN ('object_committed', 'reclaiming'))
                    OR (
                        OLD.status = 'object_committed'
                        AND NEW.status IN ('finalized', 'reclaiming')
                    )
                    OR (OLD.status = 'reclaiming' AND NEW.status = 'reclaimed')
                ) THEN
                    RAISE EXCEPTION 'RawObjectWriteIntent 状态迁移非法';
                END IF;
                RETURN NEW;
            END;
            $$
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_raw_object_write_intents_protect
            BEFORE UPDATE OR DELETE ON {SCHEMA}.raw_object_write_intents
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.protect_raw_object_write_intent()
            """
        )
    elif dialect == "sqlite":
        op.execute(
            """
            CREATE TRIGGER trg_raw_object_write_intents_no_delete
            BEFORE DELETE ON raw_object_write_intents
            BEGIN
                SELECT RAISE(ABORT, 'RawObjectWriteIntent 不能删除');
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_raw_object_write_intents_protect_update
            BEFORE UPDATE ON raw_object_write_intents
            WHEN (
                NEW.id IS NOT OLD.id
                OR NEW.idempotency_key IS NOT OLD.idempotency_key
                OR NEW.run_id IS NOT OLD.run_id
                OR NEW.task_run_id IS NOT OLD.task_run_id
                OR NEW.run_partition_id IS NOT OLD.run_partition_id
                OR NEW.extraction_event_id IS NOT OLD.extraction_event_id
                OR NEW.staging_key IS NOT OLD.staging_key
                OR NEW.object_key IS NOT OLD.object_key
                OR NEW.object_uri IS NOT OLD.object_uri
                OR NEW.sha256 IS NOT OLD.sha256
                OR NEW.media_type IS NOT OLD.media_type
                OR NEW.content_encoding IS NOT OLD.content_encoding
                OR NEW.byte_size IS NOT OLD.byte_size
                OR NEW.retention_class IS NOT OLD.retention_class
                OR NEW.reclaim_after IS NOT OLD.reclaim_after
                OR NEW.created_at IS NOT OLD.created_at
                OR NEW.lock_version <> OLD.lock_version + 1
                OR NOT (
                    (OLD.status = 'staged' AND NEW.status IN ('object_committed', 'reclaiming'))
                    OR (
                        OLD.status = 'object_committed'
                        AND NEW.status IN ('finalized', 'reclaiming')
                    )
                    OR (OLD.status = 'reclaiming' AND NEW.status = 'reclaimed')
                )
            )
            BEGIN
                SELECT RAISE(ABORT, 'RawObjectWriteIntent 更新违反状态门禁');
            END
            """
        )


def _drop_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_raw_object_write_intents_protect "
            f"ON {SCHEMA}.raw_object_write_intents"
        )
        op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.protect_raw_object_write_intent()")
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_raw_object_write_intents_protect_update")
        op.execute("DROP TRIGGER IF EXISTS trg_raw_object_write_intents_no_delete")
