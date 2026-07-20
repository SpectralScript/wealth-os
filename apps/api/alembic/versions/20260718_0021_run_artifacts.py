"""研究运行制品元数据

Revision ID: 20260718_0021
Revises: 20260718_0020
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0021"
down_revision: str | None = "20260718_0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "run_artifacts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("research_run_id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("storage_backend", sa.String(length=32), nullable=False),
        sa.Column("bucket", sa.String(length=160), nullable=False),
        sa.Column("object_key", sa.String(length=600), nullable=False),
        sa.Column("media_type", sa.String(length=120), nullable=False),
        sa.Column("content_encoding", sa.String(length=40), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["research_run_id"],
            ["research_runs.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("object_key"),
        sa.UniqueConstraint(
            "research_run_id",
            "kind",
            name="uq_run_artifacts_run_kind",
        ),
    )
    op.create_index("ix_run_artifacts_kind", "run_artifacts", ["kind"])
    op.create_index(
        "ix_run_artifacts_research_run_id",
        "run_artifacts",
        ["research_run_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_run_artifacts_research_run_id", table_name="run_artifacts")
    op.drop_index("ix_run_artifacts_kind", table_name="run_artifacts")
    op.drop_table("run_artifacts")
