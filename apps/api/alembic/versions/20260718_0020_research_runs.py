"""正式研究运行与任务关联

Revision ID: 20260718_0020
Revises: 20260717_0019
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0020"
down_revision: str | None = "20260717_0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "job_runs",
        sa.Column("domain_run_id", sa.String(length=36), nullable=True),
    )
    op.create_index("ix_job_runs_domain_run_id", "job_runs", ["domain_run_id"])

    op.create_table(
        "research_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("job_run_id", sa.String(length=36), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), nullable=False),
        sa.Column("run_type", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("engine", sa.String(length=80), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("universe", sa.JSON(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("data_items", sa.JSON(), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("dataset_snapshot_hash", sa.String(length=64), nullable=False),
        sa.Column("environment_hash", sa.String(length=64), nullable=False),
        sa.Column("result_hash", sa.String(length=64), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["job_run_id"],
            ["job_runs.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_run_id"),
    )
    for column in (
        "end_date",
        "job_run_id",
        "market",
        "owner_user_id",
        "review_status",
        "run_type",
        "start_date",
        "status",
    ):
        op.create_index(f"ix_research_runs_{column}", "research_runs", [column])


def downgrade() -> None:
    for column in (
        "status",
        "start_date",
        "run_type",
        "review_status",
        "owner_user_id",
        "market",
        "job_run_id",
        "end_date",
    ):
        op.drop_index(f"ix_research_runs_{column}", table_name="research_runs")
    op.drop_table("research_runs")
    op.drop_index("ix_job_runs_domain_run_id", table_name="job_runs")
    op.drop_column("job_runs", "domain_run_id")
