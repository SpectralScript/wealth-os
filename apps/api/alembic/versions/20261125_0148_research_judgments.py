"""保存研究证据、可证伪假设及其版本链。"""

import sqlalchemy as sa

from alembic import op

revision = "20261125_0148"
down_revision = "20261125_0147"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("ix_research_reference_project_id", table_name="research_references")
    op.create_index(
        "ix_research_reference_project_id", "research_references", ["project_id", "id"], unique=True
    )
    op.create_table(
        "research_evidence",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "project_id", sa.String(36), sa.ForeignKey("research_projects.id"), nullable=False
        ),
        sa.Column("reference_id", sa.String(36), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("direction", sa.String(12), nullable=False),
        sa.Column("category", sa.String(12), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("effective_on", sa.Date()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "id", name="uq_research_evidence_project_id"),
        sa.UniqueConstraint("project_id", "request_key", name="uq_research_evidence_request"),
        sa.ForeignKeyConstraint(
            ["project_id", "reference_id"],
            ["research_references.project_id", "research_references.id"],
            name="fk_research_evidence_reference",
        ),
        sa.CheckConstraint(
            "direction IN ('support','oppose')", name="ck_research_evidence_direction"
        ),
        sa.CheckConstraint(
            "category IN ('fact','inference','opinion')", name="ck_research_evidence_category"
        ),
    )
    op.create_table(
        "research_hypotheses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "project_id", sa.String(36), sa.ForeignKey("research_projects.id"), nullable=False
        ),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("predecessor_id", sa.String(36)),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("falsification", sa.Text(), nullable=False),
        sa.Column("expires_on", sa.Date(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("basis_evidence_id", sa.String(36)),
        sa.Column("disposition", sa.String(12)),
        sa.Column("disposed_at", sa.DateTime(timezone=True)),
        sa.Column("disposal_evidence_id", sa.String(36)),
        sa.Column("disposal_reason", sa.Text()),
        sa.UniqueConstraint("project_id", "id", name="uq_research_hypothesis_project_id"),
        sa.UniqueConstraint("project_id", "request_key", name="uq_research_hypothesis_request"),
        sa.UniqueConstraint("predecessor_id", name="uq_research_hypothesis_successor"),
        sa.ForeignKeyConstraint(
            ["project_id", "predecessor_id"],
            ["research_hypotheses.project_id", "research_hypotheses.id"],
            name="fk_research_hypothesis_predecessor",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "basis_evidence_id"],
            ["research_evidence.project_id", "research_evidence.id"],
            name="fk_research_hypothesis_basis",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "disposal_evidence_id"],
            ["research_evidence.project_id", "research_evidence.id"],
            name="fk_research_hypothesis_disposal_evidence",
        ),
        sa.CheckConstraint(
            "(version = 1 AND predecessor_id IS NULL) OR "
            "(version > 1 AND predecessor_id IS NOT NULL)",
            name="ck_research_hypothesis_version",
        ),
        sa.CheckConstraint(
            "(disposition IS NULL AND disposed_at IS NULL AND disposal_reason IS NULL "
            "AND disposal_evidence_id IS NULL) OR "
            "(disposition IS NOT NULL AND disposition IN ('falsified','superseded') "
            "AND disposed_at IS NOT NULL AND disposal_reason IS NOT NULL "
            "AND disposal_evidence_id IS NOT NULL)",
            name="ck_research_hypothesis_disposition",
        ),
    )
    op.create_index(
        "ix_research_hypothesis_project_predecessor",
        "research_hypotheses",
        ["project_id", "predecessor_id"],
    )


def downgrade() -> None:
    op.drop_table("research_hypotheses")
    op.drop_table("research_evidence")
    op.drop_index("ix_research_reference_project_id", table_name="research_references")
    op.create_index("ix_research_reference_project_id", "research_references", ["project_id", "id"])
