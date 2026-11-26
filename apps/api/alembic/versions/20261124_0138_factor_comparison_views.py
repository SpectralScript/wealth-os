"""保存绑定原制品的本人因子筛选视图。"""

import sqlalchemy as sa

from alembic import op

revision = "20261124_0138"
down_revision = "20261103_0137"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "factor_comparison_views",
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("left_run_id", sa.String(36), sa.ForeignKey("program_runs.id"), primary_key=True),
        sa.Column(
            "right_run_id", sa.String(36), sa.ForeignKey("program_runs.id"), primary_key=True
        ),
        sa.Column("left_manifest_hash", sa.String(71), nullable=False),
        sa.Column("right_manifest_hash", sa.String(71), nullable=False),
        sa.Column("metric_group", sa.String(16), nullable=False),
        sa.Column("available_only", sa.Boolean(), nullable=False),
        sa.Column("judgment", sa.String(16), nullable=False),
        sa.Column("note", sa.String(1000), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_factor_comparison_views_owner_updated",
        "factor_comparison_views",
        ["owner_user_id", "updated_at"],
    )


def downgrade() -> None:
    op.drop_table("factor_comparison_views")
