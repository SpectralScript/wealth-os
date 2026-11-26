"""登记计划触发、错过和实际派发的宿主事实。"""

import sqlalchemy as sa

from alembic import op

revision = "20261124_0146"
down_revision = "20261124_0145"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("automation_plans", sa.Column("next_review_at", sa.DateTime(timezone=True)))
    op.create_index("ix_automation_plans_due", "automation_plans", ["enabled", "next_review_at"])
    op.create_table(
        "automation_occurrences",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("plan_id", sa.String(36), sa.ForeignKey("automation_plans.id"), nullable=False),
        sa.Column("plan_revision", sa.Integer(), nullable=False),
        sa.Column("scheduled_date", sa.Date(), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("phase", sa.String(12), nullable=False),
        sa.Column("outcome", sa.String(40), nullable=False),
        sa.Column("message", sa.String(500), nullable=False),
        sa.Column("calendar_query_hash", sa.String(71)),
        sa.Column("missed_at", sa.DateTime(timezone=True)),
        sa.Column("missed_outcome", sa.String(40)),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("execution_revision", sa.Integer()),
        sa.Column("mode", sa.String(12)),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("program_runs.id"), unique=True),
        sa.UniqueConstraint("plan_id", "scheduled_date", name="uq_automation_occurrence_plan_date"),
        sa.CheckConstraint(
            "phase IN ('waiting','skipped','missed','submitted')",
            name="ck_automation_occurrence_phase",
        ),
        sa.CheckConstraint(
            "(phase = 'submitted' AND run_id IS NOT NULL AND submitted_at IS NOT NULL "
            "AND execution_revision IS NOT NULL AND mode IN ('scheduled','backfill')) OR "
            "(phase <> 'submitted' AND run_id IS NULL AND submitted_at IS NULL "
            "AND execution_revision IS NULL AND mode IS NULL)",
            name="ck_automation_occurrence_submission",
        ),
    )


def downgrade() -> None:
    op.drop_table("automation_occurrences")
    op.drop_index("ix_automation_plans_due", table_name="automation_plans")
    op.drop_column("automation_plans", "next_review_at")
