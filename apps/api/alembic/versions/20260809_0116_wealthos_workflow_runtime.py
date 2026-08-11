"""建立 WealthOS WorkflowRun 核心运行对象。

Revision ID: 20260809_0116
Revises: 20260801_0115
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260809_0116"
down_revision: str | None = "20260801_0115"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    _use_public_schema()
    op.create_table(
        "workflow_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("run_number", sa.String(40), nullable=False, unique=True),
        sa.Column("owner_user_id", sa.String(36), nullable=False),
        sa.Column("workflow_id", sa.String(8), nullable=False),
        sa.Column("workflow_name", sa.String(80), nullable=False),
        sa.Column("object_type", sa.String(80), nullable=False),
        sa.Column("object_id", sa.String(120)),
        sa.Column("object_title", sa.String(200), nullable=False),
        sa.Column("object_status", sa.String(24), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("execution_mode", sa.String(24), nullable=False),
        sa.Column("trigger_reason", sa.Text(), nullable=False),
        sa.Column("expected_outcome", sa.Text(), nullable=False),
        sa.Column("allowed_scope", sa.Text(), nullable=False),
        sa.Column("completion_criteria", sa.Text(), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_ids", sa.JSON(), nullable=False),
        sa.Column("input_versions", sa.JSON(), nullable=False),
        sa.Column("unknowns", sa.JSON(), nullable=False),
        sa.Column("result_location", sa.String(500), nullable=False),
        sa.Column("result_object_id", sa.String(120)),
        sa.Column("result_object_version", sa.String(120)),
        sa.Column("result_object_status", sa.String(24)),
        sa.Column("result_write_status", sa.String(24), nullable=False),
        sa.Column("result_read_at", sa.DateTime(timezone=True)),
        sa.Column("next_action", sa.Text(), nullable=False),
        sa.Column("review_at", sa.DateTime(timezone=True)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.CheckConstraint(
            "workflow_id IN ('WA-WF-01', 'WA-WF-02', 'WA-WF-03', 'WA-WF-04', "
            "'WA-WF-05', 'WA-WF-06', 'WA-WF-07', 'WA-WF-08', 'WA-WF-09', "
            "'WA-WF-10', 'WA-WF-11')",
            name="ck_workflow_runs_workflow_id",
        ),
        sa.CheckConstraint(
            "status IN ('OPEN', 'IN_REVIEW', 'WAITING_HUMAN', 'BLOCKED', 'COMPLETED', 'CANCELLED')",
            name="ck_workflow_runs_status",
        ),
        sa.CheckConstraint(
            "execution_mode IN ('AUTOMATED', 'HUMAN_IN_LOOP', 'MANUAL')",
            name="ck_workflow_runs_execution_mode",
        ),
        sa.CheckConstraint(
            "object_status IN ('DRAFT', 'CANDIDATE', 'VALIDATED', 'APPROVED', "
            "'REJECTED', 'SUPERSEDED')",
            name="ck_workflow_runs_object_status",
        ),
        sa.CheckConstraint(
            "result_write_status IN ('NOT_STARTED', 'WRITTEN', 'VERIFIED', 'FAILED')",
            name="ck_workflow_runs_result_write_status",
        ),
    )
    op.create_index("ix_workflow_runs_run_number", "workflow_runs", ["run_number"], unique=True)
    op.create_index("ix_workflow_runs_owner_user_id", "workflow_runs", ["owner_user_id"])
    op.create_index("ix_workflow_runs_workflow_id", "workflow_runs", ["workflow_id"])
    op.create_index("ix_workflow_runs_object_id", "workflow_runs", ["object_id"])
    op.create_index("ix_workflow_runs_status", "workflow_runs", ["status"])
    op.create_index(
        "ix_workflow_runs_owner_status_updated",
        "workflow_runs",
        ["owner_user_id", "status", "updated_at"],
    )

    op.create_table(
        "workflow_tasks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workflow_run_id", sa.String(36), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("execution_mode", sa.String(24), nullable=False),
        sa.Column("planned_actor", sa.String(120), nullable=False),
        sa.Column("actual_actor", sa.String(120)),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("completion_evidence", sa.Text()),
        sa.Column("output_refs", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text()),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workflow_run_id"], ["workflow_runs.id"], ondelete="CASCADE"),
        sa.CheckConstraint(
            "execution_mode IN ('AUTOMATED', 'HUMAN_IN_LOOP', 'MANUAL')",
            name="ck_workflow_tasks_execution_mode",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'IN_PROGRESS', 'WAITING_HUMAN', 'BLOCKED', "
            "'COMPLETED', 'CANCELLED')",
            name="ck_workflow_tasks_status",
        ),
        sa.UniqueConstraint(
            "workflow_run_id",
            "sequence",
            name="uq_workflow_tasks_run_sequence",
        ),
    )
    op.create_index("ix_workflow_tasks_workflow_run_id", "workflow_tasks", ["workflow_run_id"])
    op.create_index("ix_workflow_tasks_status", "workflow_tasks", ["status"])
    op.create_index(
        "ix_workflow_tasks_run_status_sequence",
        "workflow_tasks",
        ["workflow_run_id", "status", "sequence"],
    )

    op.create_table(
        "workflow_approvals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workflow_run_id", sa.String(36), nullable=False),
        sa.Column("task_id", sa.String(36)),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("requested_by", sa.String(120), nullable=False),
        sa.Column("approver_user_id", sa.String(36)),
        sa.Column("decision", sa.String(24), nullable=False),
        sa.Column("decision_note", sa.Text()),
        sa.Column("conditions", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workflow_run_id"], ["workflow_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["workflow_tasks.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["approver_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "decision IN ('PENDING', 'APPROVED', 'REJECTED', 'REVISION_REQUIRED')",
            name="ck_workflow_approvals_decision",
        ),
    )
    op.create_index(
        "ix_workflow_approvals_workflow_run_id", "workflow_approvals", ["workflow_run_id"]
    )
    op.create_index("ix_workflow_approvals_task_id", "workflow_approvals", ["task_id"])
    op.create_index(
        "ix_workflow_approvals_approver_user_id", "workflow_approvals", ["approver_user_id"]
    )

    op.create_table(
        "workflow_audit_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workflow_run_id", sa.String(36), nullable=False),
        sa.Column("task_id", sa.String(36)),
        sa.Column("actor_type", sa.String(32), nullable=False),
        sa.Column("actor_id", sa.String(120), nullable=False),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workflow_run_id"], ["workflow_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["workflow_tasks.id"], ondelete="SET NULL"),
    )
    op.create_index(
        "ix_workflow_audit_events_workflow_run_id", "workflow_audit_events", ["workflow_run_id"]
    )
    op.create_index("ix_workflow_audit_events_task_id", "workflow_audit_events", ["task_id"])
    op.create_index(
        "ix_workflow_audit_events_run_occurred",
        "workflow_audit_events",
        ["workflow_run_id", "occurred_at"],
    )
    _create_audit_guards()


def downgrade() -> None:
    _use_public_schema()
    _drop_audit_guards()
    op.drop_table("workflow_audit_events")
    op.drop_table("workflow_approvals")
    op.drop_table("workflow_tasks")
    op.drop_table("workflow_runs")


def _use_public_schema() -> None:
    # 0093 会在同一 PostgreSQL 迁移事务内切换 search_path；Workflow ORM
    # 属于默认 public schema，升降级都必须显式恢复，避免建表与删表落在不同 schema。
    if op.get_bind().dialect.name == "postgresql":
        op.execute("SET LOCAL search_path TO public")


def _create_audit_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            """
            CREATE FUNCTION reject_workflow_audit_mutation()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'Workflow 审计事件不可更新或删除';
            END;
            $$
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_workflow_audit_events_immutable
            BEFORE UPDATE OR DELETE ON workflow_audit_events
            FOR EACH ROW EXECUTE FUNCTION reject_workflow_audit_mutation()
            """
        )
    elif dialect == "sqlite":
        for operation in ("UPDATE", "DELETE"):
            op.execute(
                f"""
                CREATE TRIGGER trg_workflow_audit_events_no_{operation.lower()}
                BEFORE {operation} ON workflow_audit_events
                BEGIN
                    SELECT RAISE(ABORT, 'Workflow 审计事件不可更新或删除');
                END
                """
            )


def _drop_audit_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            "DROP TRIGGER IF EXISTS trg_workflow_audit_events_immutable ON workflow_audit_events"
        )
        op.execute("DROP FUNCTION IF EXISTS reject_workflow_audit_mutation()")
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_workflow_audit_events_no_update")
        op.execute("DROP TRIGGER IF EXISTS trg_workflow_audit_events_no_delete")
