"""保存人工研究结论版本和结构化事件候选。"""

import sqlalchemy as sa

from alembic import op

revision = "20261125_0149"
down_revision = "20261125_0148"
branch_labels = None
depends_on = None

REVIEW = (
    "(decision IS NULL AND reviewed_by IS NULL AND reviewed_at IS NULL AND review_reason IS NULL)"
    " OR (decision IN ('approved','rejected') AND decision IS NOT NULL AND reviewed_by IS NOT NULL"
    " AND reviewed_at IS NOT NULL AND review_reason IS NOT NULL)"
)
CURRENT = sa.text("decision = 'approved' AND superseded_by_id IS NULL AND invalidated_at IS NULL")


def _review_columns() -> list[sa.Column]:
    return [
        sa.Column("decision", sa.String(12)),
        sa.Column("review_reason", sa.Text()),
        sa.Column("reviewed_by", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
    ]


def upgrade() -> None:
    op.create_table(
        "research_conclusions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "project_id", sa.String(36), sa.ForeignKey("research_projects.id"), nullable=False
        ),
        sa.Column("series_id", sa.String(36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("predecessor_id", sa.String(36)),
        sa.Column("hypothesis_id", sa.String(36), nullable=False),
        sa.Column("evidence_ids", sa.JSON(), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("invalidation_condition", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        *_review_columns(),
        sa.Column("superseded_by_id", sa.String(36)),
        sa.Column("superseded_at", sa.DateTime(timezone=True)),
        sa.Column("invalidated_at", sa.DateTime(timezone=True)),
        sa.Column("invalidation_reason", sa.Text()),
        sa.UniqueConstraint("project_id", "id", name="uq_research_conclusion_project_id"),
        sa.UniqueConstraint("project_id", "request_key", name="uq_research_conclusion_request"),
        sa.UniqueConstraint("predecessor_id", name="uq_research_conclusion_successor"),
        sa.ForeignKeyConstraint(
            ["project_id", "hypothesis_id"],
            ["research_hypotheses.project_id", "research_hypotheses.id"],
            name="fk_research_conclusion_hypothesis",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "predecessor_id"],
            ["research_conclusions.project_id", "research_conclusions.id"],
            name="fk_research_conclusion_predecessor",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "superseded_by_id"],
            ["research_conclusions.project_id", "research_conclusions.id"],
            name="fk_research_conclusion_superseded_by",
        ),
        sa.CheckConstraint(REVIEW, name="ck_research_conclusion_review"),
    )
    op.create_index(
        "uq_research_conclusion_current",
        "research_conclusions",
        ["project_id", "series_id"],
        unique=True,
        postgresql_where=CURRENT,
        sqlite_where=CURRENT,
    )
    op.create_table(
        "research_event_candidates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "project_id", sa.String(36), sa.ForeignKey("research_projects.id"), nullable=False
        ),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("entities", sa.JSON(), nullable=False),
        sa.Column("published_on", sa.Date(), nullable=False),
        sa.Column("fact_ids", sa.JSON(), nullable=False),
        sa.Column("assessment", sa.Text()),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        *_review_columns(),
        sa.UniqueConstraint("project_id", "id", name="uq_research_event_project_id"),
        sa.UniqueConstraint("project_id", "request_key", name="uq_research_event_request"),
        sa.CheckConstraint(REVIEW, name="ck_research_event_review"),
    )


def downgrade() -> None:
    op.drop_table("research_event_candidates")
    op.drop_table("research_conclusions")
