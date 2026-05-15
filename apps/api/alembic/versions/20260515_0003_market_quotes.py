"""market quotes

Revision ID: 20260515_0003
Revises: 20260514_0002
Create Date: 2026-05-15
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260515_0003"
down_revision: str | None = "20260514_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_providers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("provider_type", sa.String(length=40), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_data_providers_code"), "data_providers", ["code"], unique=True)
    op.create_index(
        op.f("ix_data_providers_provider_type"),
        "data_providers",
        ["provider_type"],
        unique=False,
    )

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider_id", sa.String(length=36), nullable=False),
        sa.Column("job_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_path", sa.String(length=500), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["provider_id"], ["data_providers.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ingestion_jobs_job_type"), "ingestion_jobs", ["job_type"])
    op.create_index(op.f("ix_ingestion_jobs_provider_id"), "ingestion_jobs", ["provider_id"])
    op.create_index(op.f("ix_ingestion_jobs_status"), "ingestion_jobs", ["status"])

    op.create_table(
        "daily_bars",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider_id", sa.String(length=36), nullable=False),
        sa.Column("source_job_id", sa.String(length=36), nullable=True),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("open", sa.Numeric(18, 4), nullable=False),
        sa.Column("high", sa.Numeric(18, 4), nullable=False),
        sa.Column("low", sa.Numeric(18, 4), nullable=False),
        sa.Column("close", sa.Numeric(18, 4), nullable=False),
        sa.Column("volume", sa.BigInteger(), nullable=False),
        sa.Column("amount", sa.Numeric(24, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["provider_id"], ["data_providers.id"]),
        sa.ForeignKeyConstraint(["source_job_id"], ["ingestion_jobs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("market", "symbol", "trade_date", name="uq_daily_bars_identity"),
    )
    op.create_index(op.f("ix_daily_bars_market"), "daily_bars", ["market"])
    op.create_index(op.f("ix_daily_bars_provider_id"), "daily_bars", ["provider_id"])
    op.create_index(op.f("ix_daily_bars_source_job_id"), "daily_bars", ["source_job_id"])
    op.create_index(op.f("ix_daily_bars_symbol"), "daily_bars", ["symbol"])
    op.create_index(op.f("ix_daily_bars_trade_date"), "daily_bars", ["trade_date"])

    op.create_table(
        "data_quality_results",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("job_id", sa.String(length=36), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=True),
        sa.Column("symbol", sa.String(length=40), nullable=True),
        sa.Column("trade_date", sa.Date(), nullable=True),
        sa.Column("check_code", sa.String(length=80), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["ingestion_jobs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_data_quality_results_check_code"),
        "data_quality_results",
        ["check_code"],
    )
    op.create_index(op.f("ix_data_quality_results_job_id"), "data_quality_results", ["job_id"])
    op.create_index(op.f("ix_data_quality_results_market"), "data_quality_results", ["market"])
    op.create_index(
        op.f("ix_data_quality_results_severity"),
        "data_quality_results",
        ["severity"],
    )
    op.create_index(op.f("ix_data_quality_results_symbol"), "data_quality_results", ["symbol"])
    op.create_index(
        op.f("ix_data_quality_results_trade_date"),
        "data_quality_results",
        ["trade_date"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_data_quality_results_trade_date"), table_name="data_quality_results")
    op.drop_index(op.f("ix_data_quality_results_symbol"), table_name="data_quality_results")
    op.drop_index(op.f("ix_data_quality_results_severity"), table_name="data_quality_results")
    op.drop_index(op.f("ix_data_quality_results_market"), table_name="data_quality_results")
    op.drop_index(op.f("ix_data_quality_results_job_id"), table_name="data_quality_results")
    op.drop_index(op.f("ix_data_quality_results_check_code"), table_name="data_quality_results")
    op.drop_table("data_quality_results")
    op.drop_index(op.f("ix_daily_bars_trade_date"), table_name="daily_bars")
    op.drop_index(op.f("ix_daily_bars_symbol"), table_name="daily_bars")
    op.drop_index(op.f("ix_daily_bars_source_job_id"), table_name="daily_bars")
    op.drop_index(op.f("ix_daily_bars_provider_id"), table_name="daily_bars")
    op.drop_index(op.f("ix_daily_bars_market"), table_name="daily_bars")
    op.drop_table("daily_bars")
    op.drop_index(op.f("ix_ingestion_jobs_status"), table_name="ingestion_jobs")
    op.drop_index(op.f("ix_ingestion_jobs_provider_id"), table_name="ingestion_jobs")
    op.drop_index(op.f("ix_ingestion_jobs_job_type"), table_name="ingestion_jobs")
    op.drop_table("ingestion_jobs")
    op.drop_index(op.f("ix_data_providers_provider_type"), table_name="data_providers")
    op.drop_index(op.f("ix_data_providers_code"), table_name="data_providers")
    op.drop_table("data_providers")
