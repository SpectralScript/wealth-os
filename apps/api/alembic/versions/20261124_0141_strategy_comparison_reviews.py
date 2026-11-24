"""保存本人策略比较的人工复核。"""

import sqlalchemy as sa

from alembic import op

revision = "20261124_0141"
down_revision = "20261124_0140"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "strategy_comparison_reviews",
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column(
            "baseline_run_id", sa.String(36), sa.ForeignKey("program_runs.id"), primary_key=True
        ),
        sa.Column(
            "variant_run_id", sa.String(36), sa.ForeignKey("program_runs.id"), primary_key=True
        ),
        sa.Column("comparison_hash", sa.String(71), nullable=False),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(1000), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("decision IN ('adopt', 'reject', 'watch')", name="decision_allowed"),
        sa.CheckConstraint("revision >= 1", name="revision_positive"),
    )


def downgrade() -> None:
    op.drop_table("strategy_comparison_reviews")
