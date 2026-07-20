"""版本化研究质量策略

Revision ID: 20260718_0024
Revises: 20260718_0023
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0024"
down_revision: str | None = "20260718_0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 已有运行保留其真实的旧版依赖检查语义，不伪装为新策略结果。
    with op.batch_alter_table("research_runs") as batch_op:
        batch_op.add_column(
            sa.Column(
                "quality_policy_version",
                sa.String(length=80),
                nullable=False,
                server_default="dependency-readiness-v0",
            ),
        )
        batch_op.add_column(
            sa.Column(
                "quality_policy_snapshot",
                sa.JSON(),
                nullable=False,
                server_default='{"policy_id":"dependency-readiness-v0"}',
            ),
        )
        batch_op.alter_column(
            "quality_policy_version",
            server_default=None,
        )
        batch_op.alter_column(
            "quality_policy_snapshot",
            server_default=None,
        )


def downgrade() -> None:
    with op.batch_alter_table("research_runs") as batch_op:
        batch_op.drop_column("quality_policy_snapshot")
        batch_op.drop_column("quality_policy_version")
