"""增强 TaskRun 领取、重试与 ExecutionAttempt 租约扫描。

Revision ID: 20260729_0108
Revises: 20260729_0107
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0108"
down_revision: str | None = "20260729_0107"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    op.create_index(
        "ix_data_task_runs_claimable",
        "data_task_runs",
        ["status", "created_at", "run_id", "sequence"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_data_task_runs_retry_due",
        "data_task_runs",
        ["status", "next_retry_at"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_data_execution_attempts_expired",
        "data_execution_attempts",
        ["status", "lease_expires_at"],
        schema=SCHEMA,
    )
    _repair_postgresql_checkpoint_guards()
    _create_lease_extension_guard()


def downgrade() -> None:
    _drop_lease_extension_guard()
    op.drop_index(
        "ix_data_execution_attempts_expired",
        table_name="data_execution_attempts",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_data_task_runs_retry_due",
        table_name="data_task_runs",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_data_task_runs_claimable",
        table_name="data_task_runs",
        schema=SCHEMA,
    )


def _create_lease_extension_guard() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.protect_execution_attempt_lease_extension()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                IF (
                    NEW.heartbeat_at IS DISTINCT FROM OLD.heartbeat_at
                    OR NEW.lease_expires_at IS DISTINCT FROM OLD.lease_expires_at
                ) AND NEW.lease_expires_at <= OLD.lease_expires_at THEN
                    RAISE EXCEPTION
                        '续租后的 lease_expires_at 必须严格前进';
                END IF;
                RETURN NEW;
            END;
            $$
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_data_execution_attempts_lease_extension
            BEFORE UPDATE ON {SCHEMA}.data_execution_attempts
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.protect_execution_attempt_lease_extension()
            """
        )
    elif dialect == "sqlite":
        op.execute(
            """
            CREATE TRIGGER trg_data_execution_attempts_lease_extension
            BEFORE UPDATE ON data_execution_attempts
            WHEN (
                NEW.heartbeat_at IS NOT OLD.heartbeat_at
                OR NEW.lease_expires_at IS NOT OLD.lease_expires_at
            ) AND NEW.lease_expires_at <= OLD.lease_expires_at
            BEGIN
                SELECT RAISE(
                    ABORT,
                    '续租后的 lease_expires_at 必须严格前进'
                );
            END
            """
        )


def _repair_postgresql_checkpoint_guards() -> None:
    """让 0107 存量库的 JSON checkpoint 比较获得 PostgreSQL 等值语义。"""

    connection = op.get_bind()
    if connection.dialect.name != "postgresql":
        return
    old_expression = "NEW.checkpoint IS DISTINCT FROM OLD.checkpoint"
    new_expression = (
        "NEW.checkpoint::jsonb IS DISTINCT FROM OLD.checkpoint::jsonb"
    )
    for function_name in (
        "protect_run_partition",
        "protect_data_task_run",
    ):
        signature = f"{SCHEMA}.{function_name}()"
        definition = connection.scalar(
            sa.text(
                "SELECT pg_get_functiondef(to_regprocedure(:signature))"
            ),
            {"signature": signature},
        )
        if not isinstance(definition, str):
            raise RuntimeError(f"未找到待修复的数据库函数：{signature}")
        if new_expression in definition:
            continue
        repaired = definition.replace(old_expression, new_expression)
        if repaired == definition:
            raise RuntimeError(
                f"数据库函数 {signature} 不包含预期的 JSON checkpoint 比较。"
            )
        op.execute(repaired)


def _drop_lease_extension_guard() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            "DROP TRIGGER IF EXISTS trg_data_execution_attempts_lease_extension "
            f"ON {SCHEMA}.data_execution_attempts"
        )
        op.execute(
            f"DROP FUNCTION IF EXISTS "
            f"{SCHEMA}.protect_execution_attempt_lease_extension()"
        )
    elif dialect == "sqlite":
        op.execute(
            "DROP TRIGGER IF EXISTS trg_data_execution_attempts_lease_extension"
        )
