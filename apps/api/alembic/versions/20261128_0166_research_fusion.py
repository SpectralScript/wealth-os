"""登记待验证问题、融合研究与盲审记录。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0166"
down_revision = "20261128_0165"
branch_labels = None
depends_on = None

EVIDENCE_CHECK = "ck_research_evidence_category"


def _evidence_category(expression: str) -> None:
    if op.get_context().dialect.name == "sqlite":
        with op.batch_alter_table("research_evidence") as batch:
            batch.drop_constraint(EVIDENCE_CHECK, type_="check")
            batch.create_check_constraint(EVIDENCE_CHECK, expression)
    else:
        op.drop_constraint(EVIDENCE_CHECK, "research_evidence", type_="check")
        op.create_check_constraint(EVIDENCE_CHECK, "research_evidence", expression)


def upgrade() -> None:
    _evidence_category("category IN ('fact','inference','opinion','question')")
    op.create_table(
        "fusion_studies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "project_id", sa.String(36), sa.ForeignKey("research_projects.id"), nullable=False
        ),
        sa.Column("hypothesis_id", sa.String(36), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("plan_hash", sa.String(64), nullable=False),
        sa.Column("plan", sa.JSON(), nullable=False),
        sa.Column("hypothesis_title", sa.String(160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sealed_at", sa.DateTime(timezone=True)),
        sa.Column("result_evidence_id", sa.String(36)),
        sa.Column("result_origin", sa.String(24)),
        sa.Column("fingerprint", sa.String(64)),
        sa.Column("packet", sa.JSON()),
        sa.Column("report", sa.JSON()),
        sa.UniqueConstraint("project_id", "request_key", name="uq_fusion_study_request"),
        sa.ForeignKeyConstraint(
            ["project_id", "hypothesis_id"],
            ["research_hypotheses.project_id", "research_hypotheses.id"],
            name="fk_fusion_study_hypothesis",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "result_evidence_id"],
            ["research_evidence.project_id", "research_evidence.id"],
            name="fk_fusion_study_result_evidence",
        ),
    )
    op.create_index("ix_fusion_study_project_id", "fusion_studies", ["project_id", "id"])
    op.create_table(
        "fusion_cases",
        sa.Column("study_id", sa.String(36), sa.ForeignKey("fusion_studies.id"), primary_key=True),
        sa.Column("case_id", sa.String(64), primary_key=True),
        sa.Column(
            "source_id", sa.String(36), sa.ForeignKey("research_evidence.id"), nullable=False
        ),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("judgment", sa.JSON()),
        sa.Column("recorded_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    if not op.get_context().as_sql and op.get_bind().scalar(
        sa.text("SELECT 1 FROM research_evidence WHERE category = 'question' LIMIT 1")
    ):
        raise ValueError("已有待验证问题，降级前须先保存这类研究记录。")
    op.drop_table("fusion_cases")
    op.drop_table("fusion_studies")
    _evidence_category("category IN ('fact','inference','opinion')")
