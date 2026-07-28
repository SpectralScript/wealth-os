"""关联旧 DataJob 与数据产品 Pipeline

Revision ID: 20260724_0087
Revises: 20260724_0086
Create Date: 2026-07-24
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260724_0087"
down_revision: str | None = "20260724_0086"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("data_jobs") as batch_op:
        batch_op.add_column(sa.Column("pipeline_run_id", sa.String(36), nullable=True))
        batch_op.create_foreign_key(
            "fk_data_jobs_pipeline_run_id",
            "data_pipeline_runs",
            ["pipeline_run_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_unique_constraint(
            "uq_data_jobs_pipeline_run_id",
            ["pipeline_run_id"],
        )
        batch_op.create_index(
            "ix_data_jobs_pipeline_run_id",
            ["pipeline_run_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("data_jobs") as batch_op:
        batch_op.drop_index("ix_data_jobs_pipeline_run_id")
        batch_op.drop_constraint("uq_data_jobs_pipeline_run_id", type_="unique")
        batch_op.drop_constraint("fk_data_jobs_pipeline_run_id", type_="foreignkey")
        batch_op.drop_column("pipeline_run_id")
