"""建立追加式 LineageEvent 与 QueryReceipt 事实。

Revision ID: 20260729_0103
Revises: 20260729_0102
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0103"
down_revision: str | None = "20260729_0102"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    _create_lineage_events()
    _create_data_query_receipts()
    _create_guards()


def downgrade() -> None:
    _drop_guards()
    op.drop_table("data_query_receipts", schema=SCHEMA)
    op.drop_table("lineage_events", schema=SCHEMA)


def _create_lineage_events() -> None:
    op.create_table(
        "lineage_events",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("event_type", sa.String(16), nullable=False),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("producer", sa.String(1000), nullable=False),
        sa.Column("schema_url", sa.String(1000), nullable=False),
        sa.Column("job_namespace", sa.String(255), nullable=False),
        sa.Column("job_name", sa.String(512), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("materialization_definition_id", sa.String(36), nullable=False),
        sa.Column("inputs", sa.JSON(), nullable=False),
        sa.Column("outputs", sa.JSON(), nullable=False),
        sa.Column("job_facets", sa.JSON(), nullable=False),
        sa.Column("run_facets", sa.JSON(), nullable=False),
        sa.Column("event_hash", sa.String(71), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('START', 'RUNNING', 'COMPLETE', 'ABORT', 'FAIL')",
            name="ck_lineage_events_event_type",
        ),
        sa.CheckConstraint(
            "json_array_length(inputs) + json_array_length(outputs) > 0",
            name="ck_lineage_events_datasets_non_empty",
        ),
        sa.CheckConstraint(
            "event_type <> 'COMPLETE' OR json_array_length(outputs) > 0",
            name="ck_lineage_events_complete_outputs",
        ),
        sa.CheckConstraint(
            "created_at >= event_time",
            name="ck_lineage_events_created_time_order",
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "data_asset_id"],
            [
                f"{SCHEMA}.data_runs.id",
                f"{SCHEMA}.data_runs.data_asset_id",
            ],
            name="fk_lineage_events_run_asset",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{SCHEMA}.data_contracts.id",
                f"{SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_lineage_events_contract_asset",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["materialization_definition_id", "data_contract_id"],
            [
                f"{SCHEMA}.materialization_definitions.id",
                f"{SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_lineage_events_definition_contract",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_lineage_events"),
        sa.UniqueConstraint(
            "event_hash",
            name="uq_lineage_events_event_hash",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_lineage_events_run_time",
        "lineage_events",
        ["run_id", "event_time"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_lineage_events_asset_time",
        "lineage_events",
        ["data_asset_id", "event_time"],
        schema=SCHEMA,
    )


def _create_data_query_receipts() -> None:
    op.create_table(
        "data_query_receipts",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("consumer_type", sa.String(64), nullable=False),
        sa.Column("consumer_id", sa.String(256), nullable=False),
        sa.Column("purpose", sa.String(24), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("data_contract_version", sa.Integer(), nullable=False),
        sa.Column("snapshot_id", sa.String(36), nullable=False),
        sa.Column("release_id", sa.String(36), nullable=False),
        sa.Column("release_channel", sa.String(24), nullable=False),
        sa.Column("release_generation", sa.Integer(), nullable=False),
        sa.Column("release_hash", sa.String(71), nullable=False),
        sa.Column("scope", sa.JSON(), nullable=False),
        sa.Column("scope_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scope_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scope_hash", sa.String(71), nullable=False),
        sa.Column("decision_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("semantics", sa.JSON(), nullable=False),
        sa.Column("selected_fields", sa.JSON(), nullable=False),
        sa.Column("query_hash", sa.String(71), nullable=False),
        sa.Column("manifest_hash", sa.String(71), nullable=False),
        sa.Column("result_row_count", sa.Integer(), nullable=False),
        sa.Column(
            "result_truncated",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("result_hash", sa.String(71), nullable=False),
        sa.Column("quality_findings", sa.JSON(), nullable=False),
        sa.Column(
            "degraded",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("fallback_details", sa.JSON(), nullable=False),
        sa.Column("receipt_hash", sa.String(71), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "purpose IN ('research', 'backtest', 'risk', 'performance', 'trading')",
            name="ck_data_query_receipts_purpose",
        ),
        sa.CheckConstraint(
            "release_channel IN ('research', 'production')",
            name="ck_data_query_receipts_release_channel",
        ),
        sa.CheckConstraint(
            "data_contract_version >= 1",
            name="ck_data_query_receipts_contract_version_positive",
        ),
        sa.CheckConstraint(
            "release_generation >= 1",
            name="ck_data_query_receipts_release_generation_positive",
        ),
        sa.CheckConstraint(
            "scope_end > scope_start",
            name="ck_data_query_receipts_scope_time_order",
        ),
        sa.CheckConstraint(
            "json_array_length(selected_fields) > 0",
            name="ck_data_query_receipts_selected_fields_non_empty",
        ),
        sa.CheckConstraint(
            "result_row_count >= 0",
            name="ck_data_query_receipts_result_row_count_non_negative",
        ),
        sa.CheckConstraint(
            "created_at >= decision_time",
            name="ck_data_query_receipts_created_time_order",
        ),
        sa.ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{SCHEMA}.data_contracts.id",
                f"{SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_data_query_receipts_contract_asset",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["snapshot_id", "data_asset_id"],
            [
                f"{SCHEMA}.dataset_snapshots.id",
                f"{SCHEMA}.dataset_snapshots.data_asset_id",
            ],
            name="fk_data_query_receipts_snapshot_asset",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            [
                "release_id",
                "data_asset_id",
                "release_channel",
                "release_generation",
                "snapshot_id",
            ],
            [
                f"{SCHEMA}.asset_releases.id",
                f"{SCHEMA}.asset_releases.data_asset_id",
                f"{SCHEMA}.asset_releases.channel",
                f"{SCHEMA}.asset_releases.generation",
                f"{SCHEMA}.asset_releases.snapshot_id",
            ],
            name="fk_data_query_receipts_release_context",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_data_query_receipts"),
        sa.UniqueConstraint(
            "receipt_hash",
            name="uq_data_query_receipts_receipt_hash",
        ),
        schema=SCHEMA,
    )
    for index_name, columns in (
        (
            "ix_data_query_receipts_consumer",
            ("consumer_type", "consumer_id", "created_at"),
        ),
        (
            "ix_data_query_receipts_snapshot_created",
            ("snapshot_id", "created_at"),
        ),
        (
            "ix_data_query_receipts_asset_created",
            ("data_asset_id", "created_at"),
        ),
    ):
        op.create_index(
            index_name,
            "data_query_receipts",
            list(columns),
            schema=SCHEMA,
        )


def _create_guards() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _create_postgresql_guards()
    else:
        _create_sqlite_guards()


def _drop_guards() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table_name, trigger_name in (
            ("lineage_events", "trg_lineage_events_immutable"),
            ("lineage_events", "trg_lineage_events_validate"),
            ("data_query_receipts", "trg_data_query_receipts_immutable"),
            ("data_query_receipts", "trg_data_query_receipts_validate"),
        ):
            op.execute(f"DROP TRIGGER IF EXISTS {trigger_name} ON {SCHEMA}.{table_name}")
        for function_name in (
            "reject_immutable_access_fact",
            "validate_lineage_event",
            "validate_data_query_receipt",
        ):
            op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.{function_name}()")
        return
    for trigger_name in (
        "trg_lineage_events_immutable_update",
        "trg_lineage_events_immutable_delete",
        "trg_lineage_events_validate",
        "trg_data_query_receipts_immutable_update",
        "trg_data_query_receipts_immutable_delete",
        "trg_data_query_receipts_validate",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS {trigger_name}")


def _create_postgresql_guards() -> None:
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.reject_immutable_access_fact()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION '% 是不可变追加事实，不能更新或删除', TG_TABLE_NAME;
        END;
        $$;
        """
    )
    for table_name, trigger_name in (
        ("lineage_events", "trg_lineage_events_immutable"),
        ("data_query_receipts", "trg_data_query_receipts_immutable"),
    ):
        op.execute(
            f"""
            CREATE TRIGGER {trigger_name}
            BEFORE UPDATE OR DELETE ON {SCHEMA}.{table_name}
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.reject_immutable_access_fact()
            """
        )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.validate_lineage_event()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM {SCHEMA}.data_runs run
                WHERE run.id = NEW.run_id
                  AND run.data_asset_id = NEW.data_asset_id
                  AND run.data_contract_id = NEW.data_contract_id
                  AND EXISTS (
                      SELECT 1
                      FROM json_array_elements(run.frozen_materializations)
                          AS definition(value)
                      WHERE definition.value ->> 'id'
                          = NEW.materialization_definition_id
                  )
            ) THEN
                RAISE EXCEPTION
                    'LineageEvent 必须引用 Run 冻结的资产、契约与物化定义';
            END IF;
            IF NEW.job_name <> (
                'data_asset/' || NEW.data_asset_id
                || '/materialization_definition/'
                || NEW.materialization_definition_id
            ) THEN
                RAISE EXCEPTION 'LineageEvent job_name 不是稳定派生身份';
            END IF;
            IF EXISTS (
                SELECT 1
                FROM (
                    SELECT value AS dataset
                    FROM json_array_elements(NEW.inputs)
                    UNION ALL
                    SELECT value AS dataset
                    FROM json_array_elements(NEW.outputs)
                ) AS reference
                WHERE
                    json_typeof(reference.dataset) <> 'object'
                    OR COALESCE(reference.dataset ->> 'namespace', '') = ''
                    OR COALESCE(reference.dataset ->> 'name', '') = ''
                    OR json_typeof(reference.dataset -> 'facets') <> 'object'
                    OR CASE reference.dataset ->> 'kind'
                        WHEN 'source_stream' THEN NOT EXISTS (
                            SELECT 1
                            FROM {SCHEMA}.source_streams stream
                            WHERE stream.id = reference.dataset ->> 'internal_id'
                        )
                        WHEN 'raw_object' THEN NOT EXISTS (
                            SELECT 1
                            FROM {SCHEMA}.raw_objects object
                            WHERE object.id = reference.dataset ->> 'internal_id'
                        )
                        WHEN 'canonical_partition' THEN NOT EXISTS (
                            SELECT 1
                            FROM {SCHEMA}.canonical_partitions partition
                            WHERE partition.id = reference.dataset ->> 'internal_id'
                              AND partition.data_asset_id
                                  = reference.dataset ->> 'data_asset_id'
                        )
                        WHEN 'dataset_snapshot' THEN NOT EXISTS (
                            SELECT 1
                            FROM {SCHEMA}.dataset_snapshots snapshot
                            WHERE snapshot.id = reference.dataset ->> 'internal_id'
                              AND snapshot.data_asset_id
                                  = reference.dataset ->> 'data_asset_id'
                        )
                        ELSE true
                    END
            ) THEN
                RAISE EXCEPTION
                    'LineageEvent Dataset 不存在、类型无效或资产上下文不一致';
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_lineage_events_validate
        BEFORE INSERT ON {SCHEMA}.lineage_events
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.validate_lineage_event()
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.validate_data_query_receipt()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM {SCHEMA}.dataset_snapshots snapshot
                JOIN {SCHEMA}.asset_releases release
                  ON release.id = NEW.release_id
                 AND release.data_asset_id = NEW.data_asset_id
                 AND release.snapshot_id = snapshot.id
                 AND release.channel = NEW.release_channel
                 AND release.generation = NEW.release_generation
                WHERE snapshot.id = NEW.snapshot_id
                  AND snapshot.data_asset_id = NEW.data_asset_id
                  AND snapshot.data_contract_id = NEW.data_contract_id
                  AND snapshot.data_contract_version = NEW.data_contract_version
                  AND snapshot.manifest_hash = NEW.manifest_hash
                  AND release.release_hash = NEW.release_hash
            ) THEN
                RAISE EXCEPTION
                    'QueryReceipt 必须冻结实际 Snapshot 与 AssetRelease generation';
            END IF;
            IF to_jsonb(NEW.semantics) = '{{}}'::jsonb THEN
                RAISE EXCEPTION 'QueryReceipt 必须冻结非空 semantics';
            END IF;
            IF (NEW.degraded AND to_jsonb(NEW.fallback_details) = '{{}}'::jsonb)
                OR (NOT NEW.degraded
                    AND to_jsonb(NEW.fallback_details) <> '{{}}'::jsonb) THEN
                RAISE EXCEPTION 'QueryReceipt degraded 与 fallback 证据不一致';
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_data_query_receipts_validate
        BEFORE INSERT ON {SCHEMA}.data_query_receipts
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.validate_data_query_receipt()
        """
    )


def _create_sqlite_guards() -> None:
    for table_name, prefix in (
        ("lineage_events", "lineage_events"),
        ("data_query_receipts", "data_query_receipts"),
    ):
        op.execute(
            f"""
            CREATE TRIGGER trg_{prefix}_immutable_update
            BEFORE UPDATE ON {table_name}
            BEGIN
                SELECT RAISE(ABORT, '{table_name} 是不可变追加事实，不能更新');
            END
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_{prefix}_immutable_delete
            BEFORE DELETE ON {table_name}
            BEGIN
                SELECT RAISE(ABORT, '{table_name} 是不可变追加事实，不能删除');
            END
            """
        )
    op.execute(
        """
        CREATE TRIGGER trg_lineage_events_validate
        BEFORE INSERT ON lineage_events
        WHEN
            NOT EXISTS (
                SELECT 1
                FROM data_runs run
                WHERE run.id = NEW.run_id
                  AND run.data_asset_id = NEW.data_asset_id
                  AND run.data_contract_id = NEW.data_contract_id
                  AND EXISTS (
                      SELECT 1
                      FROM json_each(run.frozen_materializations) definition
                      WHERE json_extract(definition.value, '$.id')
                          = NEW.materialization_definition_id
                  )
            )
            OR NEW.job_name <> (
                'data_asset/' || NEW.data_asset_id
                || '/materialization_definition/'
                || NEW.materialization_definition_id
            )
            OR EXISTS (
                SELECT 1
                FROM (
                    SELECT value AS dataset FROM json_each(NEW.inputs)
                    UNION ALL
                    SELECT value AS dataset FROM json_each(NEW.outputs)
                ) reference
                WHERE
                    json_type(reference.dataset) <> 'object'
                    OR COALESCE(
                        json_extract(reference.dataset, '$.namespace'),
                        ''
                    ) = ''
                    OR COALESCE(
                        json_extract(reference.dataset, '$.name'),
                        ''
                    ) = ''
                    OR json_type(
                        json_extract(reference.dataset, '$.facets')
                    ) <> 'object'
                    OR CASE json_extract(reference.dataset, '$.kind')
                        WHEN 'source_stream' THEN NOT EXISTS (
                            SELECT 1
                            FROM source_streams stream
                            WHERE stream.id = json_extract(
                                reference.dataset,
                                '$.internal_id'
                            )
                        )
                        WHEN 'raw_object' THEN NOT EXISTS (
                            SELECT 1
                            FROM raw_objects object
                            WHERE object.id = json_extract(
                                reference.dataset,
                                '$.internal_id'
                            )
                        )
                        WHEN 'canonical_partition' THEN NOT EXISTS (
                            SELECT 1
                            FROM canonical_partitions partition
                            WHERE partition.id = json_extract(
                                reference.dataset,
                                '$.internal_id'
                            )
                              AND partition.data_asset_id = json_extract(
                                  reference.dataset,
                                  '$.data_asset_id'
                              )
                        )
                        WHEN 'dataset_snapshot' THEN NOT EXISTS (
                            SELECT 1
                            FROM dataset_snapshots snapshot
                            WHERE snapshot.id = json_extract(
                                reference.dataset,
                                '$.internal_id'
                            )
                              AND snapshot.data_asset_id = json_extract(
                                  reference.dataset,
                                  '$.data_asset_id'
                              )
                        )
                        ELSE 1
                    END
            )
        BEGIN
            SELECT RAISE(
                ABORT,
                'LineageEvent 必须引用实际 Run 与内部 Dataset'
            );
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_data_query_receipts_validate
        BEFORE INSERT ON data_query_receipts
        WHEN
            NOT EXISTS (
                SELECT 1
                FROM dataset_snapshots snapshot
                JOIN asset_releases release
                  ON release.id = NEW.release_id
                 AND release.data_asset_id = NEW.data_asset_id
                 AND release.snapshot_id = snapshot.id
                 AND release.channel = NEW.release_channel
                 AND release.generation = NEW.release_generation
                WHERE snapshot.id = NEW.snapshot_id
                  AND snapshot.data_asset_id = NEW.data_asset_id
                  AND snapshot.data_contract_id = NEW.data_contract_id
                  AND snapshot.data_contract_version = NEW.data_contract_version
                  AND snapshot.manifest_hash = NEW.manifest_hash
                  AND release.release_hash = NEW.release_hash
            )
            OR json(NEW.semantics) = json('{}')
            OR (
                NEW.degraded = 1
                AND json(NEW.fallback_details) = json('{}')
            )
            OR (
                NEW.degraded = 0
                AND json(NEW.fallback_details) <> json('{}')
            )
        BEGIN
            SELECT RAISE(
                ABORT,
                'QueryReceipt 必须冻结实际 Snapshot/Release 与完整查询证据'
            );
        END
        """
    )
