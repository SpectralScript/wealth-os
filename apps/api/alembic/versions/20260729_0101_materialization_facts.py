"""建立提取、内容寻址与 canonical 物化事实。

Revision ID: 20260729_0101
Revises: 20260729_0100
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0101"
down_revision: str | None = "20260729_0100"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    _create_raw_objects()
    _create_extraction_events()
    _create_asset_materializations()
    _isolate_legacy_sqlite_canonical_partitions()
    _create_canonical_partitions()
    _create_asset_check_materialization_reference()
    _create_guards()


def downgrade() -> None:
    _drop_guards()
    _drop_asset_check_materialization_reference()
    for table_name in (
        "canonical_partitions",
        "asset_materializations",
        "extraction_events",
        "raw_objects",
    ):
        op.drop_table(table_name, schema=SCHEMA)
    _restore_legacy_sqlite_canonical_partitions()


def _isolate_legacy_sqlite_canonical_partitions() -> None:
    """SQLite 无 schema，测试链需把待清除旧表移出目标物理名称。"""

    if op.get_bind().dialect.name == "sqlite":
        op.rename_table(
            "canonical_partitions",
            "legacy_canonical_partitions",
        )


def _restore_legacy_sqlite_canonical_partitions() -> None:
    if op.get_bind().dialect.name == "sqlite":
        op.rename_table(
            "legacy_canonical_partitions",
            "canonical_partitions",
        )


def _create_raw_objects() -> None:
    op.create_table(
        "raw_objects",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("sha256", sa.String(71), nullable=False),
        sa.Column("uri", sa.String(2000), nullable=False),
        sa.Column("media_type", sa.String(255), nullable=False),
        sa.Column("content_encoding", sa.String(40), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("retention_class", sa.String(24), nullable=False),
        sa.Column("schema_fingerprint", sa.String(71)),
        sa.Column("encryption_key_ref", sa.String(500)),
        sa.Column("retention_until", sa.DateTime(timezone=True)),
        sa.Column("legal_hold", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("byte_size >= 0", name="ck_raw_objects_byte_size_non_negative"),
        sa.CheckConstraint(
            "retention_class IN ('transient', 'standard', 'regulated', 'archive')",
            name="ck_raw_objects_retention_class",
        ),
        sa.CheckConstraint(
            "retention_until IS NULL OR retention_until > created_at",
            name="ck_raw_objects_retention_time_order",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_raw_objects"),
        sa.UniqueConstraint(
            "sha256",
            "media_type",
            "content_encoding",
            "retention_class",
            name="uq_raw_objects_content_identity",
        ),
        schema=SCHEMA,
    )


def _create_extraction_events() -> None:
    op.create_table(
        "extraction_events",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("task_run_id", sa.String(36), nullable=False),
        sa.Column("run_partition_id", sa.String(36), nullable=False),
        sa.Column("event_sequence", sa.Integer(), nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("source_stream_id", sa.String(36), nullable=False),
        sa.Column("raw_object_id", sa.String(36)),
        sa.Column("request_fingerprint", sa.String(71), nullable=False),
        sa.Column("request_summary", sa.JSON(), nullable=False),
        sa.Column("source_request_id", sa.String(256)),
        sa.Column("page_cursor", sa.JSON(), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_event_at", sa.DateTime(timezone=True)),
        sa.Column("protocol_status", sa.String(64)),
        sa.Column("completeness", sa.String(24), nullable=False),
        sa.Column("row_count", sa.Integer()),
        sa.Column("quota_evidence", sa.JSON(), nullable=False),
        sa.Column("rate_limit_evidence", sa.JSON(), nullable=False),
        sa.Column("result", sa.String(24), nullable=False),
        sa.Column("error_code", sa.String(40)),
        sa.Column("connector_code", sa.String(128), nullable=False),
        sa.Column("connector_revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_sequence >= 1",
            name="ck_extraction_events_event_sequence_positive",
        ),
        sa.CheckConstraint(
            "result IN ('succeeded', 'failed')",
            name="ck_extraction_events_result",
        ),
        sa.CheckConstraint(
            "completeness IN ('complete', 'partial', 'empty', 'unknown')",
            name="ck_extraction_events_completeness",
        ),
        sa.CheckConstraint(
            "row_count IS NULL OR row_count >= 0",
            name="ck_extraction_events_row_count_non_negative",
        ),
        sa.CheckConstraint(
            "responded_at >= requested_at",
            name="ck_extraction_events_response_time_order",
        ),
        sa.CheckConstraint(
            "created_at >= responded_at",
            name="ck_extraction_events_created_time_order",
        ),
        sa.CheckConstraint(
            "connector_revision >= 1",
            name="ck_extraction_events_connector_revision_positive",
        ),
        sa.CheckConstraint(
            "(result = 'succeeded' AND error_code IS NULL AND completeness <> 'unknown') "
            "OR (result = 'failed' AND error_code IS NOT NULL "
            "AND completeness = 'unknown')",
            name="ck_extraction_events_result_evidence",
        ),
        sa.CheckConstraint(
            "completeness <> 'empty' OR row_count IS NULL OR row_count = 0",
            name="ck_extraction_events_empty_row_count",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            [f"{SCHEMA}.data_runs.id"],
            name="fk_extraction_events_run_id_data_runs",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["task_run_id"],
            [f"{SCHEMA}.data_task_runs.id"],
            name="fk_extraction_events_task_run_id_data_task_runs",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_partition_id", "run_id"],
            [f"{SCHEMA}.run_partitions.id", f"{SCHEMA}.run_partitions.run_id"],
            name="fk_extraction_events_partition_run",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            [f"{SCHEMA}.data_sources.id"],
            name="fk_extraction_events_source_id_data_sources",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [f"{SCHEMA}.source_streams.id", f"{SCHEMA}.source_streams.source_id"],
            name="fk_extraction_events_source_stream",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["raw_object_id"],
            [f"{SCHEMA}.raw_objects.id"],
            name="fk_extraction_events_raw_object_id_raw_objects",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_extraction_events"),
        sa.UniqueConstraint(
            "task_run_id",
            "event_sequence",
            name="uq_extraction_events_task_run_id_event_sequence",
        ),
        schema=SCHEMA,
    )
    _create_indexes(
        "extraction_events",
        (
            ("ix_extraction_events_run_id", ("run_id",)),
            ("ix_extraction_events_task_run_id", ("task_run_id",)),
            ("ix_extraction_events_run_partition_id", ("run_partition_id",)),
            ("ix_extraction_events_source_id", ("source_id",)),
            ("ix_extraction_events_source_stream_id", ("source_stream_id",)),
            ("ix_extraction_events_raw_object_id", ("raw_object_id",)),
            ("ix_extraction_events_request_fingerprint", ("request_fingerprint",)),
            (
                "ix_extraction_events_source_time",
                ("source_stream_id", "requested_at"),
            ),
        ),
    )


def _create_asset_materializations() -> None:
    op.create_table(
        "asset_materializations",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("quality_policy_version_id", sa.String(36), nullable=False),
        sa.Column("materialization_definition_id", sa.String(36), nullable=False),
        sa.Column(
            "status",
            sa.String(24),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("coverage", sa.JSON()),
        sa.Column("partition_manifest_uri", sa.String(2000)),
        sa.Column("partition_manifest_hash", sa.String(71)),
        sa.Column("row_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("byte_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("file_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("schema_hash", sa.String(71)),
        sa.Column("input_hash", sa.String(71)),
        sa.Column("final_check_summary", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finalized_at", sa.DateTime(timezone=True)),
        sa.Column("lock_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'writing', 'validating', 'committed', "
            "'quarantined', 'failed', 'cancelled')",
            name="ck_asset_materializations_status",
        ),
        sa.CheckConstraint(
            "row_count >= 0 AND byte_count >= 0 AND file_count >= 0",
            name="ck_asset_materializations_counts_non_negative",
        ),
        sa.CheckConstraint(
            "(partition_manifest_uri IS NULL AND partition_manifest_hash IS NULL) "
            "OR (partition_manifest_uri IS NOT NULL AND partition_manifest_hash IS NOT NULL)",
            name="ck_asset_materializations_manifest_pair",
        ),
        sa.CheckConstraint(
            "status NOT IN ('validating', 'committed', 'quarantined') "
            "OR (coverage IS NOT NULL AND partition_manifest_hash IS NOT NULL "
            "AND schema_hash IS NOT NULL AND input_hash IS NOT NULL "
            "AND file_count > 0 AND byte_count > 0)",
            name="ck_asset_materializations_output_evidence",
        ),
        sa.CheckConstraint(
            "(status IN ('committed', 'quarantined', 'failed', 'cancelled') "
            "AND finalized_at IS NOT NULL) "
            "OR (status IN ('pending', 'writing', 'validating') "
            "AND finalized_at IS NULL)",
            name="ck_asset_materializations_finalized_status",
        ),
        sa.CheckConstraint(
            "lock_version >= 1",
            name="ck_asset_materializations_lock_version_positive",
        ),
        sa.ForeignKeyConstraint(
            [
                "run_id",
                "data_asset_id",
                "data_contract_id",
                "quality_policy_version_id",
            ],
            [
                f"{SCHEMA}.data_runs.id",
                f"{SCHEMA}.data_runs.data_asset_id",
                f"{SCHEMA}.data_runs.data_contract_id",
                f"{SCHEMA}.data_runs.quality_policy_version_id",
            ],
            name="fk_asset_materializations_run_context",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["materialization_definition_id", "data_contract_id"],
            [
                f"{SCHEMA}.materialization_definitions.id",
                f"{SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_asset_materializations_definition_contract",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_asset_materializations"),
        sa.UniqueConstraint(
            "id",
            "run_id",
            "data_asset_id",
            "data_contract_id",
            "quality_policy_version_id",
            name="uq_asset_materializations_context",
        ),
        sa.UniqueConstraint(
            "run_id",
            "materialization_definition_id",
            name="uq_asset_materializations_run_definition",
        ),
        schema=SCHEMA,
    )
    _create_indexes(
        "asset_materializations",
        (
            ("ix_asset_materializations_run_id", ("run_id",)),
            ("ix_asset_materializations_data_asset_id", ("data_asset_id",)),
            ("ix_asset_materializations_data_contract_id", ("data_contract_id",)),
            (
                "ix_asset_materializations_materialization_definition_id",
                ("materialization_definition_id",),
            ),
            ("ix_asset_materializations_status", ("status",)),
        ),
    )


def _create_canonical_partitions() -> None:
    op.create_table(
        "canonical_partitions",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("asset_materialization_id", sa.String(36), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("run_partition_id", sa.String(36), nullable=False),
        sa.Column("created_by_task_run_id", sa.String(36), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("quality_policy_version_id", sa.String(36), nullable=False),
        sa.Column("data_contract_version", sa.Integer(), nullable=False),
        sa.Column("data_contract_hash", sa.String(71), nullable=False),
        sa.Column("materialization_definition_id", sa.String(36), nullable=False),
        sa.Column("materialization_code", sa.String(128), nullable=False),
        sa.Column("materialization_version", sa.Integer(), nullable=False),
        sa.Column("materialization_definition_hash", sa.String(71), nullable=False),
        sa.Column("transform_code_hash", sa.String(71), nullable=False),
        sa.Column("inputs", sa.JSON(), nullable=False),
        sa.Column("input_hash", sa.String(71), nullable=False),
        sa.Column("partition_key", sa.JSON(), nullable=False),
        sa.Column("partition_key_hash", sa.String(71), nullable=False),
        sa.Column("coverage", sa.JSON(), nullable=False),
        sa.Column("coverage_hash", sa.String(71), nullable=False),
        sa.Column("statistics", sa.JSON(), nullable=False),
        sa.Column("arrow_schema_hash", sa.String(71), nullable=False),
        sa.Column("file_hash", sa.String(71), nullable=False),
        sa.Column("object_uri", sa.String(2000), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("effective_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("known_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("known_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_provenance", sa.JSON(), nullable=False),
        sa.Column("quality_summary", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "data_contract_version >= 1",
            name="ck_canonical_partitions_contract_version_positive",
        ),
        sa.CheckConstraint(
            "materialization_version >= 1",
            name="ck_canonical_partitions_definition_version_positive",
        ),
        sa.CheckConstraint(
            "json_array_length(inputs) > 0",
            name="ck_canonical_partitions_inputs_non_empty",
        ),
        sa.CheckConstraint(
            "row_count >= 0",
            name="ck_canonical_partitions_row_count_non_negative",
        ),
        sa.CheckConstraint(
            "byte_size > 0",
            name="ck_canonical_partitions_byte_size_positive",
        ),
        sa.CheckConstraint(
            "effective_end > effective_start",
            name="ck_canonical_partitions_effective_time_order",
        ),
        sa.CheckConstraint(
            "known_end > known_start",
            name="ck_canonical_partitions_known_time_order",
        ),
        sa.CheckConstraint(
            "ingested_end > ingested_start",
            name="ck_canonical_partitions_ingested_time_order",
        ),
        sa.ForeignKeyConstraint(
            [
                "asset_materialization_id",
                "run_id",
                "data_asset_id",
                "data_contract_id",
                "quality_policy_version_id",
            ],
            [
                f"{SCHEMA}.asset_materializations.id",
                f"{SCHEMA}.asset_materializations.run_id",
                f"{SCHEMA}.asset_materializations.data_asset_id",
                f"{SCHEMA}.asset_materializations.data_contract_id",
                f"{SCHEMA}.asset_materializations.quality_policy_version_id",
            ],
            name="fk_canonical_partitions_materialization_context",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_partition_id", "run_id"],
            [f"{SCHEMA}.run_partitions.id", f"{SCHEMA}.run_partitions.run_id"],
            name="fk_canonical_partitions_run_partition",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_task_run_id"],
            [f"{SCHEMA}.data_task_runs.id"],
            name="fk_canonical_partitions_created_by_task_run_id_data_task_runs",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["materialization_definition_id", "data_contract_id"],
            [
                f"{SCHEMA}.materialization_definitions.id",
                f"{SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_canonical_partitions_definition_contract",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_canonical_partitions"),
        sa.UniqueConstraint(
            "data_contract_id",
            "materialization_definition_id",
            "input_hash",
            "partition_key_hash",
            name="uq_canonical_partitions_reproducible_output",
        ),
        schema=SCHEMA,
    )
    _create_indexes(
        "canonical_partitions",
        (
            (
                "ix_canonical_partitions_asset_materialization_id",
                ("asset_materialization_id",),
            ),
            ("ix_canonical_partitions_run_id", ("run_id",)),
            ("ix_canonical_partitions_data_asset_id", ("data_asset_id",)),
            (
                "ix_canonical_partitions_asset_partition",
                ("data_asset_id", "partition_key_hash"),
            ),
        ),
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


def _create_asset_check_materialization_reference() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.create_foreign_key(
            "fk_asset_check_results_materialization_context",
            "asset_check_results",
            "asset_materializations",
            [
                "asset_materialization_id",
                "run_id",
                "data_asset_id",
                "data_contract_id",
                "quality_policy_version_id",
            ],
            [
                "id",
                "run_id",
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
        CREATE TRIGGER trg_asset_check_results_materialization_exists_insert
        BEFORE INSERT ON asset_check_results
        WHEN NOT EXISTS (
            SELECT 1 FROM asset_materializations
            WHERE id = NEW.asset_materialization_id
              AND run_id = NEW.run_id
              AND data_asset_id = NEW.data_asset_id
              AND data_contract_id = NEW.data_contract_id
              AND quality_policy_version_id = NEW.quality_policy_version_id
        )
        BEGIN
            SELECT RAISE(
                ABORT,
                'AssetCheckResult.asset_materialization_id 必须引用实际物化'
            );
        END
        """
    )


