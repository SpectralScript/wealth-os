"""保存私有研究项目和可撤回的材料及原生结果引用。"""

import sqlalchemy as sa

from alembic import op

revision = "20261125_0147"
down_revision = "20261124_0146"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_projects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("focus", sa.String(160), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner_user_id", "request_key", name="uq_research_project_owner_key"),
    )
    op.create_index("ix_research_project_owner_id", "research_projects", ["owner_user_id", "id"])
    op.create_table(
        "research_references",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "project_id", sa.String(36), sa.ForeignKey("research_projects.id"), nullable=False
        ),
        sa.Column("reference_key", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("known_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column("state_updated_at", sa.DateTime(timezone=True)),
        sa.Column("uri", sa.String(1600)),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("program_runs.id")),
        sa.Column("operation", sa.String(40)),
        sa.Column("artifact_hash", sa.String(71)),
        sa.UniqueConstraint(
            "project_id", "reference_key", name="uq_research_reference_project_key"
        ),
        sa.CheckConstraint(
            "(kind = 'quant' AND run_id IS NOT NULL AND operation IS NOT NULL "
            "AND artifact_hash IS NOT NULL AND uri IS NULL) OR "
            "(kind IN ('zotero','obsidian') AND run_id IS NULL AND operation IS NULL "
            "AND artifact_hash IS NULL AND uri IS NOT NULL)",
            name="ck_research_reference_target",
        ),
        sa.CheckConstraint(
            "state IN ('unverified','available','unavailable','withdrawn')",
            name="ck_research_reference_state",
        ),
    )
    op.create_index("ix_research_reference_project_id", "research_references", ["project_id", "id"])


def downgrade() -> None:
    op.drop_table("research_references")
    op.drop_table("research_projects")
