"""建立自动化政策与编排运行事实

Revision ID: 20260729_0100
Revises: 20260729_0099
Create Date: 2026-07-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0100"
down_revision: str | None = "20260729_0099"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    _create_automation_policies()
    _create_data_runs()
    _create_run_partitions()
    _create_task_runs()
    _create_execution_attempts()
    _create_asset_check_run_reference()
    _create_guards()


def downgrade() -> None:
    _drop_guards()
    _drop_asset_check_run_reference()
    for table_name, indexes in (
        (
            "data_execution_attempts",
            (
                "uq_data_execution_attempts_active_task",
                "ix_data_execution_attempts_worker_id",
                "ix_data_execution_attempts_heartbeat_at",
                "ix_data_execution_attempts_lease_expires_at",
                "ix_data_execution_attempts_status",
                "ix_data_execution_attempts_task_run_id",
            ),
        ),
        (
            "data_task_runs",
            (
                "ix_data_task_runs_status",
                "ix_data_task_runs_run_partition_id",
                "ix_data_task_runs_run_id",
            ),
        ),
        (
            "run_partitions",
            (
                "ix_run_partitions_status",
                "ix_run_partitions_source_stream_id",
                "ix_run_partitions_source_id",
                "ix_run_partitions_selected_materialization_definition_id",
                "ix_run_partitions_run_id",
            ),
        ),
        (
            "data_runs",
            (
                "ix_data_runs_asset_created",
                "ix_data_runs_status",
                "ix_data_runs_parent_run_id",
                "ix_data_runs_quality_policy_version_id",
                "ix_data_runs_source_selection_policy_id",
                "ix_data_runs_data_contract_id",
                "ix_data_runs_data_asset_id",
            ),
        ),
        (
            "data_automation_policies",
            (
                "uq_data_automation_policies_operational_key",
                "ix_data_automation_policies_next_fire_at",
                "ix_data_automation_policies_status",
                "ix_data_automation_policies_quality_policy_version_id",
                "ix_data_automation_policies_source_selection_policy_id",
                "ix_data_automation_policies_data_contract_id",
                "ix_data_automation_policies_data_asset_id",
            ),
        ),
    ):
        for index_name in indexes:
            op.drop_index(index_name, table_name=table_name, schema=SCHEMA)
        op.drop_table(table_name, schema=SCHEMA)


def _create_automation_policies() -> None:
    op.create_table(
        "data_automation_policies",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("policy_key", sa.String(128), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("source_selection_policy_id", sa.String(36), nullable=False),
        sa.Column("quality_policy_version_id", sa.String(36), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column(
            "status",
            sa.String(24),
            server_default=sa.text("'draft'"),
            nullable=False,
        ),
        sa.Column("trigger_type", sa.String(24), nullable=False),
        sa.Column("trigger_config", sa.JSON(), nullable=False),
        sa.Column("selection_mode", sa.String(24), nullable=False),
        sa.Column("run_target", sa.String(32), nullable=False),
        sa.Column("scope_template", sa.JSON(), nullable=False),
        sa.Column("release_channel", sa.String(24)),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("overlap_policy", sa.String(24), nullable=False),
        sa.Column("catchup_policy", sa.JSON(), nullable=False),
        sa.Column("max_concurrent_runs", sa.Integer(), nullable=False),
        sa.Column("definition_hash", sa.String(71), nullable=False),
        sa.Column("created_by", sa.String(160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("next_fire_at", sa.DateTime(timezone=True)),
        sa.Column("last_fire_at", sa.DateTime(timezone=True)),
        sa.Column(
            "lock_version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "revision >= 1",
            name="ck_data_automation_policies_revision_positive",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'enabled', 'paused', 'disabled')",
            name="ck_data_automation_policies_status",
        ),
        sa.CheckConstraint(
            "trigger_type IN ('once', 'cron', 'interval', 'market_calendar', 'asset_release')",
            name="ck_data_automation_policies_trigger_type",
        ),
        sa.CheckConstraint(
            "selection_mode IN ('incremental', 'range', 'partitions', 'replay')",
            name="ck_data_automation_policies_selection_mode",
        ),
        sa.CheckConstraint(
            "run_target IN ('end_to_end', 'extract_only', 'materialize_only', "
            "'check_only', 'publish_existing')",
            name="ck_data_automation_policies_run_target",
        ),
        sa.CheckConstraint(
            "(run_target IN ('end_to_end', 'publish_existing') "
            "AND release_channel IN ('research', 'production')) "
            "OR (run_target NOT IN ('end_to_end', 'publish_existing') "
            "AND release_channel IS NULL)",
            name="ck_data_automation_policies_release_channel_target",
        ),
        sa.CheckConstraint(
            "priority BETWEEN -100 AND 100",
            name="ck_data_automation_policies_priority_range",
        ),
        sa.CheckConstraint(
            "overlap_policy IN ('skip', 'queue', 'coalesce', 'cancel_previous')",
            name="ck_data_automation_policies_overlap_policy",
        ),
        sa.CheckConstraint(
            "max_concurrent_runs BETWEEN 1 AND 32",
            name="ck_data_automation_policies_max_concurrent_runs_range",
        ),
        sa.CheckConstraint(
            "overlap_policy <> 'skip' OR max_concurrent_runs = 1",
            name="ck_data_automation_policies_skip_single_concurrency",
        ),
        sa.CheckConstraint(
            "lock_version >= 1",
            name="ck_data_automation_policies_lock_version_positive",
        ),
        sa.CheckConstraint(
            "updated_at >= created_at",
            name="ck_data_automation_policies_updated_time_order",
        ),
        sa.CheckConstraint(
            "(status = 'enabled' AND trigger_type = 'asset_release' "
            "AND next_fire_at IS NULL) "
            "OR (status = 'enabled' AND trigger_type <> 'asset_release' "
            "AND next_fire_at IS NOT NULL) "
            "OR (status <> 'enabled' AND next_fire_at IS NULL)",
            name="ck_data_automation_policies_next_fire_state",
        ),
        sa.CheckConstraint(
            "next_fire_at IS NULL OR last_fire_at IS NULL OR next_fire_at > last_fire_at",
            name="ck_data_automation_policies_fire_time_order",
        ),
        sa.ForeignKeyConstraint(
            ["data_asset_id"],
            [f"{SCHEMA}.data_assets.id"],
            name="fk_data_automation_policies_data_asset_id_data_assets",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [f"{SCHEMA}.data_contracts.id", f"{SCHEMA}.data_contracts.data_asset_id"],
            name="fk_data_automation_policies_contract_asset",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_selection_policy_id", "data_contract_id"],
            [
                f"{SCHEMA}.source_selection_policies.id",
                f"{SCHEMA}.source_selection_policies.data_contract_id",
            ],
            name="fk_data_automation_policies_source_policy_contract",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["quality_policy_version_id", "data_contract_id"],
            [
                f"{SCHEMA}.quality_policy_versions.id",
                f"{SCHEMA}.quality_policy_versions.data_contract_id",
            ],
            name="fk_data_automation_policies_quality_policy_contract",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "id",
            "revision",
            name="pk_data_automation_policies",
        ),
        sa.UniqueConstraint(
            "policy_key",
            "revision",
            name="uq_data_automation_policies_policy_key_revision",
        ),
        sa.UniqueConstraint(
            "id",
            "revision",
            "data_asset_id",
            "data_contract_id",
            "source_selection_policy_id",
            "quality_policy_version_id",
            name="uq_data_automation_policies_context",
        ),
        schema=SCHEMA,
    )
    _create_indexes(
        "data_automation_policies",
        (
            ("ix_data_automation_policies_data_asset_id", ("data_asset_id",)),
            ("ix_data_automation_policies_data_contract_id", ("data_contract_id",)),
            (
                "ix_data_automation_policies_source_selection_policy_id",
                ("source_selection_policy_id",),
            ),
            (
                "ix_data_automation_policies_quality_policy_version_id",
                ("quality_policy_version_id",),
            ),
            ("ix_data_automation_policies_status", ("status",)),
            ("ix_data_automation_policies_next_fire_at", ("next_fire_at",)),
        ),
    )
    op.create_index(
        "uq_data_automation_policies_operational_key",
        "data_automation_policies",
        ["policy_key"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status IN ('enabled', 'paused')"),
        sqlite_where=sa.text("status IN ('enabled', 'paused')"),
    )


def _create_data_runs() -> None:
    op.create_table(
        "data_runs",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("source_selection_policy_id", sa.String(36), nullable=False),
        sa.Column("quality_policy_version_id", sa.String(36), nullable=False),
        sa.Column("automation_policy_id", sa.String(36)),
        sa.Column("automation_policy_revision", sa.Integer()),
        sa.Column("firing_key", sa.String(256)),
        sa.Column("trigger_origin", sa.String(24), nullable=False),
        sa.Column("selection_mode", sa.String(24), nullable=False),
        sa.Column("run_target", sa.String(32), nullable=False),
        sa.Column("scope", sa.JSON(), nullable=False),
        sa.Column("scope_hash", sa.String(71), nullable=False),
        sa.Column("frozen_materializations", sa.JSON(), nullable=False),
        sa.Column("frozen_input_refs", sa.JSON(), nullable=False),
        sa.Column("idempotency_namespace", sa.String(256), nullable=False),
        sa.Column("idempotency_key", sa.String(256), nullable=False),
        sa.Column("request_hash", sa.String(71), nullable=False),
        sa.Column("parent_run_id", sa.String(36)),
        sa.Column(
            "status",
            sa.String(24),
            server_default=sa.text("'queued'"),
            nullable=False,
        ),
        sa.Column(
            "degraded",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("degradation_reasons", sa.JSON(), nullable=False),
        sa.Column("trigger_context", sa.JSON(), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("error_code", sa.String(40)),
        sa.Column("error_message", sa.String(4000)),
        sa.Column("requested_by", sa.String(160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column(
            "lock_version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "trigger_origin IN ('manual', 'automation')",
            name="ck_data_runs_trigger_origin",
        ),
        sa.CheckConstraint(
            "(trigger_origin = 'manual' AND automation_policy_id IS NULL "
            "AND automation_policy_revision IS NULL AND firing_key IS NULL) "
            "OR (trigger_origin = 'automation' AND automation_policy_id IS NOT NULL "
            "AND automation_policy_revision IS NOT NULL AND firing_key IS NOT NULL)",
            name="ck_data_runs_automation_context",
        ),
        sa.CheckConstraint(
            "selection_mode IN ('incremental', 'range', 'partitions', 'replay')",
            name="ck_data_runs_selection_mode",
        ),
        sa.CheckConstraint(
            "run_target IN ('end_to_end', 'extract_only', 'materialize_only', "
            "'check_only', 'publish_existing')",
            name="ck_data_runs_run_target",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'planning', 'waiting_quota', 'running', "
            "'validating', 'publishing', 'succeeded', 'failed', 'cancelled', "
            "'quality_blocked')",
            name="ck_data_runs_status",
        ),
        sa.CheckConstraint(
            "(degraded = false AND json_array_length(degradation_reasons) = 0) "
            "OR (degraded = true AND status = 'succeeded' "
            "AND json_array_length(degradation_reasons) > 0)",
            name="ck_data_runs_degraded_evidence",
        ),
        sa.CheckConstraint(
            "(status = 'failed' AND error_code IS NOT NULL "
            "AND error_code NOT IN ('cancelled', 'quality_blocked')) "
            "OR (status = 'cancelled' AND error_code = 'cancelled') "
            "OR (status = 'quality_blocked' AND error_code = 'quality_blocked') "
            "OR (status NOT IN ('failed', 'cancelled', 'quality_blocked') "
            "AND error_code IS NULL AND error_message IS NULL)",
            name="ck_data_runs_error_status",
        ),
        sa.CheckConstraint(
            "(status IN ('succeeded', 'failed', 'cancelled', 'quality_blocked') "
            "AND finished_at IS NOT NULL) "
            "OR (status NOT IN ('succeeded', 'failed', 'cancelled', "
            "'quality_blocked') AND finished_at IS NULL)",
            name="ck_data_runs_finished_status",
        ),
        sa.CheckConstraint(
            "status NOT IN ('planning', 'waiting_quota', 'running', 'validating', "
            "'publishing') OR started_at IS NOT NULL",
            name="ck_data_runs_started_status",
        ),
        sa.CheckConstraint(
            "parent_run_id IS NULL OR parent_run_id <> id",
            name="ck_data_runs_parent_not_self",
        ),
        sa.CheckConstraint(
            "json_array_length(frozen_materializations) > 0",
            name="ck_data_runs_frozen_materializations_non_empty",
        ),
        sa.CheckConstraint(
            "(selection_mode <> 'replay' "
            "AND run_target NOT IN "
            "('materialize_only', 'check_only', 'publish_existing')) "
            "OR json_array_length(frozen_input_refs) > 0",
            name="ck_data_runs_frozen_inputs_required",
        ),
        sa.CheckConstraint(
            "lock_version >= 1",
            name="ck_data_runs_lock_version_positive",
        ),
        sa.ForeignKeyConstraint(
            ["data_asset_id"],
            [f"{SCHEMA}.data_assets.id"],
            name="fk_data_runs_data_asset_id_data_assets",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [f"{SCHEMA}.data_contracts.id", f"{SCHEMA}.data_contracts.data_asset_id"],
            name="fk_data_runs_contract_asset",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_selection_policy_id", "data_contract_id"],
            [
                f"{SCHEMA}.source_selection_policies.id",
                f"{SCHEMA}.source_selection_policies.data_contract_id",
            ],
            name="fk_data_runs_source_policy_contract",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["quality_policy_version_id", "data_contract_id"],
            [
                f"{SCHEMA}.quality_policy_versions.id",
                f"{SCHEMA}.quality_policy_versions.data_contract_id",
            ],
            name="fk_data_runs_quality_policy_contract",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            [
                "automation_policy_id",
                "automation_policy_revision",
                "data_asset_id",
                "data_contract_id",
                "source_selection_policy_id",
                "quality_policy_version_id",
            ],
            [
                f"{SCHEMA}.data_automation_policies.id",
                f"{SCHEMA}.data_automation_policies.revision",
                f"{SCHEMA}.data_automation_policies.data_asset_id",
                f"{SCHEMA}.data_automation_policies.data_contract_id",
                f"{SCHEMA}.data_automation_policies.source_selection_policy_id",
                f"{SCHEMA}.data_automation_policies.quality_policy_version_id",
            ],
            name="fk_data_runs_automation_context",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["parent_run_id", "data_asset_id"],
            [f"{SCHEMA}.data_runs.id", f"{SCHEMA}.data_runs.data_asset_id"],
            name="fk_data_runs_parent_asset",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_data_runs"),
        sa.UniqueConstraint(
            "id",
            "data_asset_id",
            name="uq_data_runs_id_data_asset_id",
        ),
        sa.UniqueConstraint(
            "id",
            "data_contract_id",
            "source_selection_policy_id",
            name="uq_data_runs_context",
        ),
        sa.UniqueConstraint(
            "id",
            "data_asset_id",
            "data_contract_id",
            "quality_policy_version_id",
            name="uq_data_runs_quality_context",
        ),
        sa.UniqueConstraint(
            "idempotency_namespace",
            "idempotency_key",
            name="uq_data_runs_idempotency_namespace_idempotency_key",
        ),
        schema=SCHEMA,
    )
    _create_indexes(
        "data_runs",
        (
            ("ix_data_runs_data_asset_id", ("data_asset_id",)),
            ("ix_data_runs_data_contract_id", ("data_contract_id",)),
            (
                "ix_data_runs_source_selection_policy_id",
                ("source_selection_policy_id",),
            ),
            (
                "ix_data_runs_quality_policy_version_id",
                ("quality_policy_version_id",),
            ),
            ("ix_data_runs_parent_run_id", ("parent_run_id",)),
            ("ix_data_runs_status", ("status",)),
            ("ix_data_runs_asset_created", ("data_asset_id", "created_at")),
        ),
    )


def _create_run_partitions() -> None:
    op.create_table(
        "run_partitions",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("source_selection_policy_id", sa.String(36), nullable=False),
        sa.Column("logical_partition_key", sa.String(2000), nullable=False),
        sa.Column("partition_key", sa.JSON(), nullable=False),
        sa.Column("partition_key_hash", sa.String(71), nullable=False),
        sa.Column("scope", sa.JSON(), nullable=False),
        sa.Column("scope_hash", sa.String(71), nullable=False),
        sa.Column(
            "status",
            sa.String(24),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("selected_policy_entry_priority", sa.Integer()),
        sa.Column("selected_materialization_definition_id", sa.String(36)),
        sa.Column("source_id", sa.String(36)),
        sa.Column("source_stream_id", sa.String(36)),
        sa.Column("checkpoint", sa.JSON(), nullable=False),
        sa.Column(
            "checkpoint_version",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("checkpoint_hash", sa.String(71)),
        sa.Column("checkpoint_committed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "raw_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "row_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "byte_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("error_code", sa.String(40)),
        sa.Column("error_message", sa.String(4000)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column(
            "lock_version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'succeeded', 'failed', 'cancelled', "
            "'skipped', 'quality_blocked')",
            name="ck_run_partitions_status",
        ),
        sa.CheckConstraint(
            "(selected_policy_entry_priority IS NULL "
            "AND selected_materialization_definition_id IS NULL AND source_id IS NULL) "
            "OR (selected_policy_entry_priority IS NOT NULL "
            "AND selected_materialization_definition_id IS NOT NULL "
            "AND source_id IS NOT NULL)",
            name="ck_run_partitions_selection_context",
        ),
        sa.CheckConstraint(
            "source_stream_id IS NULL OR source_id IS NOT NULL",
            name="ck_run_partitions_stream_requires_source",
        ),
        sa.CheckConstraint(
            "status NOT IN ('running', 'succeeded', 'quality_blocked') "
            "OR selected_policy_entry_priority IS NOT NULL",
            name="ck_run_partitions_executed_selection",
        ),
        sa.CheckConstraint(
            "(checkpoint_version = 0 AND checkpoint_hash IS NULL "
            "AND checkpoint_committed_at IS NULL) "
            "OR (checkpoint_version >= 1 AND checkpoint_hash IS NOT NULL "
            "AND checkpoint_committed_at IS NOT NULL)",
            name="ck_run_partitions_checkpoint_evidence",
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name="ck_run_partitions_attempt_count_non_negative",
        ),
        sa.CheckConstraint(
            "raw_count >= 0",
            name="ck_run_partitions_raw_count_non_negative",
        ),
        sa.CheckConstraint(
            "row_count >= 0",
            name="ck_run_partitions_row_count_non_negative",
        ),
        sa.CheckConstraint(
            "byte_count >= 0",
            name="ck_run_partitions_byte_count_non_negative",
        ),
        sa.CheckConstraint(
            "(status = 'failed' AND error_code IS NOT NULL "
            "AND error_code NOT IN ('cancelled', 'quality_blocked')) "
            "OR (status = 'cancelled' AND error_code = 'cancelled') "
            "OR (status = 'quality_blocked' AND error_code = 'quality_blocked') "
            "OR (status IN ('pending', 'running', 'succeeded', 'skipped') "
            "AND error_code IS NULL)",
            name="ck_run_partitions_error_status",
        ),
        sa.CheckConstraint(
            "(status IN ('succeeded', 'failed', 'cancelled', 'skipped', "
            "'quality_blocked') AND finished_at IS NOT NULL) "
            "OR (status IN ('pending', 'running') AND finished_at IS NULL)",
            name="ck_run_partitions_finished_status",
        ),
        sa.CheckConstraint(
            "status <> 'running' OR started_at IS NOT NULL",
            name="ck_run_partitions_started_status",
        ),
        sa.CheckConstraint(
            "lock_version >= 1",
            name="ck_run_partitions_lock_version_positive",
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "data_contract_id", "source_selection_policy_id"],
            [
                f"{SCHEMA}.data_runs.id",
                f"{SCHEMA}.data_runs.data_contract_id",
                f"{SCHEMA}.data_runs.source_selection_policy_id",
            ],
            name="fk_run_partitions_run_context",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_selection_policy_id", "selected_policy_entry_priority"],
            [
                f"{SCHEMA}.source_selection_policy_entries.source_selection_policy_id",
                f"{SCHEMA}.source_selection_policy_entries.priority",
            ],
            name="fk_run_partitions_selected_policy_entry",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["selected_materialization_definition_id", "data_contract_id"],
            [
                f"{SCHEMA}.materialization_definitions.id",
                f"{SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_run_partitions_definition_contract",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            [f"{SCHEMA}.data_sources.id"],
            name="fk_run_partitions_source_id_data_sources",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [f"{SCHEMA}.source_streams.id", f"{SCHEMA}.source_streams.source_id"],
            name="fk_run_partitions_source_stream",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_run_partitions"),
        sa.UniqueConstraint(
            "id",
            "run_id",
            name="uq_run_partitions_id_run_id",
        ),
        sa.UniqueConstraint(
            "run_id",
            "partition_key_hash",
            name="uq_run_partitions_run_id_partition_key_hash",
        ),
        schema=SCHEMA,
    )
    _create_indexes(
        "run_partitions",
        (
            ("ix_run_partitions_run_id", ("run_id",)),
            (
                "ix_run_partitions_selected_materialization_definition_id",
                ("selected_materialization_definition_id",),
            ),
            ("ix_run_partitions_source_id", ("source_id",)),
            ("ix_run_partitions_source_stream_id", ("source_stream_id",)),
            ("ix_run_partitions_status", ("status",)),
        ),
    )


def _create_task_runs() -> None:
    op.create_table(
        "data_task_runs",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("run_partition_id", sa.String(36)),
        sa.Column("task_key", sa.String(160), nullable=False),
        sa.Column("task_kind", sa.String(40), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(256), nullable=False),
        sa.Column("dependency_keys", sa.JSON(), nullable=False),
        sa.Column("input_refs", sa.JSON(), nullable=False),
        sa.Column("output_refs", sa.JSON(), nullable=False),
        sa.Column("checkpoint", sa.JSON(), nullable=False),
        sa.Column(
            "checkpoint_version",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("checkpoint_hash", sa.String(71)),
        sa.Column("checkpoint_committed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "status",
            sa.String(24),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("error_code", sa.String(40)),
        sa.Column("error_message", sa.String(4000)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("next_retry_at", sa.DateTime(timezone=True)),
        sa.Column(
            "lock_version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "sequence >= 1",
            name="ck_data_task_runs_sequence_positive",
        ),
        sa.CheckConstraint(
            "task_kind IN ('resolve_contract', 'resolve_source_selection', "
            "'plan_partitions', 'acquire_quota', 'extract_raw', 'commit_raw', "
            "'transform', 'run_asset_checks', 'commit_canonical', "
            "'assemble_snapshot', 'publish_asset_release', 'rebuild_projection', "
            "'advance_watermark')",
            name="ck_data_task_runs_task_kind",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'ready', 'running', 'waiting_retry', "
            "'succeeded', 'failed', 'cancelled', 'skipped')",
            name="ck_data_task_runs_status",
        ),
        sa.CheckConstraint(
            "(checkpoint_version = 0 AND checkpoint_hash IS NULL "
            "AND checkpoint_committed_at IS NULL) "
            "OR (checkpoint_version >= 1 AND checkpoint_hash IS NOT NULL "
            "AND checkpoint_committed_at IS NOT NULL)",
            name="ck_data_task_runs_checkpoint_evidence",
        ),
        sa.CheckConstraint(
            "(status = 'failed' AND error_code IS NOT NULL "
            "AND error_code <> 'cancelled') "
            "OR (status = 'cancelled' AND error_code = 'cancelled') "
            "OR (status NOT IN ('failed', 'cancelled') "
            "AND error_code IS NULL AND error_message IS NULL)",
            name="ck_data_task_runs_error_status",
        ),
        sa.CheckConstraint(
            "(status IN ('succeeded', 'failed', 'cancelled', 'skipped') "
            "AND finished_at IS NOT NULL) "
            "OR (status NOT IN ('succeeded', 'failed', 'cancelled', 'skipped') "
            "AND finished_at IS NULL)",
            name="ck_data_task_runs_finished_status",
        ),
        sa.CheckConstraint(
            "status NOT IN ('running', 'waiting_retry') OR started_at IS NOT NULL",
            name="ck_data_task_runs_started_status",
        ),
        sa.CheckConstraint(
            "(status = 'waiting_retry' AND next_retry_at IS NOT NULL) "
            "OR (status <> 'waiting_retry' AND next_retry_at IS NULL)",
            name="ck_data_task_runs_retry_status",
        ),
        sa.CheckConstraint(
            "lock_version >= 1",
            name="ck_data_task_runs_lock_version_positive",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            [f"{SCHEMA}.data_runs.id"],
            name="fk_data_task_runs_run_id_data_runs",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_partition_id", "run_id"],
            [f"{SCHEMA}.run_partitions.id", f"{SCHEMA}.run_partitions.run_id"],
            name="fk_data_task_runs_partition_run",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_data_task_runs"),
        sa.UniqueConstraint(
            "run_id",
            "task_key",
            name="uq_data_task_runs_run_id_task_key",
        ),
        sa.UniqueConstraint(
            "run_id",
            "sequence",
            name="uq_data_task_runs_run_id_sequence",
        ),
        sa.UniqueConstraint(
            "run_id",
            "idempotency_key",
            name="uq_data_task_runs_run_id_idempotency_key",
        ),
        schema=SCHEMA,
    )
    _create_indexes(
        "data_task_runs",
        (
            ("ix_data_task_runs_run_id", ("run_id",)),
            ("ix_data_task_runs_run_partition_id", ("run_partition_id",)),
            ("ix_data_task_runs_status", ("status",)),
        ),
    )


def _create_execution_attempts() -> None:
    op.create_table(
        "data_execution_attempts",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("task_run_id", sa.String(36), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(24),
            server_default=sa.text("'claimed'"),
            nullable=False,
        ),
        sa.Column("queue_name", sa.String(160), nullable=False),
        sa.Column("worker_id", sa.String(160), nullable=False),
        sa.Column("lease_token_hash", sa.String(71), nullable=False),
        sa.Column("lease_acquired_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("exit_code", sa.Integer()),
        sa.Column("exit_reason", sa.String(1000)),
        sa.Column("error_code", sa.String(40)),
        sa.Column("error_message", sa.String(4000)),
        sa.Column("resource_usage", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "lock_version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "attempt_number >= 1",
            name="ck_data_execution_attempts_attempt_number_positive",
        ),
        sa.CheckConstraint(
            "status IN ('claimed', 'running', 'succeeded', 'failed', "
            "'cancelled', 'timed_out', 'lease_expired')",
            name="ck_data_execution_attempts_status",
        ),
        sa.CheckConstraint(
            "lease_expires_at > lease_acquired_at",
            name="ck_data_execution_attempts_lease_time_order",
        ),
        sa.CheckConstraint(
            "heartbeat_at >= lease_acquired_at",
            name="ck_data_execution_attempts_heartbeat_time_order",
        ),
        sa.CheckConstraint(
            "heartbeat_at <= lease_expires_at",
            name="ck_data_execution_attempts_heartbeat_before_expiry",
        ),
        sa.CheckConstraint(
            "started_at IS NULL OR started_at >= lease_acquired_at",
            name="ck_data_execution_attempts_started_time_order",
        ),
        sa.CheckConstraint(
            "(status IN ('succeeded', 'failed', 'cancelled', 'timed_out', "
            "'lease_expired') AND finished_at IS NOT NULL) "
            "OR (status IN ('claimed', 'running') AND finished_at IS NULL)",
            name="ck_data_execution_attempts_finished_status",
        ),
        sa.CheckConstraint(
            "status <> 'running' OR started_at IS NOT NULL",
            name="ck_data_execution_attempts_started_status",
        ),
        sa.CheckConstraint(
            "(status = 'succeeded' AND exit_code = 0 AND error_code IS NULL) "
            "OR (status IN ('failed', 'timed_out', 'lease_expired') "
            "AND error_code IS NOT NULL) "
            "OR (status = 'cancelled' AND error_code = 'cancelled') "
            "OR (status IN ('claimed', 'running') AND exit_code IS NULL "
            "AND exit_reason IS NULL AND error_code IS NULL "
            "AND error_message IS NULL)",
            name="ck_data_execution_attempts_exit_status",
        ),
        sa.CheckConstraint(
            "lock_version >= 1",
            name="ck_data_execution_attempts_lock_version_positive",
        ),
        sa.ForeignKeyConstraint(
            ["task_run_id"],
            [f"{SCHEMA}.data_task_runs.id"],
            name="fk_data_execution_attempts_task_run_id_data_task_runs",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_data_execution_attempts"),
        sa.UniqueConstraint(
            "task_run_id",
            "attempt_number",
            name="uq_data_execution_attempts_task_run_id_attempt_number",
        ),
        schema=SCHEMA,
    )
    _create_indexes(
        "data_execution_attempts",
        (
            ("ix_data_execution_attempts_task_run_id", ("task_run_id",)),
            ("ix_data_execution_attempts_status", ("status",)),
            ("ix_data_execution_attempts_worker_id", ("worker_id",)),
            ("ix_data_execution_attempts_lease_expires_at", ("lease_expires_at",)),
            ("ix_data_execution_attempts_heartbeat_at", ("heartbeat_at",)),
        ),
    )
    op.create_index(
        "uq_data_execution_attempts_active_task",
        "data_execution_attempts",
        ["task_run_id"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status IN ('claimed', 'running')"),
        sqlite_where=sa.text("status IN ('claimed', 'running')"),
    )


def _create_indexes(
    table_name: str,
    indexes: tuple[tuple[str, tuple[str, ...]], ...],
) -> None:
    for index_name, columns in indexes:
        op.create_index(
            index_name,
            table_name,
            list(columns),
            schema=SCHEMA,
        )


def _create_asset_check_run_reference() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.create_foreign_key(
            "fk_asset_check_results_run_context",
            "asset_check_results",
            "data_runs",
            [
                "run_id",
                "data_asset_id",
                "data_contract_id",
                "quality_policy_version_id",
            ],
            [
                "id",
                "data_asset_id",
                "data_contract_id",
                "quality_policy_version_id",
            ],
            source_schema=SCHEMA,
            referent_schema=SCHEMA,
            ondelete="RESTRICT",
        )
        return
    op.execute(
        """
        CREATE TRIGGER trg_asset_check_results_run_exists_insert
        BEFORE INSERT ON asset_check_results
        WHEN NOT EXISTS (
            SELECT 1 FROM data_runs
            WHERE id = NEW.run_id
              AND data_asset_id = NEW.data_asset_id
              AND data_contract_id = NEW.data_contract_id
              AND quality_policy_version_id = NEW.quality_policy_version_id
        )
        BEGIN
            SELECT RAISE(ABORT, 'AssetCheckResult.run_id 必须引用实际 DataRun');
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_asset_check_results_run_exists_update
        BEFORE UPDATE OF run_id ON asset_check_results
        WHEN NOT EXISTS (
            SELECT 1 FROM data_runs
            WHERE id = NEW.run_id
              AND data_asset_id = NEW.data_asset_id
              AND data_contract_id = NEW.data_contract_id
              AND quality_policy_version_id = NEW.quality_policy_version_id
        )
        BEGIN
            SELECT RAISE(ABORT, 'AssetCheckResult.run_id 必须引用实际 DataRun');
        END
        """
    )


def _drop_asset_check_run_reference() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint(
            "fk_asset_check_results_run_context",
            "asset_check_results",
            schema=SCHEMA,
            type_="foreignkey",
        )
        return
    op.execute("DROP TRIGGER IF EXISTS trg_asset_check_results_run_exists_update")
    op.execute("DROP TRIGGER IF EXISTS trg_asset_check_results_run_exists_insert")


def _create_guards() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _create_postgresql_guards()
    else:
        _create_sqlite_guards()


def _drop_guards() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table_name, trigger_name in (
            ("data_execution_attempts", "trg_data_execution_attempts_protect"),
            ("data_task_runs", "trg_data_task_runs_protect"),
            ("run_partitions", "trg_run_partitions_protect"),
            ("data_runs", "trg_data_runs_protect"),
            ("data_automation_policies", "trg_data_automation_policies_protect"),
        ):
            op.execute(f"DROP TRIGGER IF EXISTS {trigger_name} ON {SCHEMA}.{table_name}")
        for function_name in (
            "protect_data_execution_attempt",
            "protect_data_task_run",
            "protect_run_partition",
            "protect_data_run",
            "protect_data_automation_policy",
        ):
            op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.{function_name}()")
        return
    for trigger_name in _SQLITE_GUARD_NAMES:
        op.execute(f"DROP TRIGGER IF EXISTS {trigger_name}")


def _create_postgresql_guards() -> None:
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.protect_data_automation_policy()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                IF OLD.status <> 'draft' THEN
                    RAISE EXCEPTION
                        '已启用或归档的 AutomationPolicy revision 不可删除';
                END IF;
                RETURN OLD;
            END IF;
            IF NEW.id IS DISTINCT FROM OLD.id
                OR NEW.revision IS DISTINCT FROM OLD.revision
                OR NEW.policy_key IS DISTINCT FROM OLD.policy_key
                OR NEW.data_asset_id IS DISTINCT FROM OLD.data_asset_id
                OR NEW.data_contract_id IS DISTINCT FROM OLD.data_contract_id
                OR NEW.source_selection_policy_id
                    IS DISTINCT FROM OLD.source_selection_policy_id
                OR NEW.quality_policy_version_id
                    IS DISTINCT FROM OLD.quality_policy_version_id
                OR NEW.created_by IS DISTINCT FROM OLD.created_by
                OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
                RAISE EXCEPTION
                    'AutomationPolicy revision 的身份、契约和创建证据不可修改';
            END IF;
            IF OLD.status = 'disabled' THEN
                RAISE EXCEPTION 'disabled AutomationPolicy revision 不可再修改';
            END IF;
            IF NOT (OLD.status = 'draft' AND NEW.status = 'draft')
                AND (
                    to_jsonb(NEW)
                        - ARRAY[
                            'status', 'next_fire_at', 'last_fire_at',
                            'updated_at', 'lock_version'
                        ]
                ) IS DISTINCT FROM (
                    to_jsonb(OLD)
                        - ARRAY[
                            'status', 'next_fire_at', 'last_fire_at',
                            'updated_at', 'lock_version'
                        ]
                ) THEN
                RAISE EXCEPTION
                    'AutomationPolicy 启用后配置冻结；修改必须创建新 revision';
            END IF;
            IF NEW.status <> OLD.status AND NOT (
                (OLD.status = 'draft' AND NEW.status IN ('enabled', 'disabled'))
                OR (OLD.status = 'enabled'
                    AND NEW.status IN ('paused', 'disabled'))
                OR (OLD.status = 'paused'
                    AND NEW.status IN ('enabled', 'disabled'))
            ) THEN
                RAISE EXCEPTION 'AutomationPolicy 状态转移不合法';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_data_automation_policies_protect
        BEFORE UPDATE OR DELETE ON {SCHEMA}.data_automation_policies
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.protect_data_automation_policy()
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.protect_data_run()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'DataRun 是审计事实，不可删除';
            END IF;
            IF (
                to_jsonb(NEW)
                    - ARRAY[
                        'status', 'degraded', 'degradation_reasons', 'summary',
                        'error_code', 'error_message', 'started_at', 'finished_at',
                        'lock_version'
                    ]
            ) IS DISTINCT FROM (
                to_jsonb(OLD)
                    - ARRAY[
                        'status', 'degraded', 'degradation_reasons', 'summary',
                        'error_code', 'error_message', 'started_at', 'finished_at',
                        'lock_version'
                    ]
            ) THEN
                RAISE EXCEPTION
                    'DataRun 的定义、输入、范围、触发和幂等证据不可修改';
            END IF;
            IF OLD.status IN ('succeeded', 'failed', 'cancelled', 'quality_blocked')
                THEN RAISE EXCEPTION '终态 DataRun 不可重开或改写';
            END IF;
            IF NEW.status = OLD.status AND (
                to_jsonb(NEW) - ARRAY['summary', 'lock_version']
            ) IS DISTINCT FROM (
                to_jsonb(OLD) - ARRAY['summary', 'lock_version']
            ) THEN
                RAISE EXCEPTION 'DataRun 同状态更新只能推进汇总和乐观锁';
            END IF;
            IF NEW.status <> OLD.status AND NOT (
                (OLD.status = 'queued'
                    AND NEW.status IN ('planning', 'failed', 'cancelled'))
                OR (OLD.status = 'planning'
                    AND NEW.status IN (
                        'waiting_quota', 'running', 'failed', 'cancelled'
                    ))
                OR (OLD.status = 'waiting_quota'
                    AND NEW.status IN ('running', 'failed', 'cancelled'))
                OR (OLD.status = 'running'
                    AND NEW.status IN ('validating', 'failed', 'cancelled'))
                OR (OLD.status = 'validating'
                    AND NEW.status IN (
                        'publishing', 'quality_blocked', 'failed', 'cancelled'
                    ))
                OR (OLD.status = 'publishing'
                    AND NEW.status IN ('succeeded', 'failed', 'cancelled'))
            ) THEN
                RAISE EXCEPTION 'DataRun 状态转移不合法';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_data_runs_protect
        BEFORE UPDATE OR DELETE ON {SCHEMA}.data_runs
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.protect_data_run()
        """
    )
    _create_postgresql_partition_guard()
    _create_postgresql_task_guard()
    _create_postgresql_attempt_guard()


