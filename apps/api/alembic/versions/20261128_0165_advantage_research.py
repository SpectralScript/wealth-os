"""登记因子及条件优势研究的冻结方案和可复算结果。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0165"
down_revision = "20261128_0164"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "advantage_studies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "project_id", sa.String(36), sa.ForeignKey("research_projects.id"), nullable=False
        ),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("plan_hash", sa.String(64), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True)),
        sa.Column("fingerprint", sa.String(64)),
        sa.Column("evidence_id", sa.String(36)),
        sa.Column("origin", sa.String(24)),
        sa.Column("packet", sa.JSON()),
        sa.Column("report", sa.JSON()),
        sa.UniqueConstraint("project_id", "request_key", name="uq_advantage_study_request"),
        sa.ForeignKeyConstraint(
            ["project_id", "evidence_id"],
            ["research_evidence.project_id", "research_evidence.id"],
            name="fk_advantage_study_evidence",
        ),
    )
    op.create_index(
        "ix_advantage_study_project_created",
        "advantage_studies",
        ["project_id", "created_at", "id"],
    )


def downgrade() -> None:
    op.drop_table("advantage_studies")