def _drop_asset_check_materialization_reference() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint(
            "fk_asset_check_results_materialization_context",
            "asset_check_results",
            schema=SCHEMA,
            type_="foreignkey",
        )
        return
    op.execute(
        "DROP TRIGGER IF EXISTS trg_asset_check_results_materialization_exists_insert"
    )


def _create_guards() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _create_postgresql_guards()
    else:
        _create_sqlite_guards()


def _drop_guards() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table_name, trigger_name in (
            ("raw_objects", "trg_raw_objects_immutable"),
            ("extraction_events", "trg_extraction_events_immutable"),
            ("canonical_partitions", "trg_canonical_partitions_immutable"),
            ("asset_materializations", "trg_asset_materializations_protect"),
            ("extraction_events", "trg_extraction_events_validate_context"),
            ("canonical_partitions", "trg_canonical_partitions_validate_context"),
        ):
            op.execute(f"DROP TRIGGER IF EXISTS {trigger_name} ON {SCHEMA}.{table_name}")
        op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.reject_immutable_materialization_fact()")
        op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.protect_asset_materialization()")
        op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.validate_materialization_fact_context()")
        return
    for trigger_name in (
        "trg_raw_objects_immutable_update",
        "trg_raw_objects_immutable_delete",
        "trg_extraction_events_immutable_update",
        "trg_extraction_events_immutable_delete",
        "trg_canonical_partitions_immutable_update",
        "trg_canonical_partitions_immutable_delete",
        "trg_asset_materializations_protect_update",
        "trg_asset_materializations_protect_delete",
        "trg_extraction_events_validate_context",
        "trg_canonical_partitions_validate_context",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS {trigger_name}")


def _create_postgresql_guards() -> None:
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.reject_immutable_materialization_fact()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION '% 是不可变事实，不能更新或删除', TG_TABLE_NAME;
        END;
        $$;
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.validate_materialization_fact_context()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_TABLE_NAME = 'extraction_events' THEN
                IF NOT EXISTS (
                    SELECT 1
                    FROM {SCHEMA}.data_task_runs task
                    JOIN {SCHEMA}.run_partitions partition
                      ON partition.id = NEW.run_partition_id
                     AND partition.run_id = NEW.run_id
                    WHERE task.id = NEW.task_run_id
                      AND task.run_id = NEW.run_id
                      AND task.task_kind IN ('extract_raw', 'commit_raw')
                      AND partition.source_id = NEW.source_id
                      AND partition.source_stream_id = NEW.source_stream_id
                ) THEN
                    RAISE EXCEPTION
                        'ExtractionEvent 必须引用同一 Run 的提取任务和来源分区';
                END IF;
            ELSIF TG_TABLE_NAME = 'canonical_partitions' THEN
                IF NOT EXISTS (
                    SELECT 1
                    FROM {SCHEMA}.data_task_runs task
                    WHERE task.id = NEW.created_by_task_run_id
                      AND task.run_id = NEW.run_id
                      AND task.task_kind IN ('transform', 'commit_canonical')
                ) THEN
                    RAISE EXCEPTION
                        'CanonicalPartition 必须引用同一 Run 的转换或提交任务';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    for table_name, trigger_name in (
        ("extraction_events", "trg_extraction_events_validate_context"),
        ("canonical_partitions", "trg_canonical_partitions_validate_context"),
    ):
        op.execute(
            f"""
            CREATE TRIGGER {trigger_name}
            BEFORE INSERT ON {SCHEMA}.{table_name}
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.validate_materialization_fact_context()
            """
        )
    for table_name, trigger_name in (
        ("raw_objects", "trg_raw_objects_immutable"),
        ("extraction_events", "trg_extraction_events_immutable"),
        ("canonical_partitions", "trg_canonical_partitions_immutable"),
    ):
        op.execute(
            f"""
            CREATE TRIGGER {trigger_name}
            BEFORE UPDATE OR DELETE ON {SCHEMA}.{table_name}
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.reject_immutable_materialization_fact()
            """
        )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.protect_asset_materialization()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            allowed_output_change boolean;
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'AssetMaterialization 是审计事实，不可删除';
            END IF;
            IF NEW.id IS DISTINCT FROM OLD.id
                OR NEW.run_id IS DISTINCT FROM OLD.run_id
                OR NEW.data_asset_id IS DISTINCT FROM OLD.data_asset_id
                OR NEW.data_contract_id IS DISTINCT FROM OLD.data_contract_id
                OR NEW.quality_policy_version_id
                    IS DISTINCT FROM OLD.quality_policy_version_id
                OR NEW.materialization_definition_id
                    IS DISTINCT FROM OLD.materialization_definition_id
                OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
                RAISE EXCEPTION 'AssetMaterialization 冻结上下文不可修改';
            END IF;
            IF OLD.status IN ('committed', 'quarantined', 'failed', 'cancelled') THEN
                RAISE EXCEPTION '终态 AssetMaterialization 不可改写';
            END IF;
            IF NOT (
                (OLD.status = 'pending' AND NEW.status IN ('writing', 'failed', 'cancelled'))
                OR (OLD.status = 'writing'
                    AND NEW.status IN ('validating', 'failed', 'cancelled'))
                OR (OLD.status = 'validating'
                    AND NEW.status IN ('committed', 'quarantined', 'failed', 'cancelled'))
            ) THEN
                RAISE EXCEPTION
                    'AssetMaterialization 不允许从 % 转移到 %',
                    OLD.status,
                    NEW.status;
            END IF;
            allowed_output_change := OLD.status = 'writing' AND NEW.status = 'validating';
            IF NOT allowed_output_change AND (
                to_jsonb(NEW.coverage) IS DISTINCT FROM to_jsonb(OLD.coverage)
                OR NEW.partition_manifest_uri IS DISTINCT FROM OLD.partition_manifest_uri
                OR NEW.partition_manifest_hash IS DISTINCT FROM OLD.partition_manifest_hash
                OR NEW.row_count IS DISTINCT FROM OLD.row_count
                OR NEW.byte_count IS DISTINCT FROM OLD.byte_count
                OR NEW.file_count IS DISTINCT FROM OLD.file_count
                OR NEW.schema_hash IS DISTINCT FROM OLD.schema_hash
                OR NEW.input_hash IS DISTINCT FROM OLD.input_hash
            ) THEN
                RAISE EXCEPTION
                    'canonical 输出证据只能在 writing 到 validating 时冻结';
            END IF;
            IF to_jsonb(NEW.final_check_summary)
                IS DISTINCT FROM to_jsonb(OLD.final_check_summary)
                AND OLD.status <> 'validating' THEN
                RAISE EXCEPTION '最终检查摘要只能在 validating 终结时冻结';
            END IF;
            IF NEW.status IN ('committed', 'quarantined')
                AND to_jsonb(NEW.final_check_summary) = '{{}}'::jsonb THEN
                RAISE EXCEPTION '质量终态必须冻结最终检查摘要';
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_asset_materializations_protect
        BEFORE UPDATE OR DELETE ON {SCHEMA}.asset_materializations
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.protect_asset_materialization()
        """
    )


def _create_sqlite_guards() -> None:
    for table_name, trigger_prefix in (
        ("raw_objects", "raw_objects"),
        ("extraction_events", "extraction_events"),
        ("canonical_partitions", "canonical_partitions"),
    ):
        op.execute(
            f"""
            CREATE TRIGGER trg_{trigger_prefix}_immutable_update
            BEFORE UPDATE ON {table_name}
            BEGIN
                SELECT RAISE(ABORT, '{table_name} 是不可变事实，不能更新');
            END
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_{trigger_prefix}_immutable_delete
            BEFORE DELETE ON {table_name}
            BEGIN
                SELECT RAISE(ABORT, '{table_name} 是不可变事实，不能删除');
            END
            """
        )
    op.execute(
        """
        CREATE TRIGGER trg_asset_materializations_protect_update
        BEFORE UPDATE ON asset_materializations
        WHEN
            NEW.id IS NOT OLD.id
            OR NEW.run_id IS NOT OLD.run_id
            OR NEW.data_asset_id IS NOT OLD.data_asset_id
            OR NEW.data_contract_id IS NOT OLD.data_contract_id
            OR NEW.quality_policy_version_id IS NOT OLD.quality_policy_version_id
            OR NEW.materialization_definition_id IS NOT OLD.materialization_definition_id
            OR NEW.created_at IS NOT OLD.created_at
            OR OLD.status IN ('committed', 'quarantined', 'failed', 'cancelled')
            OR NOT (
                (OLD.status = 'pending'
                    AND NEW.status IN ('writing', 'failed', 'cancelled'))
                OR (OLD.status = 'writing'
                    AND NEW.status IN ('validating', 'failed', 'cancelled'))
                OR (OLD.status = 'validating'
                    AND NEW.status IN ('committed', 'quarantined', 'failed', 'cancelled'))
            )
            OR (
                NOT (OLD.status = 'writing' AND NEW.status = 'validating')
                AND (
                    NEW.coverage IS NOT OLD.coverage
                    OR NEW.partition_manifest_uri IS NOT OLD.partition_manifest_uri
                    OR NEW.partition_manifest_hash IS NOT OLD.partition_manifest_hash
                    OR NEW.row_count IS NOT OLD.row_count
                    OR NEW.byte_count IS NOT OLD.byte_count
                    OR NEW.file_count IS NOT OLD.file_count
                    OR NEW.schema_hash IS NOT OLD.schema_hash
                    OR NEW.input_hash IS NOT OLD.input_hash
                )
            )
            OR (
                NEW.final_check_summary IS NOT OLD.final_check_summary
                AND OLD.status <> 'validating'
            )
            OR (
                NEW.status IN ('committed', 'quarantined')
                AND json(NEW.final_check_summary) = json('{}')
            )
        BEGIN
            SELECT RAISE(ABORT, 'AssetMaterialization 状态或冻结证据更新无效');
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_extraction_events_validate_context
        BEFORE INSERT ON extraction_events
        WHEN NOT EXISTS (
            SELECT 1
            FROM data_task_runs task
            JOIN run_partitions partition
              ON partition.id = NEW.run_partition_id
             AND partition.run_id = NEW.run_id
            WHERE task.id = NEW.task_run_id
              AND task.run_id = NEW.run_id
              AND task.task_kind IN ('extract_raw', 'commit_raw')
              AND partition.source_id = NEW.source_id
              AND partition.source_stream_id = NEW.source_stream_id
        )
        BEGIN
            SELECT RAISE(
                ABORT,
                'ExtractionEvent 必须引用同一 Run 的提取任务和来源分区'
            );
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_canonical_partitions_validate_context
        BEFORE INSERT ON canonical_partitions
        WHEN NOT EXISTS (
            SELECT 1
            FROM data_task_runs task
            WHERE task.id = NEW.created_by_task_run_id
              AND task.run_id = NEW.run_id
              AND task.task_kind IN ('transform', 'commit_canonical')
        )
        BEGIN
            SELECT RAISE(
                ABORT,
                'CanonicalPartition 必须引用同一 Run 的转换或提交任务'
            );
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_asset_materializations_protect_delete
        BEFORE DELETE ON asset_materializations
        BEGIN
            SELECT RAISE(ABORT, 'AssetMaterialization 是审计事实，不可删除');
        END
        """
    )
