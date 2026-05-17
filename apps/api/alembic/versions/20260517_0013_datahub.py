"""DataHub 基础表

Revision ID: 20260517_0013
Revises: 20260517_0012
Create Date: 2026-05-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260517_0013"
down_revision: str | None = "20260517_0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_provider_health",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider_code", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_code"),
    )
    op.create_index(
        op.f("ix_data_provider_health_provider_code"),
        "data_provider_health",
        ["provider_code"],
    )
    op.create_index(op.f("ix_data_provider_health_status"), "data_provider_health", ["status"])

    op.create_table(
        "data_jobs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("job_code", sa.String(length=120), nullable=False),
        sa.Column("provider_code", sa.String(length=80), nullable=False),
        sa.Column("dataset", sa.String(length=120), nullable=False),
        sa.Column("market", sa.String(length=40), nullable=True),
        sa.Column("symbols", sa.JSON(), nullable=False),
        sa.Column("job_type", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("records_fetched", sa.BigInteger(), nullable=False),
        sa.Column("records_inserted", sa.BigInteger(), nullable=False),
        sa.Column("records_updated", sa.BigInteger(), nullable=False),
        sa.Column("records_failed", sa.BigInteger(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("lineage", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_data_jobs_created_at"), "data_jobs", ["created_at"])
    op.create_index(op.f("ix_data_jobs_dataset"), "data_jobs", ["dataset"])
    op.create_index(op.f("ix_data_jobs_job_code"), "data_jobs", ["job_code"])
    op.create_index(op.f("ix_data_jobs_job_type"), "data_jobs", ["job_type"])
    op.create_index(op.f("ix_data_jobs_market"), "data_jobs", ["market"])
    op.create_index(op.f("ix_data_jobs_provider_code"), "data_jobs", ["provider_code"])
    op.create_index(op.f("ix_data_jobs_status"), "data_jobs", ["status"])

    op.create_table(
        "data_quality_issues",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("dataset", sa.String(length=120), nullable=False),
        sa.Column("provider_code", sa.String(length=80), nullable=True),
        sa.Column("market", sa.String(length=40), nullable=True),
        sa.Column("symbol", sa.String(length=40), nullable=True),
        sa.Column("issue_type", sa.String(length=80), nullable=False),
        sa.Column("severity", sa.String(length=40), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("resolved_by", sa.String(length=36), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["resolved_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_data_quality_issues_created_at"),
        "data_quality_issues",
        ["created_at"],
    )
    op.create_index(op.f("ix_data_quality_issues_dataset"), "data_quality_issues", ["dataset"])
    op.create_index(
        op.f("ix_data_quality_issues_issue_date"),
        "data_quality_issues",
        ["issue_date"],
    )
    op.create_index(
        op.f("ix_data_quality_issues_issue_type"),
        "data_quality_issues",
        ["issue_type"],
    )
    op.create_index(op.f("ix_data_quality_issues_market"), "data_quality_issues", ["market"])
    op.create_index(
        op.f("ix_data_quality_issues_provider_code"),
        "data_quality_issues",
        ["provider_code"],
    )
    op.create_index(
        op.f("ix_data_quality_issues_resolved_by"),
        "data_quality_issues",
        ["resolved_by"],
    )
    op.create_index(op.f("ix_data_quality_issues_severity"), "data_quality_issues", ["severity"])
    op.create_index(op.f("ix_data_quality_issues_status"), "data_quality_issues", ["status"])
    op.create_index(op.f("ix_data_quality_issues_symbol"), "data_quality_issues", ["symbol"])

    op.create_table(
        "data_lineage_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("job_id", sa.String(length=36), nullable=True),
        sa.Column("dataset", sa.String(length=120), nullable=False),
        sa.Column("source_provider", sa.String(length=80), nullable=False),
        sa.Column("source_ref", sa.JSON(), nullable=False),
        sa.Column("target_table", sa.String(length=120), nullable=False),
        sa.Column("target_ref", sa.JSON(), nullable=False),
        sa.Column("transform_version", sa.String(length=120), nullable=False),
        sa.Column("input_hash", sa.String(length=160), nullable=True),
        sa.Column("output_hash", sa.String(length=160), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["data_jobs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_data_lineage_events_created_at"),
        "data_lineage_events",
        ["created_at"],
    )
    op.create_index(op.f("ix_data_lineage_events_dataset"), "data_lineage_events", ["dataset"])
    op.create_index(op.f("ix_data_lineage_events_job_id"), "data_lineage_events", ["job_id"])
    op.create_index(
        op.f("ix_data_lineage_events_source_provider"),
        "data_lineage_events",
        ["source_provider"],
    )
    op.create_index(
        op.f("ix_data_lineage_events_target_table"),
        "data_lineage_events",
        ["target_table"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_data_lineage_events_target_table"), table_name="data_lineage_events")
    op.drop_index(op.f("ix_data_lineage_events_source_provider"), table_name="data_lineage_events")
    op.drop_index(op.f("ix_data_lineage_events_job_id"), table_name="data_lineage_events")
    op.drop_index(op.f("ix_data_lineage_events_dataset"), table_name="data_lineage_events")
    op.drop_index(op.f("ix_data_lineage_events_created_at"), table_name="data_lineage_events")
    op.drop_table("data_lineage_events")

    op.drop_index(op.f("ix_data_quality_issues_symbol"), table_name="data_quality_issues")
    op.drop_index(op.f("ix_data_quality_issues_status"), table_name="data_quality_issues")
    op.drop_index(op.f("ix_data_quality_issues_severity"), table_name="data_quality_issues")
    op.drop_index(op.f("ix_data_quality_issues_resolved_by"), table_name="data_quality_issues")
    op.drop_index(op.f("ix_data_quality_issues_provider_code"), table_name="data_quality_issues")
    op.drop_index(op.f("ix_data_quality_issues_market"), table_name="data_quality_issues")
    op.drop_index(op.f("ix_data_quality_issues_issue_type"), table_name="data_quality_issues")
    op.drop_index(op.f("ix_data_quality_issues_issue_date"), table_name="data_quality_issues")
    op.drop_index(op.f("ix_data_quality_issues_dataset"), table_name="data_quality_issues")
    op.drop_index(op.f("ix_data_quality_issues_created_at"), table_name="data_quality_issues")
    op.drop_table("data_quality_issues")

    op.drop_index(op.f("ix_data_jobs_status"), table_name="data_jobs")
    op.drop_index(op.f("ix_data_jobs_provider_code"), table_name="data_jobs")
    op.drop_index(op.f("ix_data_jobs_market"), table_name="data_jobs")
    op.drop_index(op.f("ix_data_jobs_job_type"), table_name="data_jobs")
    op.drop_index(op.f("ix_data_jobs_job_code"), table_name="data_jobs")
    op.drop_index(op.f("ix_data_jobs_dataset"), table_name="data_jobs")
    op.drop_index(op.f("ix_data_jobs_created_at"), table_name="data_jobs")
    op.drop_table("data_jobs")

    op.drop_index(op.f("ix_data_provider_health_status"), table_name="data_provider_health")
    op.drop_index(op.f("ix_data_provider_health_provider_code"), table_name="data_provider_health")
    op.drop_table("data_provider_health")
