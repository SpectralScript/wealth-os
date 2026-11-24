"""冻结策略执行申请的计划与实际输入。"""

import sqlalchemy as sa

from alembic import op

revision = "20261124_0140"
down_revision = "20261124_0139"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "strategy_execution_applications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "strategy_version_id",
            sa.String(36),
            sa.ForeignKey("strategy_versions.id"),
            nullable=False,
        ),
        sa.Column("snapshot_hash", sa.String(71), nullable=False),
        sa.Column("plan_json", sa.Text(), nullable=False),
        sa.Column("snapshot_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "owner_user_id", "snapshot_hash", name="uq_strategy_application_owner_hash"
        ),
    )
    op.create_index(
        "ix_strategy_application_owner_id",
        "strategy_execution_applications",
        ["owner_user_id", "id"],
    )


def downgrade() -> None:
    op.drop_index("ix_strategy_application_owner_id", table_name="strategy_execution_applications")
    op.drop_table("strategy_execution_applications")
