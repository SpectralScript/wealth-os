"""登记日常研究、机会证据卡和独立处置历史。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0170"
down_revision = "20261128_0169"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_opportunities",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "project_id", sa.String(36), sa.ForeignKey("research_projects.id"), nullable=False
        ),
        sa.Column("hypothesis_id", sa.String(36), nullable=False),
        sa.Column("instrument_id", sa.String(36), sa.ForeignKey("instruments.id"), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(71), nullable=False),
        sa.Column("original", sa.JSON(), nullable=False),
        sa.Column("headline", sa.String(160), nullable=False),
        sa.Column("symbol", sa.String(16), nullable=False),
        sa.Column("primary", sa.String(8), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("holds_paper_slot", sa.Boolean(), nullable=False),
        sa.Column("paper_entry_identity", sa.String(160)),
        sa.Column("links", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "request_key", name="uq_opportunity_request"),
        sa.UniqueConstraint(
            "project_id",
            "hypothesis_id",
            "instrument_id",
            name="uq_opportunity_hypothesis_instrument",
        ),
        sa.UniqueConstraint(
            "owner_user_id", "paper_entry_identity", name="uq_opportunity_paper_entry"
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "hypothesis_id"],
            ["research_hypotheses.project_id", "research_hypotheses.id"],
            name="fk_opportunity_hypothesis",
        ),
    )
    op.create_index(
        "ix_opportunity_owner_time",
        "research_opportunities",
        ["owner_user_id", "updated_at", "id"],
    )
    op.create_index(
        "uq_opportunity_active_paper",
        "research_opportunities",
        ["owner_user_id", "instrument_id"],
        unique=True,
        sqlite_where=sa.text("holds_paper_slot"),
        postgresql_where=sa.text("holds_paper_slot"),
    )
    op.create_table(
        "research_opportunity_events",
        sa.Column(
            "opportunity_id",
            sa.String(36),
            sa.ForeignKey("research_opportunities.id"),
            primary_key=True,
        ),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(71), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint("opportunity_id", "request_key", name="uq_opportunity_event_key"),
    )
    op.create_table(
        "research_routine_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(71), nullable=False),
        sa.Column("phase", sa.String(16), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint("owner_user_id", "request_key", name="uq_research_routine_request"),
    )
    op.create_index(
        "ix_research_routine_period",
        "research_routine_entries",
        ["owner_user_id", "phase", "period_start", "recorded_at"],
    )


def downgrade() -> None:
    op.drop_table("research_routine_entries")
    op.drop_table("research_opportunity_events")
    op.drop_table("research_opportunities")
