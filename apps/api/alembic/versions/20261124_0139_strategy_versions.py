"""登记本人策略版本的固定制品引用和可用状态。"""

import sqlalchemy as sa

from alembic import op

revision = "20261124_0139"
down_revision = "20261124_0138"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "strategy_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(63), nullable=False),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("artifact_id", sa.String(71), nullable=False),
        sa.Column("receipt", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "owner_user_id", "name", "version", name="uq_strategy_versions_owner_version"
        ),
    )


def downgrade() -> None:
    op.drop_table("strategy_versions")
