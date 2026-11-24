"""保存本人策略周期计算计划。"""

import sqlalchemy as sa

from alembic import op

revision = "20261124_0145"
down_revision = "20261124_0144"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "automation_plans",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "application_id",
            sa.String(36),
            sa.ForeignKey("strategy_execution_applications.id"),
            nullable=False,
        ),
        sa.Column(
            "strategy_version_id",
            sa.String(36),
            sa.ForeignKey("strategy_versions.id"),
            nullable=False,
        ),
        sa.Column("application_hash", sa.String(71), nullable=False),
        sa.Column("spec_hash", sa.String(71), nullable=False),
        sa.Column("spec_json", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner_user_id", "spec_hash", name="uq_automation_plan_owner_spec"),
        sa.CheckConstraint("revision >= 1", name="ck_automation_plan_revision"),
    )
    op.create_index("ix_automation_plan_owner_id", "automation_plans", ["owner_user_id", "id"])


def downgrade() -> None:
    op.drop_table("automation_plans")
