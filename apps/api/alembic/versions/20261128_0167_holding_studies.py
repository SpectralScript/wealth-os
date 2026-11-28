"""登记独立的右侧确认、反馈与持有回放。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0167"
down_revision = "20261128_0166"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "holding_studies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "project_id", sa.String(36), sa.ForeignKey("research_projects.id"), nullable=False
        ),
        sa.Column("hypothesis_id", sa.String(36), nullable=False),
        sa.Column("hypothesis_title", sa.String(160), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("candidate_count", sa.Integer(), nullable=False),
        sa.Column("cohort_frozen_at", sa.DateTime(timezone=True)),
        sa.Column("cohort_evidence_id", sa.String(36)),
        sa.Column("cohort", sa.JSON()),
        sa.Column("result_evidence_id", sa.String(36)),
        sa.Column("fingerprint", sa.String(64)),
        sa.Column("origin", sa.String(24)),
        sa.Column("evaluated_at", sa.DateTime(timezone=True)),
        sa.Column("packet", sa.JSON()),
        sa.Column("report", sa.JSON()),
        sa.UniqueConstraint("project_id", "request_key", name="uq_holding_study_request"),
        sa.ForeignKeyConstraint(
            ["project_id", "hypothesis_id"],
            ["research_hypotheses.project_id", "research_hypotheses.id"],
            name="fk_holding_study_hypothesis",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "cohort_evidence_id"],
            ["research_evidence.project_id", "research_evidence.id"],
            name="fk_holding_study_cohort",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "result_evidence_id"],
            ["research_evidence.project_id", "research_evidence.id"],
            name="fk_holding_study_result",
        ),
    )
    op.create_index("ix_holding_study_project_id", "holding_studies", ["project_id", "id"])


def downgrade() -> None:
    op.drop_table("holding_studies")
