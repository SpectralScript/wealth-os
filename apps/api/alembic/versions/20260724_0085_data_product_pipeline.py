"""增加数据产品、Pipeline、Snapshot 与 Release 元数据

Revision ID: 20260724_0085
Revises: 20260721_0084
Create Date: 2026-07-24
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260724_0085"
down_revision: str | None = "20260721_0084"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_product_specs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("code", sa.String(120), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("owner", sa.String(120), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("market", sa.String(40)),
        sa.Column("frequency", sa.String(40)),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("storage_kind", sa.String(40), nullable=False),
        sa.Column("schema_definition", sa.JSON(), nullable=False),
        sa.Column("primary_key", sa.JSON(), nullable=False),
        sa.Column("entity_keys", sa.JSON(), nullable=False),
        sa.Column("time_fields", sa.JSON(), nullable=False),
        sa.Column("retention_policy", sa.JSON(), nullable=False),
        sa.Column("quality_policy", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", "version", name="uq_data_product_specs_code_version"),
    )
    op.create_index(
        "ix_data_product_specs_code_status", "data_product_specs", ["code", "status"]
    )
    op.create_table(
        "data_source_policy_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("product_code", sa.String(120), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("provider_order", sa.JSON(), nullable=False),
        sa.Column("failure_policy", sa.JSON(), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "product_code",
            "version",
            name="uq_data_source_policy_versions_product_version",
        ),
    )
    op.create_index(
        "ix_data_source_policy_versions_product_code",
        "data_source_policy_versions",
        ["product_code"],
    )
    op.create_index(
        "ix_data_source_policy_versions_status",
        "data_source_policy_versions",
        ["status"],
    )
    op.create_table(
        "data_pipeline_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("product_code", sa.String(120), nullable=False),
        sa.Column(
            "product_spec_id",
            sa.String(36),
            sa.ForeignKey("data_product_specs.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "source_policy_id",
            sa.String(36),
            sa.ForeignKey("data_source_policy_versions.id", ondelete="RESTRICT"),
        ),
        sa.Column(
            "job_run_id",
            sa.String(36),
            sa.ForeignKey("job_runs.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "requested_by_user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("mode", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(128)),
        sa.Column("scope", sa.JSON(), nullable=False),
        sa.Column("release_alias", sa.String(80)),
        sa.Column("stats", sa.JSON(), nullable=False),
        sa.Column("error_code", sa.String(80)),
        sa.Column("error_message", sa.Text()),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "product_code",
            "idempotency_key",
            name="uq_data_pipeline_runs_product_idempotency",
        ),
    )
    op.create_index(
        "ix_data_pipeline_runs_product_created",
        "data_pipeline_runs",
        ["product_code", "created_at"],
    )
    for column in ("requested_by_user_id", "status"):
        op.create_index(f"ix_data_pipeline_runs_{column}", "data_pipeline_runs", [column])
    op.create_table(
        "data_pipeline_step_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "pipeline_run_id",
            sa.String(36),
            sa.ForeignKey("data_pipeline_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("step_code", sa.String(80), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("input_summary", sa.JSON(), nullable=False),
        sa.Column("output_summary", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text()),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "pipeline_run_id",
            "step_code",
            "attempt",
            name="uq_data_pipeline_step_runs_run_step_attempt",
        ),
    )
    op.create_index(
        "ix_data_pipeline_step_runs_pipeline_run_id",
        "data_pipeline_step_runs",
        ["pipeline_run_id"],
    )
    op.create_index(
        "ix_data_pipeline_step_runs_status", "data_pipeline_step_runs", ["status"]
    )
    op.create_table(
        "data_raw_objects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "pipeline_run_id",
            sa.String(36),
            sa.ForeignKey("data_pipeline_runs.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("provider_code", sa.String(80), nullable=False),
        sa.Column("object_key", sa.String(500), nullable=False, unique=True),
        sa.Column("storage_backend", sa.String(40), nullable=False),
        sa.Column("bucket", sa.String(160), nullable=False),
        sa.Column("media_type", sa.String(120), nullable=False),
        sa.Column("content_encoding", sa.String(40)),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("row_count", sa.Integer()),
        sa.Column("request_summary", sa.JSON(), nullable=False),
        sa.Column("complete", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("pipeline_run_id", "provider_code", "sha256"):
        op.create_index(f"ix_data_raw_objects_{column}", "data_raw_objects", [column])
    op.create_table(
        "canonical_partitions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "pipeline_run_id",
            sa.String(36),
            sa.ForeignKey("data_pipeline_runs.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("product_code", sa.String(120), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("partition_key", sa.JSON(), nullable=False),
        sa.Column("object_key", sa.String(500), nullable=False),
        sa.Column("storage_backend", sa.String(40), nullable=False),
        sa.Column("bucket", sa.String(160), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("schema_hash", sa.String(64), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("effective_start", sa.Date()),
        sa.Column("effective_end", sa.Date()),
        sa.Column("known_start", sa.DateTime(timezone=True)),
        sa.Column("known_end", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "product_code",
            "object_key",
            name="uq_canonical_partitions_product_object",
        ),
    )
    for column in ("pipeline_run_id", "product_code", "sha256", "status"):
        op.create_index(f"ix_canonical_partitions_{column}", "canonical_partitions", [column])
    op.create_table(
        "data_quality_check_results",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "pipeline_run_id",
            sa.String(36),
            sa.ForeignKey("data_pipeline_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "partition_id",
            sa.String(36),
            sa.ForeignKey("canonical_partitions.id", ondelete="CASCADE"),
        ),
        sa.Column("check_code", sa.String(100), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("severity", sa.String(24), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "pipeline_run_id",
            "check_code",
            name="uq_data_quality_check_results_run_check",
        ),
    )
    for column in ("pipeline_run_id", "partition_id", "status"):
        op.create_index(
            f"ix_data_quality_check_results_{column}",
            "data_quality_check_results",
            [column],
        )
    op.create_table(
        "dataset_snapshots",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("product_code", sa.String(120), nullable=False),
        sa.Column(
            "product_spec_id",
            sa.String(36),
            sa.ForeignKey("data_product_specs.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "source_policy_id",
            sa.String(36),
            sa.ForeignKey("data_source_policy_versions.id", ondelete="RESTRICT"),
        ),
        sa.Column(
            "pipeline_run_id",
            sa.String(36),
            sa.ForeignKey("data_pipeline_runs.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("quality_status", sa.String(32), nullable=False),
        sa.Column("manifest_object_key", sa.String(500), nullable=False, unique=True),
        sa.Column("manifest_sha256", sa.String(64), nullable=False),
        sa.Column("schema_hash", sa.String(64), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("effective_start", sa.Date()),
        sa.Column("effective_end", sa.Date()),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column(
            "created_by_user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_dataset_snapshots_product_created",
        "dataset_snapshots",
        ["product_code", "created_at"],
    )
    for column in ("status", "as_of", "quality_status"):
        op.create_index(f"ix_dataset_snapshots_{column}", "dataset_snapshots", [column])
    op.create_table(
        "dataset_snapshot_partitions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "snapshot_id",
            sa.String(36),
            sa.ForeignKey("dataset_snapshots.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "partition_id",
            sa.String(36),
            sa.ForeignKey("canonical_partitions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "snapshot_id",
            "partition_id",
            name="uq_dataset_snapshot_partitions_pair",
        ),
    )
    for column in ("snapshot_id", "partition_id"):
        op.create_index(
            f"ix_dataset_snapshot_partitions_{column}",
            "dataset_snapshot_partitions",
            [column],
        )
    op.create_table(
        "dataset_releases",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("product_code", sa.String(120), nullable=False),
        sa.Column("alias", sa.String(80), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column(
            "snapshot_id",
            sa.String(36),
            sa.ForeignKey("dataset_snapshots.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "released_by_user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "product_code",
            "alias",
            "generation",
            name="uq_dataset_releases_alias_generation",
        ),
    )
    op.create_index(
        "ix_dataset_releases_product_alias_created",
        "dataset_releases",
        ["product_code", "alias", "created_at"],
    )
    op.create_table(
        "data_outbox_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("aggregate_type", sa.String(80), nullable=False),
        sa.Column("aggregate_id", sa.String(36), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "attempt_count >= 0", name="ck_data_outbox_events_attempt_count"
        ),
    )
    op.create_index(
        "ix_data_outbox_events_aggregate_id", "data_outbox_events", ["aggregate_id"]
    )
    op.create_index(
        "ix_data_outbox_events_status_available",
        "data_outbox_events",
        ["status", "available_at"],
    )


def downgrade() -> None:
    for table in (
        "data_outbox_events",
        "dataset_releases",
        "dataset_snapshot_partitions",
        "dataset_snapshots",
        "data_quality_check_results",
        "canonical_partitions",
        "data_raw_objects",
        "data_pipeline_step_runs",
        "data_pipeline_runs",
        "data_source_policy_versions",
        "data_product_specs",
    ):
        op.drop_table(table)
