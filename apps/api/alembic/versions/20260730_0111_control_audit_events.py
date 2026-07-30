"""建立 Automation 与 Run 控制面只追加审计。

Revision ID: 20260730_0111
Revises: 20260729_0110
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260730_0111"
down_revision: str | None = "20260729_0110"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    op.create_table(
        "control_audit_events",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("resource_type", sa.String(32), nullable=False),
        sa.Column("resource_id", sa.String(256), nullable=False),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("actor", sa.String(160), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("changes", sa.JSON(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "resource_type IN ('automation_policy', 'data_run')",
            name="ck_control_audit_events_resource_type",
        ),
        sa.CheckConstraint(
            "action IN ('automation_created', 'automation_updated', "
            "'automation_status_changed', 'automation_triggered', "
            "'run_created', 'run_retried', 'run_cancelled')",
            name="ck_control_audit_events_action",
        ),
        sa.CheckConstraint(
            "length(resource_id) BETWEEN 1 AND 256",
            name="ck_control_audit_events_resource_id_length",
        ),
        sa.CheckConstraint(
            "length(actor) BETWEEN 1 AND 160",
            name="ck_control_audit_events_actor_length",
        ),
        sa.CheckConstraint(
            "length(reason) BETWEEN 1 AND 500",
            name="ck_control_audit_events_reason_length",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_control_audit_events"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_control_audit_resource_occurred",
        "control_audit_events",
        ["resource_type", "resource_id", "occurred_at"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_control_audit_actor_occurred",
        "control_audit_events",
        ["actor", "occurred_at"],
        schema=SCHEMA,
    )
    _create_guards()


def downgrade() -> None:
    _drop_guards()
    op.drop_index(
        "ix_control_audit_actor_occurred",
        table_name="control_audit_events",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_control_audit_resource_occurred",
        table_name="control_audit_events",
        schema=SCHEMA,
    )
    op.drop_table("control_audit_events", schema=SCHEMA)


def _create_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.reject_control_audit_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION
                    '控制面审计是不可变追加事实，不能更新或删除';
            END;
            $$
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_control_audit_events_immutable
            BEFORE UPDATE OR DELETE
            ON {SCHEMA}.control_audit_events
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.reject_control_audit_mutation()
            """
        )
    elif dialect == "sqlite":
        for operation in ("UPDATE", "DELETE"):
            op.execute(
                f"""
                CREATE TRIGGER trg_control_audit_events_no_{operation.lower()}
                BEFORE {operation} ON control_audit_events
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        '控制面审计是不可变追加事实，不能更新或删除'
                    );
                END
                """
            )


def _drop_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            "DROP TRIGGER IF EXISTS trg_control_audit_events_immutable "
            f"ON {SCHEMA}.control_audit_events"
        )
        op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.reject_control_audit_mutation()")
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_control_audit_events_no_update")
        op.execute("DROP TRIGGER IF EXISTS trg_control_audit_events_no_delete")