def _create_postgresql_partition_guard() -> None:
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.protect_run_partition()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'RunPartition 是运行事实，不可删除';
            END IF;
            IF (
                to_jsonb(NEW)
                    - ARRAY[
                        'status', 'selected_policy_entry_priority',
                        'selected_materialization_definition_id', 'source_id',
                        'source_stream_id', 'checkpoint', 'checkpoint_version',
                        'checkpoint_hash', 'checkpoint_committed_at',
                        'attempt_count', 'raw_count', 'row_count', 'byte_count',
                        'error_code', 'error_message', 'started_at', 'finished_at',
                        'lock_version'
                    ]
            ) IS DISTINCT FROM (
                to_jsonb(OLD)
                    - ARRAY[
                        'status', 'selected_policy_entry_priority',
                        'selected_materialization_definition_id', 'source_id',
                        'source_stream_id', 'checkpoint', 'checkpoint_version',
                        'checkpoint_hash', 'checkpoint_committed_at',
                        'attempt_count', 'raw_count', 'row_count', 'byte_count',
                        'error_code', 'error_message', 'started_at', 'finished_at',
                        'lock_version'
                    ]
            ) THEN
                RAISE EXCEPTION
                    'RunPartition 的 Run、范围和逻辑分区身份不可修改';
            END IF;
            IF OLD.status IN (
                'succeeded', 'failed', 'cancelled', 'skipped', 'quality_blocked'
            ) THEN
                RAISE EXCEPTION '终态 RunPartition 不可重开或改写';
            END IF;
            IF OLD.selected_policy_entry_priority IS NOT NULL
                AND (
                    NEW.selected_policy_entry_priority
                        IS DISTINCT FROM OLD.selected_policy_entry_priority
                    OR NEW.selected_materialization_definition_id
                        IS DISTINCT FROM OLD.selected_materialization_definition_id
                    OR NEW.source_id IS DISTINCT FROM OLD.source_id
                    OR NEW.source_stream_id IS DISTINCT FROM OLD.source_stream_id
                ) THEN
                RAISE EXCEPTION 'RunPartition 的来源选择只能冻结一次';
            END IF;
            IF (
                NEW.checkpoint::jsonb IS DISTINCT FROM OLD.checkpoint::jsonb
                OR NEW.checkpoint_version IS DISTINCT FROM OLD.checkpoint_version
                OR NEW.checkpoint_hash IS DISTINCT FROM OLD.checkpoint_hash
                OR NEW.checkpoint_committed_at
                    IS DISTINCT FROM OLD.checkpoint_committed_at
            ) AND (
                OLD.status <> 'running'
                OR NEW.checkpoint_version <> OLD.checkpoint_version + 1
                OR NEW.checkpoint_hash IS NULL
                OR NEW.checkpoint_committed_at IS NULL
                OR (NEW.checkpoint ->> 'version')::integer
                    <> NEW.checkpoint_version
                OR COALESCE(
                    json_array_length(
                        NEW.checkpoint -> 'committed_evidence_refs'
                    ),
                    0
                ) = 0
                OR (
                    OLD.checkpoint_version = 0
                    AND NEW.checkpoint ->> 'previous_checkpoint_hash' IS NOT NULL
                )
                OR (
                    OLD.checkpoint_version > 0
                    AND NEW.checkpoint ->> 'previous_checkpoint_hash'
                        IS DISTINCT FROM OLD.checkpoint_hash
                )
                OR (
                    OLD.checkpoint_committed_at IS NOT NULL
                    AND NEW.checkpoint_committed_at < OLD.checkpoint_committed_at
                )
            ) THEN
                RAISE EXCEPTION
                    'RunPartition checkpoint 必须在 running 状态携带持久化证据严格加一';
            END IF;
            IF NEW.status <> OLD.status AND NOT (
                (OLD.status = 'pending'
                    AND NEW.status IN ('running', 'failed', 'cancelled', 'skipped'))
                OR (OLD.status = 'running'
                    AND NEW.status IN (
                        'succeeded', 'failed', 'cancelled', 'quality_blocked'
                    ))
            ) THEN
                RAISE EXCEPTION 'RunPartition 状态转移不合法';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_run_partitions_protect
        BEFORE UPDATE OR DELETE ON {SCHEMA}.run_partitions
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.protect_run_partition()
        """
    )


def _create_postgresql_task_guard() -> None:
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.protect_data_task_run()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'TaskRun 是运行事实，不可删除';
            END IF;
            IF (
                to_jsonb(NEW)
                    - ARRAY[
                        'status', 'output_refs', 'checkpoint', 'checkpoint_version',
                        'checkpoint_hash', 'checkpoint_committed_at', 'error_code',
                        'error_message', 'started_at', 'finished_at', 'next_retry_at',
                        'lock_version'
                    ]
            ) IS DISTINCT FROM (
                to_jsonb(OLD)
                    - ARRAY[
                        'status', 'output_refs', 'checkpoint', 'checkpoint_version',
                        'checkpoint_hash', 'checkpoint_committed_at', 'error_code',
                        'error_message', 'started_at', 'finished_at', 'next_retry_at',
                        'lock_version'
                    ]
            ) THEN
                RAISE EXCEPTION
                    'TaskRun 的逻辑身份、依赖、输入和幂等键不可修改';
            END IF;
            IF OLD.status IN ('succeeded', 'failed', 'cancelled', 'skipped') THEN
                RAISE EXCEPTION '终态 TaskRun 不可重开或改写';
            END IF;
            IF (
                NEW.checkpoint::jsonb IS DISTINCT FROM OLD.checkpoint::jsonb
                OR NEW.checkpoint_version IS DISTINCT FROM OLD.checkpoint_version
                OR NEW.checkpoint_hash IS DISTINCT FROM OLD.checkpoint_hash
                OR NEW.checkpoint_committed_at
                    IS DISTINCT FROM OLD.checkpoint_committed_at
            ) AND (
                OLD.status <> 'running'
                OR NEW.checkpoint_version <> OLD.checkpoint_version + 1
                OR NEW.checkpoint_hash IS NULL
                OR NEW.checkpoint_committed_at IS NULL
                OR (NEW.checkpoint ->> 'version')::integer
                    <> NEW.checkpoint_version
                OR COALESCE(
                    json_array_length(
                        NEW.checkpoint -> 'committed_evidence_refs'
                    ),
                    0
                ) = 0
                OR (
                    OLD.checkpoint_version = 0
                    AND NEW.checkpoint ->> 'previous_checkpoint_hash' IS NOT NULL
                )
                OR (
                    OLD.checkpoint_version > 0
                    AND NEW.checkpoint ->> 'previous_checkpoint_hash'
                        IS DISTINCT FROM OLD.checkpoint_hash
                )
                OR (
                    OLD.checkpoint_committed_at IS NOT NULL
                    AND NEW.checkpoint_committed_at < OLD.checkpoint_committed_at
                )
            ) THEN
                RAISE EXCEPTION
                    'TaskRun checkpoint 必须在 running 状态携带持久化证据严格加一';
            END IF;
            IF NEW.status <> OLD.status AND NOT (
                (OLD.status = 'pending'
                    AND NEW.status IN ('ready', 'cancelled', 'skipped'))
                OR (OLD.status = 'ready'
                    AND NEW.status IN ('running', 'cancelled', 'skipped'))
                OR (OLD.status = 'running'
                    AND NEW.status IN (
                        'waiting_retry', 'succeeded', 'failed', 'cancelled'
                    ))
                OR (OLD.status = 'waiting_retry'
                    AND NEW.status IN ('ready', 'failed', 'cancelled'))
            ) THEN
                RAISE EXCEPTION 'TaskRun 状态转移不合法';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_data_task_runs_protect
        BEFORE UPDATE OR DELETE ON {SCHEMA}.data_task_runs
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.protect_data_task_run()
        """
    )


