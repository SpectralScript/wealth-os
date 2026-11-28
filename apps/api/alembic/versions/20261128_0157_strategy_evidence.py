"""保存固定策略版本的实证复核历史。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0157"
down_revision = "20261125_0156"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "strategy_evidence_reviews",
        sa.Column(
            "strategy_version_id",
            sa.String(36),
            sa.ForeignKey("strategy_versions.id"),
            primary_key=True,
        ),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column(
            "project_id", sa.String(36), sa.ForeignKey("research_projects.id"), nullable=False
        ),
        sa.Column("artifact_id", sa.String(71), nullable=False),
        sa.Column("project_title", sa.String(160), nullable=False),
        sa.Column("assessment", sa.JSON(), nullable=False),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column("recorded_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("revision > 0", name="ck_strategy_evidence_revision_positive"),
    )


def downgrade() -> None:
    op.drop_table("strategy_evidence_reviews")
