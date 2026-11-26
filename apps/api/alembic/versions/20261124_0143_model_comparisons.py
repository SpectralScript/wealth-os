"""保存本人模型开发验证的比较记录。"""

import sqlalchemy as sa

from alembic import op

revision = "20261124_0143"
down_revision = "20261124_0142"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "model_comparisons",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "baseline_validation_id",
            sa.String(36),
            sa.ForeignKey("program_runs.id"),
            nullable=False,
        ),
        sa.Column(
            "candidate_validation_id",
            sa.String(36),
            sa.ForeignKey("program_runs.id"),
            nullable=False,
        ),
        sa.Column("comparison_hash", sa.String(71), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "baseline_validation_id <> candidate_validation_id", name="ck_model_comparison_pair"
        ),
        sa.UniqueConstraint(
            "owner_user_id", "comparison_hash", name="uq_model_comparison_owner_hash"
        ),
    )
    op.create_index("ix_model_comparison_owner_id", "model_comparisons", ["owner_user_id", "id"])


def downgrade() -> None:
    op.drop_table("model_comparisons")