def _create_postgresql_attempt_guard() -> None:
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.protect_data_execution_attempt()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'ExecutionAttempt 是追加事实，不可删除';
            END IF;
            IF (
                to_jsonb(NEW)
                    - ARRAY[
                        'status', 'lease_expires_at', 'heartbeat_at', 'started_at',
                        'finished_at', 'exit_code', 'exit_reason', 'error_code',
                        'error_message', 'resource_usage', 'lock_version'
                    ]
            ) IS DISTINCT FROM (
                to_jsonb(OLD)
                    - ARRAY[
                        'status', 'lease_expires_at', 'heartbeat_at', 'started_at',
                        'finished_at', 'exit_code', 'exit_reason', 'error_code',
                        'error_message', 'resource_usage', 'lock_version'
                    ]
            ) THEN
                RAISE EXCEPTION
                    'ExecutionAttempt 的任务、编号、Worker 和领取证据不可修改';
            END IF;
            IF OLD.status IN (
                'succeeded', 'failed', 'cancelled', 'timed_out', 'lease_expired'
            ) THEN
                RAISE EXCEPTION '终态 ExecutionAttempt 不可重开或改写';
            END IF;
            IF (
                NEW.heartbeat_at IS DISTINCT FROM OLD.heartbeat_at
                OR NEW.lease_expires_at IS DISTINCT FROM OLD.lease_expires_at
            ) AND (
                NEW.heartbeat_at IS NOT DISTINCT FROM OLD.heartbeat_at
                OR NEW.lease_expires_at IS NOT DISTINCT FROM OLD.lease_expires_at
                OR NEW.heartbeat_at <= OLD.heartbeat_at
                OR NEW.heartbeat_at >= OLD.lease_expires_at
            ) THEN
                RAISE EXCEPTION
                    'heartbeat 与 lease 必须原子前进，已到期 lease 不可续租';
            END IF;
            IF NEW.status <> OLD.status AND NOT (
                (OLD.status = 'claimed'
                    AND NEW.status IN ('running', 'cancelled', 'lease_expired'))
                OR (OLD.status = 'running'
                    AND NEW.status IN (
                        'succeeded', 'failed', 'cancelled',
                        'timed_out', 'lease_expired'
                    ))
            ) THEN
                RAISE EXCEPTION 'ExecutionAttempt 状态转移不合法';
            END IF;
            IF NEW.status = 'lease_expired'
                AND NEW.finished_at < OLD.lease_expires_at THEN
                RAISE EXCEPTION 'lease 尚未到期，不能提前标记过期';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_data_execution_attempts_protect
        BEFORE UPDATE OR DELETE ON {SCHEMA}.data_execution_attempts
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.protect_data_execution_attempt()
        """
    )


_SQLITE_GUARD_NAMES = (
    "trg_data_automation_policies_protect",
    "trg_data_automation_policies_no_published_delete",
    "trg_data_runs_protect",
    "trg_data_runs_no_delete",
    "trg_run_partitions_protect",
    "trg_run_partitions_no_delete",
    "trg_data_task_runs_protect",
    "trg_data_task_runs_no_delete",
    "trg_data_execution_attempts_protect",
    "trg_data_execution_attempts_no_delete",
)


def _create_sqlite_guards() -> None:
    op.execute(
        """
        CREATE TRIGGER trg_data_automation_policies_protect
        BEFORE UPDATE ON data_automation_policies
        WHEN NEW.id IS NOT OLD.id
          OR NEW.revision IS NOT OLD.revision
          OR NEW.policy_key IS NOT OLD.policy_key
          OR NEW.data_asset_id IS NOT OLD.data_asset_id
          OR NEW.data_contract_id IS NOT OLD.data_contract_id
          OR NEW.source_selection_policy_id IS NOT OLD.source_selection_policy_id
          OR NEW.quality_policy_version_id IS NOT OLD.quality_policy_version_id
          OR NEW.created_by IS NOT OLD.created_by
          OR NEW.created_at IS NOT OLD.created_at
          OR OLD.status = 'disabled'
          OR (
              NOT (OLD.status = 'draft' AND NEW.status = 'draft')
              AND (
                  NEW.name IS NOT OLD.name
                  OR NEW.trigger_type IS NOT OLD.trigger_type
                  OR NEW.trigger_config IS NOT OLD.trigger_config
                  OR NEW.selection_mode IS NOT OLD.selection_mode
                  OR NEW.run_target IS NOT OLD.run_target
                  OR NEW.scope_template IS NOT OLD.scope_template
                  OR NEW.release_channel IS NOT OLD.release_channel
                  OR NEW.priority IS NOT OLD.priority
                  OR NEW.overlap_policy IS NOT OLD.overlap_policy
                  OR NEW.catchup_policy IS NOT OLD.catchup_policy
                  OR NEW.max_concurrent_runs IS NOT OLD.max_concurrent_runs
                  OR NEW.definition_hash IS NOT OLD.definition_hash
              )
          )
          OR (
              NEW.status <> OLD.status
              AND NOT (
                  (OLD.status = 'draft'
                      AND NEW.status IN ('enabled', 'disabled'))
                  OR (OLD.status = 'enabled'
                      AND NEW.status IN ('paused', 'disabled'))
                  OR (OLD.status = 'paused'
                      AND NEW.status IN ('enabled', 'disabled'))
              )
          )
        BEGIN
            SELECT RAISE(
                ABORT,
                'AutomationPolicy revision 不可改写或状态转移不合法'
            );
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_data_automation_policies_no_published_delete
        BEFORE DELETE ON data_automation_policies
        WHEN OLD.status <> 'draft'
        BEGIN
            SELECT RAISE(
                ABORT,
                '已启用或归档的 AutomationPolicy revision 不可删除'
            );
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_data_runs_protect
        BEFORE UPDATE ON data_runs
        WHEN NEW.id IS NOT OLD.id
          OR NEW.data_asset_id IS NOT OLD.data_asset_id
          OR NEW.data_contract_id IS NOT OLD.data_contract_id
          OR NEW.source_selection_policy_id IS NOT OLD.source_selection_policy_id
          OR NEW.quality_policy_version_id IS NOT OLD.quality_policy_version_id
          OR NEW.automation_policy_id IS NOT OLD.automation_policy_id
          OR NEW.automation_policy_revision IS NOT OLD.automation_policy_revision
          OR NEW.firing_key IS NOT OLD.firing_key
          OR NEW.trigger_origin IS NOT OLD.trigger_origin
          OR NEW.selection_mode IS NOT OLD.selection_mode
          OR NEW.run_target IS NOT OLD.run_target
          OR NEW.scope IS NOT OLD.scope
          OR NEW.scope_hash IS NOT OLD.scope_hash
          OR NEW.frozen_materializations IS NOT OLD.frozen_materializations
          OR NEW.frozen_input_refs IS NOT OLD.frozen_input_refs
          OR NEW.idempotency_namespace IS NOT OLD.idempotency_namespace
          OR NEW.idempotency_key IS NOT OLD.idempotency_key
          OR NEW.request_hash IS NOT OLD.request_hash
          OR NEW.parent_run_id IS NOT OLD.parent_run_id
          OR NEW.trigger_context IS NOT OLD.trigger_context
          OR NEW.requested_by IS NOT OLD.requested_by
          OR NEW.created_at IS NOT OLD.created_at
          OR OLD.status IN (
              'succeeded', 'failed', 'cancelled', 'quality_blocked'
          )
          OR (
              NEW.status = OLD.status
              AND (
                  NEW.degraded IS NOT OLD.degraded
                  OR NEW.degradation_reasons IS NOT OLD.degradation_reasons
                  OR NEW.error_code IS NOT OLD.error_code
                  OR NEW.error_message IS NOT OLD.error_message
                  OR NEW.started_at IS NOT OLD.started_at
                  OR NEW.finished_at IS NOT OLD.finished_at
              )
          )
          OR (
              NEW.status <> OLD.status
              AND NOT (
                  (OLD.status = 'queued'
                      AND NEW.status IN ('planning', 'failed', 'cancelled'))
                  OR (OLD.status = 'planning'
                      AND NEW.status IN (
                          'waiting_quota', 'running', 'failed', 'cancelled'
                      ))
                  OR (OLD.status = 'waiting_quota'
                      AND NEW.status IN ('running', 'failed', 'cancelled'))
                  OR (OLD.status = 'running'
                      AND NEW.status IN ('validating', 'failed', 'cancelled'))
                  OR (OLD.status = 'validating'
                      AND NEW.status IN (
                          'publishing', 'quality_blocked', 'failed', 'cancelled'
                      ))
                  OR (OLD.status = 'publishing'
                      AND NEW.status IN ('succeeded', 'failed', 'cancelled'))
              )
          )
        BEGIN
            SELECT RAISE(ABORT, 'DataRun 冻结上下文或状态转移不合法');
        END
        """
    )
    _create_sqlite_no_delete("data_runs", "trg_data_runs_no_delete", "DataRun")
    _create_sqlite_partition_guard()
    _create_sqlite_task_guard()
    _create_sqlite_attempt_guard()


def _create_sqlite_partition_guard() -> None:
    op.execute(
        """
        CREATE TRIGGER trg_run_partitions_protect
        BEFORE UPDATE ON run_partitions
        WHEN NEW.id IS NOT OLD.id
          OR NEW.run_id IS NOT OLD.run_id
          OR NEW.data_contract_id IS NOT OLD.data_contract_id
          OR NEW.source_selection_policy_id IS NOT OLD.source_selection_policy_id
          OR NEW.logical_partition_key IS NOT OLD.logical_partition_key
          OR NEW.partition_key IS NOT OLD.partition_key
          OR NEW.partition_key_hash IS NOT OLD.partition_key_hash
          OR NEW.scope IS NOT OLD.scope
          OR NEW.scope_hash IS NOT OLD.scope_hash
          OR NEW.created_at IS NOT OLD.created_at
          OR OLD.status IN (
              'succeeded', 'failed', 'cancelled', 'skipped', 'quality_blocked'
          )
          OR (
              OLD.selected_policy_entry_priority IS NOT NULL
              AND (
                  NEW.selected_policy_entry_priority
                      IS NOT OLD.selected_policy_entry_priority
                  OR NEW.selected_materialization_definition_id
                      IS NOT OLD.selected_materialization_definition_id
                  OR NEW.source_id IS NOT OLD.source_id
                  OR NEW.source_stream_id IS NOT OLD.source_stream_id
              )
          )
          OR (
              (
                  NEW.checkpoint IS NOT OLD.checkpoint
                  OR NEW.checkpoint_version IS NOT OLD.checkpoint_version
                  OR NEW.checkpoint_hash IS NOT OLD.checkpoint_hash
                  OR NEW.checkpoint_committed_at IS NOT OLD.checkpoint_committed_at
              )
              AND (
                  OLD.status <> 'running'
                  OR NEW.checkpoint_version <> OLD.checkpoint_version + 1
                  OR NEW.checkpoint_hash IS NULL
                  OR NEW.checkpoint_committed_at IS NULL
                  OR COALESCE(
                      CAST(json_extract(NEW.checkpoint, '$.version') AS INTEGER),
                      -1
                  ) <> NEW.checkpoint_version
                  OR COALESCE(
                      json_array_length(
                          json_extract(
                              NEW.checkpoint,
                              '$.committed_evidence_refs'
                          )
                      ),
                      0
                  ) = 0
                  OR (
                      OLD.checkpoint_version = 0
                      AND json_extract(
                          NEW.checkpoint,
                          '$.previous_checkpoint_hash'
                      ) IS NOT NULL
                  )
                  OR (
                      OLD.checkpoint_version > 0
                      AND json_extract(
                          NEW.checkpoint,
                          '$.previous_checkpoint_hash'
                      ) IS NOT OLD.checkpoint_hash
                  )
                  OR (
                      OLD.checkpoint_committed_at IS NOT NULL
                      AND NEW.checkpoint_committed_at
                          < OLD.checkpoint_committed_at
                  )
              )
          )
          OR (
              NEW.status <> OLD.status
              AND NOT (
                  (OLD.status = 'pending'
                      AND NEW.status IN (
                          'running', 'failed', 'cancelled', 'skipped'
                      ))
                  OR (OLD.status = 'running'
                      AND NEW.status IN (
                          'succeeded', 'failed', 'cancelled', 'quality_blocked'
                      ))
              )
          )
        BEGIN
            SELECT RAISE(
                ABORT,
                'RunPartition 冻结上下文、checkpoint 或状态转移不合法'
            );
        END
        """
    )
    _create_sqlite_no_delete(
        "run_partitions",
        "trg_run_partitions_no_delete",
        "RunPartition",
    )


def _create_sqlite_task_guard() -> None:
    op.execute(
        """
        CREATE TRIGGER trg_data_task_runs_protect
        BEFORE UPDATE ON data_task_runs
        WHEN NEW.id IS NOT OLD.id
          OR NEW.run_id IS NOT OLD.run_id
          OR NEW.run_partition_id IS NOT OLD.run_partition_id
          OR NEW.task_key IS NOT OLD.task_key
          OR NEW.task_kind IS NOT OLD.task_kind
          OR NEW.sequence IS NOT OLD.sequence
          OR NEW.idempotency_key IS NOT OLD.idempotency_key
          OR NEW.dependency_keys IS NOT OLD.dependency_keys
          OR NEW.input_refs IS NOT OLD.input_refs
          OR NEW.created_at IS NOT OLD.created_at
          OR OLD.status IN ('succeeded', 'failed', 'cancelled', 'skipped')
          OR (
              (
                  NEW.checkpoint IS NOT OLD.checkpoint
                  OR NEW.checkpoint_version IS NOT OLD.checkpoint_version
                  OR NEW.checkpoint_hash IS NOT OLD.checkpoint_hash
                  OR NEW.checkpoint_committed_at IS NOT OLD.checkpoint_committed_at
              )
              AND (
                  OLD.status <> 'running'
                  OR NEW.checkpoint_version <> OLD.checkpoint_version + 1
                  OR NEW.checkpoint_hash IS NULL
                  OR NEW.checkpoint_committed_at IS NULL
                  OR COALESCE(
                      CAST(json_extract(NEW.checkpoint, '$.version') AS INTEGER),
                      -1
                  ) <> NEW.checkpoint_version
                  OR COALESCE(
                      json_array_length(
                          json_extract(
                              NEW.checkpoint,
                              '$.committed_evidence_refs'
                          )
                      ),
                      0
                  ) = 0
                  OR (
                      OLD.checkpoint_version = 0
                      AND json_extract(
                          NEW.checkpoint,
                          '$.previous_checkpoint_hash'
                      ) IS NOT NULL
                  )
                  OR (
                      OLD.checkpoint_version > 0
                      AND json_extract(
                          NEW.checkpoint,
                          '$.previous_checkpoint_hash'
                      ) IS NOT OLD.checkpoint_hash
                  )
                  OR (
                      OLD.checkpoint_committed_at IS NOT NULL
                      AND NEW.checkpoint_committed_at
                          < OLD.checkpoint_committed_at
                  )
              )
          )
          OR (
              NEW.status <> OLD.status
              AND NOT (
                  (OLD.status = 'pending'
                      AND NEW.status IN ('ready', 'cancelled', 'skipped'))
                  OR (OLD.status = 'ready'
                      AND NEW.status IN ('running', 'cancelled', 'skipped'))
                  OR (OLD.status = 'running'
                      AND NEW.status IN (
                          'waiting_retry', 'succeeded', 'failed', 'cancelled'
                      ))
                  OR (OLD.status = 'waiting_retry'
                      AND NEW.status IN ('ready', 'failed', 'cancelled'))
              )
          )
        BEGIN
            SELECT RAISE(
                ABORT,
                'TaskRun 冻结上下文、checkpoint 或状态转移不合法'
            );
        END
        """
    )
    _create_sqlite_no_delete(
        "data_task_runs",
        "trg_data_task_runs_no_delete",
        "TaskRun",
    )


def _create_sqlite_attempt_guard() -> None:
    op.execute(
        """
        CREATE TRIGGER trg_data_execution_attempts_protect
        BEFORE UPDATE ON data_execution_attempts
        WHEN NEW.id IS NOT OLD.id
          OR NEW.task_run_id IS NOT OLD.task_run_id
          OR NEW.attempt_number IS NOT OLD.attempt_number
          OR NEW.queue_name IS NOT OLD.queue_name
          OR NEW.worker_id IS NOT OLD.worker_id
          OR NEW.lease_token_hash IS NOT OLD.lease_token_hash
          OR NEW.lease_acquired_at IS NOT OLD.lease_acquired_at
          OR NEW.created_at IS NOT OLD.created_at
          OR OLD.status IN (
              'succeeded', 'failed', 'cancelled', 'timed_out', 'lease_expired'
          )
          OR (
              (
                  NEW.heartbeat_at IS NOT OLD.heartbeat_at
                  OR NEW.lease_expires_at IS NOT OLD.lease_expires_at
              )
              AND (
                  NEW.heartbeat_at IS OLD.heartbeat_at
                  OR NEW.lease_expires_at IS OLD.lease_expires_at
                  OR NEW.heartbeat_at <= OLD.heartbeat_at
                  OR NEW.heartbeat_at >= OLD.lease_expires_at
              )
          )
          OR (
              NEW.status <> OLD.status
              AND NOT (
                  (OLD.status = 'claimed'
                      AND NEW.status IN (
                          'running', 'cancelled', 'lease_expired'
                      ))
                  OR (OLD.status = 'running'
                      AND NEW.status IN (
                          'succeeded', 'failed', 'cancelled',
                          'timed_out', 'lease_expired'
                      ))
              )
          )
          OR (
              NEW.status = 'lease_expired'
              AND NEW.finished_at < OLD.lease_expires_at
          )
        BEGIN
            SELECT RAISE(
                ABORT,
                'ExecutionAttempt 冻结身份、lease 或状态转移不合法'
            );
        END
        """
    )
    _create_sqlite_no_delete(
        "data_execution_attempts",
        "trg_data_execution_attempts_no_delete",
        "ExecutionAttempt",
    )


def _create_sqlite_no_delete(
    table_name: str,
    trigger_name: str,
    label: str,
) -> None:
    op.execute(
        f"""
        CREATE TRIGGER {trigger_name}
        BEFORE DELETE ON {table_name}
        BEGIN
            SELECT RAISE(ABORT, '{label} 是审计事实，不可删除');
        END
        """
    )
