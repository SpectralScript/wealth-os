"""登记个人训练案例、盲测判断与阶段成果。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0172"
down_revision = "20261128_0171"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "training_cases",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("source_key", sa.String(160), nullable=False),
        sa.Column("strategy", sa.String(8), nullable=False),
        sa.Column("origin", sa.String(16), nullable=False),
        sa.Column("preview", sa.JSON(), nullable=False),
        sa.Column("outcome", sa.JSON(), nullable=False),
        sa.Column("source_project_id", sa.String(36), sa.ForeignKey("research_projects.id")),
        sa.Column("source_study_id", sa.String(36), sa.ForeignKey("holding_studies.id")),
        sa.Column("context_evidence_id", sa.String(36), sa.ForeignKey("research_evidence.id")),
        sa.UniqueConstraint("owner_user_id", "source_key", name="uq_training_case_source"),
    )
    op.create_index(
        "ix_training_case_draw", "training_cases", ["owner_user_id", "strategy", "origin", "id"]
    )
    op.create_table(
        "training_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("training_cases.id"), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("judgment", sa.JSON()),
        sa.Column("judged_at", sa.DateTime(timezone=True)),
        sa.Column("revealed_at", sa.DateTime(timezone=True)),
        sa.Column("outcome", sa.String(16)),
        sa.Column("review", sa.JSON()),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("owner_user_id", "case_id", name="uq_training_attempt_case"),
        sa.UniqueConstraint("owner_user_id", "request_key", name="uq_training_attempt_request"),
    )
    op.create_index(
        "ix_training_attempt_time", "training_attempts", ["owner_user_id", "started_at", "id"]
    )
    op.create_table(
        "training_milestones",
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("track", sa.String(16), primary_key=True),
        sa.Column("stage", sa.String(16), primary_key=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("training_milestones")
    op.drop_table("training_attempts")
    op.drop_table("training_cases")
