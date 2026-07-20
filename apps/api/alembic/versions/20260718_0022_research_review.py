"""研究质量门禁与人工复核

Revision ID: 20260718_0022
Revises: 20260718_0021
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0022"
down_revision: str | None = "20260718_0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # SQLite 不支持直接 ALTER TABLE 新增外键；batch 模式同时兼容本地
    # SQLite 与生产 PostgreSQL，并保留已有 research_runs 数据。
    with op.batch_alter_table("research_runs") as batch_op:
        batch_op.add_column(
            sa.Column(
                "review_version",
                sa.Integer(),
                nullable=False,
                server_default="0",
            ),
        )
        batch_op.add_column(
            sa.Column("review_note", sa.Text(), nullable=True),
        )
        batch_op.add_column(
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        )
        batch_op.add_column(
            sa.Column(
                "reviewed_by_user_id",
                sa.String(length=36),
                nullable=True,
            ),
        )
        batch_op.add_column(
            sa.Column(
                "quality_status",
                sa.String(length=32),
                nullable=False,
                server_default="unknown",
            ),
        )
        batch_op.add_column(
            sa.Column(
                "quality_findings",
                sa.JSON(),
                nullable=False,
                server_default="[]",
            ),
        )
        batch_op.create_foreign_key(
            "fk_research_runs_reviewed_by_user_id_users",
            "users",
            ["reviewed_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_research_runs_reviewed_by_user_id",
            ["reviewed_by_user_id"],
        )
        batch_op.create_index(
            "ix_research_runs_quality_status",
            ["quality_status"],
        )
        batch_op.alter_column("review_version", server_default=None)
        batch_op.alter_column("quality_status", server_default=None)
        batch_op.alter_column("quality_findings", server_default=None)


def downgrade() -> None:
    with op.batch_alter_table("research_runs") as batch_op:
        batch_op.drop_index("ix_research_runs_quality_status")
        batch_op.drop_index("ix_research_runs_reviewed_by_user_id")
        batch_op.drop_constraint(
            "fk_research_runs_reviewed_by_user_id_users",
            type_="foreignkey",
        )
        batch_op.drop_column("quality_findings")
        batch_op.drop_column("quality_status")
        batch_op.drop_column("reviewed_by_user_id")
        batch_op.drop_column("reviewed_at")
        batch_op.drop_column("review_note")
        batch_op.drop_column("review_version")
