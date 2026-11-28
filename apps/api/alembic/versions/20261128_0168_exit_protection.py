"""在冻结持有研究下保存退出实验和独立重新参与。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0168"
down_revision = "20261128_0167"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "protection_studies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "project_id", sa.String(36), sa.ForeignKey("research_projects.id"), nullable=False
        ),
        sa.Column("holding_id", sa.String(36), sa.ForeignKey("holding_studies.id"), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("parent_fingerprint", sa.String(64), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True)),
        sa.Column("evidence_id", sa.String(36)),
        sa.Column("origin", sa.String(24)),
        sa.Column("fingerprint", sa.String(64)),
        sa.Column("packet", sa.JSON()),
        sa.Column("report", sa.JSON()),
        sa.UniqueConstraint("holding_id", "request_key", name="uq_protection_study_request"),
        sa.ForeignKeyConstraint(
            ["project_id", "evidence_id"],
            ["research_evidence.project_id", "research_evidence.id"],
            name="fk_protection_study_evidence",
        ),
    )
    op.create_index("ix_protection_study_holding_id", "protection_studies", ["holding_id", "id"])
    op.create_table(
        "protection_reentries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "protection_id", sa.String(36), sa.ForeignKey("protection_studies.id"), nullable=False
        ),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("arm", sa.String(64), nullable=False),
        sa.Column(
            "new_study_id", sa.String(36), sa.ForeignKey("holding_studies.id"), nullable=False
        ),
        sa.Column(
            "evidence_id", sa.String(36), sa.ForeignKey("research_evidence.id"), nullable=False
        ),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("protection_id", "case_id", "arm", name="uq_protection_reentry_exit"),
    )


def downgrade() -> None:
    op.drop_table("protection_reentries")
    op.drop_table("protection_studies")
