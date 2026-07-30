"""建立不可变 Snapshot、追加 Release 与 CAS 发布头。

Revision ID: 20260729_0102
Revises: 20260729_0101
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0102"
down_revision: str | None = "20260729_0101"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    _isolate_legacy_sqlite_dataset_snapshots()
    _create_dataset_snapshots()
    _create_asset_releases()
    _create_asset_release_heads()
    _create_guards()


def downgrade() -> None:
    _drop_guards()
    op.drop_table("asset_release_heads", schema=SCHEMA)
    op.drop_table("asset_releases", schema=SCHEMA)
    op.drop_table("dataset_snapshots", schema=SCHEMA)
    _restore_legacy_sqlite_dataset_snapshots()


def _isolate_legacy_sqlite_dataset_snapshots() -> None:
    """SQLite 测试无 schema，把待清除旧表移出正式目标名称。"""

    if op.get_bind().dialect.name == "sqlite":
        op.rename_table("dataset_snapshots", "legacy_dataset_snapshots")


def _restore_legacy_sqlite_dataset_snapshots() -> None:
    if op.get_bind().dialect.name == "sqlite":
        op.rename_table("legacy_dataset_snapshots", "dataset_snapshots")


def _create_dataset_snapshots() -> None:
    op.create_table(
        "dataset_snapshots",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("data_contract_version", sa.Integer(), nullable=False),
        sa.Column("data_contract_hash", sa.String(71), nullable=False),
        sa.Column("materialization_definition_id", sa.String(36), nullable=False),
        sa.Column("materialization_code", sa.String(128), nullable=False),
        sa.Column("materialization_version", sa.Integer(), nullable=False),
        sa.Column("materialization_definition_hash", sa.String(71), nullable=False),
        sa.Column("asset_materialization_id", sa.String(36), nullable=False),
        sa.Column("created_by_run_id", sa.String(36), nullable=False),
        sa.Column("source_selection_policy_id", sa.String(36), nullable=False),
        sa.Column("quality_policy_version_id", sa.String(36), nullable=False),
        sa.Column("automation_policy_id", sa.String(36)),
        sa.Column("automation_policy_revision", sa.Integer()),
        sa.Column("canonical_partition_ids", sa.JSON(), nullable=False),
        sa.Column("coverage", sa.JSON(), nullable=False),
        sa.Column("effective_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("known_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("known_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("byte_count", sa.Integer(), nullable=False),
        sa.Column("file_count", sa.Integer(), nullable=False),
        sa.Column("schema_hash", sa.String(71), nullable=False),
        sa.Column("input_snapshot_refs", sa.JSON(), nullable=False),
        sa.Column("source_provenance", sa.JSON(), nullable=False),
        sa.Column("watermark_before", sa.JSON(), nullable=False),
        sa.Column("watermark_after", sa.JSON(), nullable=False),
        sa.Column("quality_summary", sa.JSON(), nullable=False),
        sa.Column(
            "degraded",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("degradation_reasons", sa.JSON(), nullable=False),
        sa.Column("fallback_details", sa.JSON(), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("creation_reason", sa.String(96), nullable=False),
        sa.Column("manifest_uri", sa.String(2000), nullable=False),
        sa.Column("manifest_hash", sa.String(71), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "data_contract_version >= 1",
            name="ck_dataset_snapshots_contract_version_positive",
        ),
        sa.CheckConstraint(
            "materialization_version >= 1",
            name="ck_dataset_snapshots_definition_version_positive",
        ),
        sa.CheckConstraint(
            "(automation_policy_id IS NULL AND automation_policy_revision IS NULL) "
            "OR (automation_policy_id IS NOT NULL AND automation_policy_revision >= 1)",
            name="ck_dataset_snapshots_automation_context",
        ),
        sa.CheckConstraint(
            "json_array_length(canonical_partition_ids) > 0",
            name="ck_dataset_snapshots_partitions_non_empty",
        ),
        sa.CheckConstraint(
            "file_count = json_array_length(canonical_partition_ids)",
            name="ck_dataset_snapshots_file_count_matches_partitions",
        ),
        sa.CheckConstraint(
            "row_count >= 0 AND byte_count > 0 AND file_count > 0",
            name="ck_dataset_snapshots_counts",
        ),
        sa.CheckConstraint(
            "effective_end > effective_start",
            name="ck_dataset_snapshots_effective_time_order",
        ),
        sa.CheckConstraint(
            "known_end > known_start",
            name="ck_dataset_snapshots_known_time_order",
        ),
        sa.CheckConstraint(
            "ingested_end > ingested_start",
            name="ck_dataset_snapshots_ingested_time_order",
        ),
        sa.CheckConstraint(
            "created_at >= as_of",
            name="ck_dataset_snapshots_created_time_order",
        ),
        sa.CheckConstraint(
            "(degraded = false AND json_array_length(degradation_reasons) = 0) "
            "OR (degraded = true AND json_array_length(degradation_reasons) > 0)",
            name="ck_dataset_snapshots_degraded_evidence",
        ),
        sa.ForeignKeyConstraint(
            [
                "asset_materialization_id",
                "created_by_run_id",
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
            name="fk_dataset_snapshots_materialization_context",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["materialization_definition_id", "data_contract_id"],
            [
                f"{SCHEMA}.materialization_definitions.id",
                f"{SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_dataset_snapshots_definition_contract",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_selection_policy_id", "data_contract_id"],
            [
                f"{SCHEMA}.source_selection_policies.id",
                f"{SCHEMA}.source_selection_policies.data_contract_id",
            ],
            name="fk_dataset_snapshots_source_policy_contract",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["quality_policy_version_id", "data_contract_id"],
            [
                f"{SCHEMA}.quality_policy_versions.id",
                f"{SCHEMA}.quality_policy_versions.data_contract_id",
            ],
            name="fk_dataset_snapshots_quality_policy_contract",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_dataset_snapshots"),
        sa.UniqueConstraint(
            "id",
            "data_asset_id",
            name="uq_dataset_snapshots_id_data_asset_id",
        ),
        sa.UniqueConstraint(
            "asset_materialization_id",
            name="uq_dataset_snapshots_asset_materialization_id",
        ),
        sa.UniqueConstraint(
            "data_asset_id",
            "manifest_hash",
            name="uq_dataset_snapshots_asset_manifest",
        ),
        schema=SCHEMA,
    )
    _create_indexes(
        "dataset_snapshots",
        (
            ("ix_dataset_snapshots_data_asset_id", ("data_asset_id",)),
            (
                "ix_dataset_snapshots_asset_materialization_id",
                ("asset_materialization_id",),
            ),
            ("ix_dataset_snapshots_created_by_run_id", ("created_by_run_id",)),
            (
                "ix_dataset_snapshots_asset_created",
                ("data_asset_id", "created_at"),
            ),
        ),
    )


def _create_asset_releases() -> None:
    op.create_table(
        "asset_releases",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("snapshot_id", sa.String(36), nullable=False),
        sa.Column("channel", sa.String(24), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("previous_release_id", sa.String(36)),
        sa.Column("previous_generation", sa.Integer()),
        sa.Column("publication_reason", sa.String(96), nullable=False),
        sa.Column("fitness_evidence", sa.JSON(), nullable=False),
        sa.Column("requested_by", sa.String(160), nullable=False),
        sa.Column("approved_by", sa.String(160), nullable=False),
        sa.Column("published_by", sa.String(160), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("release_hash", sa.String(71), nullable=False),
        sa.CheckConstraint(
            "channel IN ('research', 'production')",
            name="ck_asset_releases_channel",
        ),
        sa.CheckConstraint(
            "generation >= 1",
            name="ck_asset_releases_generation_positive",
        ),
        sa.CheckConstraint(
            "(generation = 1 AND previous_release_id IS NULL "
            "AND previous_generation IS NULL) "
            "OR (generation > 1 AND previous_release_id IS NOT NULL "
            "AND previous_generation = generation - 1)",
            name="ck_asset_releases_generation_chain",
        ),
        sa.ForeignKeyConstraint(
            ["snapshot_id", "data_asset_id"],
            [f"{SCHEMA}.dataset_snapshots.id", f"{SCHEMA}.dataset_snapshots.data_asset_id"],
            name="fk_asset_releases_snapshot_asset",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            [
                "previous_release_id",
                "data_asset_id",
                "channel",
                "previous_generation",
            ],
            [
                f"{SCHEMA}.asset_releases.id",
                f"{SCHEMA}.asset_releases.data_asset_id",
                f"{SCHEMA}.asset_releases.channel",
                f"{SCHEMA}.asset_releases.generation",
            ],
            name="fk_asset_releases_previous_generation",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_asset_releases"),
        sa.UniqueConstraint(
            "data_asset_id",
            "channel",
            "generation",
            name="uq_asset_releases_asset_channel_generation",
        ),
        sa.UniqueConstraint(
            "id",
            "data_asset_id",
            "channel",
            "generation",
            name="uq_asset_releases_identity_generation",
        ),
        sa.UniqueConstraint(
            "id",
            "data_asset_id",
            "channel",
            "generation",
            "snapshot_id",
            name="uq_asset_releases_head_context",
        ),
        schema=SCHEMA,
    )
    _create_indexes(
        "asset_releases",
        (
            ("ix_asset_releases_snapshot_id", ("snapshot_id",)),
            (
                "ix_asset_releases_asset_channel_published",
                ("data_asset_id", "channel", "published_at"),
            ),
        ),
    )


def _create_asset_release_heads() -> None:
    op.create_table(
        "asset_release_heads",
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("channel", sa.String(24), nullable=False),
        sa.Column("asset_release_id", sa.String(36), nullable=False),
        sa.Column("snapshot_id", sa.String(36), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "lock_version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "channel IN ('research', 'production')",
            name="ck_asset_release_heads_channel",
        ),
        sa.CheckConstraint(
            "generation >= 1",
            name="ck_asset_release_heads_generation_positive",
        ),
        sa.CheckConstraint(
            "lock_version >= 1",
            name="ck_asset_release_heads_lock_version_positive",
        ),
        sa.ForeignKeyConstraint(
            [
                "asset_release_id",
                "data_asset_id",
                "channel",
                "generation",
                "snapshot_id",
            ],
            [
                f"{SCHEMA}.asset_releases.id",
                f"{SCHEMA}.asset_releases.data_asset_id",
                f"{SCHEMA}.asset_releases.channel",
                f"{SCHEMA}.asset_releases.generation",
                f"{SCHEMA}.asset_releases.snapshot_id",
            ],
            name="fk_asset_release_heads_release",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "data_asset_id",
            "channel",
            name="pk_asset_release_heads",
        ),
        schema=SCHEMA,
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


def _create_guards() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _create_postgresql_guards()
    else:
        _create_sqlite_guards()


def _drop_guards() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table_name, trigger_name in (
            ("dataset_snapshots", "trg_dataset_snapshots_immutable"),
            ("dataset_snapshots", "trg_dataset_snapshots_validate"),
            ("asset_releases", "trg_asset_releases_immutable"),
            ("asset_releases", "trg_asset_releases_validate"),
            ("asset_release_heads", "trg_asset_release_heads_protect"),
        ):
            op.execute(f"DROP TRIGGER IF EXISTS {trigger_name} ON {SCHEMA}.{table_name}")
        for function_name in (
            "reject_immutable_release_fact",
            "validate_dataset_snapshot",
            "validate_asset_release",
            "protect_asset_release_head",
        ):
            op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.{function_name}()")
        return
    for trigger_name in (
        "trg_dataset_snapshots_immutable_update",
        "trg_dataset_snapshots_immutable_delete",
        "trg_dataset_snapshots_validate",
        "trg_asset_releases_immutable_update",
        "trg_asset_releases_immutable_delete",
        "trg_asset_releases_validate",
        "trg_asset_release_heads_protect_insert",
        "trg_asset_release_heads_protect_update",
        "trg_asset_release_heads_protect_delete",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS {trigger_name}")


def _create_postgresql_guards() -> None:
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.reject_immutable_release_fact()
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
        ("dataset_snapshots", "trg_dataset_snapshots_immutable"),
        ("asset_releases", "trg_asset_releases_immutable"),
    ):
        op.execute(
            f"""
            CREATE TRIGGER {trigger_name}
            BEFORE UPDATE OR DELETE ON {SCHEMA}.{table_name}
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.reject_immutable_release_fact()
            """
        )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.validate_dataset_snapshot()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            partition_count integer;
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM {SCHEMA}.asset_materializations materialization
                JOIN {SCHEMA}.data_runs run ON run.id = materialization.run_id
                WHERE materialization.id = NEW.asset_materialization_id
                  AND materialization.status = 'committed'
                  AND materialization.run_id = NEW.created_by_run_id
                  AND materialization.data_asset_id = NEW.data_asset_id
                  AND materialization.data_contract_id = NEW.data_contract_id
                  AND materialization.quality_policy_version_id
                      = NEW.quality_policy_version_id
                  AND materialization.materialization_definition_id
                      = NEW.materialization_definition_id
                  AND run.source_selection_policy_id = NEW.source_selection_policy_id
                  AND run.automation_policy_id IS NOT DISTINCT FROM NEW.automation_policy_id
                  AND run.automation_policy_revision
                      IS NOT DISTINCT FROM NEW.automation_policy_revision
            ) THEN
                RAISE EXCEPTION
                    'DatasetSnapshot 只能引用同一 Run 的 committed AssetMaterialization';
            END IF;
            SELECT count(DISTINCT partition_id)
            INTO partition_count
            FROM json_array_elements_text(NEW.canonical_partition_ids)
                AS item(partition_id)
            JOIN {SCHEMA}.canonical_partitions partition
              ON partition.id = item.partition_id
             AND partition.asset_materialization_id = NEW.asset_materialization_id;
            IF partition_count <> NEW.file_count THEN
                RAISE EXCEPTION
                    'DatasetSnapshot 的 CanonicalPartition 清单不完整或上下文不一致';
            END IF;
            IF to_jsonb(NEW.quality_summary) = '{{}}'::jsonb THEN
                RAISE EXCEPTION 'DatasetSnapshot 必须冻结质量摘要';
            END IF;
            IF (NEW.degraded AND to_jsonb(NEW.fallback_details) = '{{}}'::jsonb)
                OR (NOT NEW.degraded
                    AND to_jsonb(NEW.fallback_details) <> '{{}}'::jsonb) THEN
                RAISE EXCEPTION 'DatasetSnapshot degraded 与 fallback 证据不一致';
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_dataset_snapshots_validate
        BEFORE INSERT ON {SCHEMA}.dataset_snapshots
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.validate_dataset_snapshot()
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.validate_asset_release()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            current_generation integer;
        BEGIN
            SELECT COALESCE(max(generation), 0)
            INTO current_generation
            FROM {SCHEMA}.asset_releases
            WHERE data_asset_id = NEW.data_asset_id
              AND channel = NEW.channel;
            IF NEW.generation <> current_generation + 1 THEN
                RAISE EXCEPTION
                    'AssetRelease generation 必须严格连续，当前为 %',
                    current_generation;
            END IF;
            IF to_jsonb(NEW.fitness_evidence) = '{{}}'::jsonb THEN
                RAISE EXCEPTION 'AssetRelease 必须冻结 fitness evidence';
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_asset_releases_validate
        BEFORE INSERT ON {SCHEMA}.asset_releases
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.validate_asset_release()
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.protect_asset_release_head()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'AssetReleaseHead 不可删除，只能推进';
            END IF;
            IF TG_OP = 'INSERT' THEN
                IF NEW.generation <> 1 OR NEW.lock_version <> 1 THEN
                    RAISE EXCEPTION
                        'AssetReleaseHead 必须从 generation=1、lock_version=1 初始化';
                END IF;
                RETURN NEW;
            END IF;
            IF NEW.data_asset_id IS DISTINCT FROM OLD.data_asset_id
                OR NEW.channel IS DISTINCT FROM OLD.channel THEN
                RAISE EXCEPTION 'AssetReleaseHead 的资产与通道身份不可修改';
            END IF;
            IF NEW.generation <> OLD.generation + 1
                OR NEW.lock_version <> OLD.lock_version + 1
                OR NEW.updated_at <= OLD.updated_at THEN
                RAISE EXCEPTION
                    'AssetReleaseHead 必须按 generation 和 lock_version 严格加一推进';
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_asset_release_heads_protect
        BEFORE INSERT OR UPDATE OR DELETE ON {SCHEMA}.asset_release_heads
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.protect_asset_release_head()
        """
    )


def _create_sqlite_guards() -> None:
    for table_name, prefix in (
        ("dataset_snapshots", "dataset_snapshots"),
        ("asset_releases", "asset_releases"),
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
        CREATE TRIGGER trg_dataset_snapshots_validate
        BEFORE INSERT ON dataset_snapshots
        WHEN
            NOT EXISTS (
                SELECT 1
                FROM asset_materializations materialization
                JOIN data_runs run ON run.id = materialization.run_id
                WHERE materialization.id = NEW.asset_materialization_id
                  AND materialization.status = 'committed'
                  AND materialization.run_id = NEW.created_by_run_id
                  AND materialization.data_asset_id = NEW.data_asset_id
                  AND materialization.data_contract_id = NEW.data_contract_id
                  AND materialization.quality_policy_version_id
                      = NEW.quality_policy_version_id
                  AND materialization.materialization_definition_id
                      = NEW.materialization_definition_id
                  AND run.source_selection_policy_id = NEW.source_selection_policy_id
                  AND run.automation_policy_id IS NEW.automation_policy_id
                  AND run.automation_policy_revision IS NEW.automation_policy_revision
            )
            OR (
                SELECT count(DISTINCT partition.value)
                FROM json_each(NEW.canonical_partition_ids) partition
                JOIN canonical_partitions canonical
                  ON canonical.id = partition.value
                 AND canonical.asset_materialization_id
                     = NEW.asset_materialization_id
            ) <> NEW.file_count
            OR json(NEW.quality_summary) = json('{}')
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
                'DatasetSnapshot 必须引用 committed 物化及完整 canonical 清单'
            );
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_asset_releases_validate
        BEFORE INSERT ON asset_releases
        WHEN
            NEW.generation <> (
                SELECT COALESCE(max(generation), 0) + 1
                FROM asset_releases
                WHERE data_asset_id = NEW.data_asset_id
                  AND channel = NEW.channel
            )
            OR json(NEW.fitness_evidence) = json('{}')
        BEGIN
            SELECT RAISE(
                ABORT,
                'AssetRelease generation 必须连续并冻结 fitness evidence'
            );
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_asset_release_heads_protect_insert
        BEFORE INSERT ON asset_release_heads
        WHEN NEW.generation <> 1 OR NEW.lock_version <> 1
        BEGIN
            SELECT RAISE(
                ABORT,
                'AssetReleaseHead 必须从 generation=1、lock_version=1 初始化'
            );
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_asset_release_heads_protect_update
        BEFORE UPDATE ON asset_release_heads
        WHEN
            NEW.data_asset_id IS NOT OLD.data_asset_id
            OR NEW.channel IS NOT OLD.channel
            OR NEW.generation <> OLD.generation + 1
            OR NEW.lock_version <> OLD.lock_version + 1
            OR NEW.updated_at <= OLD.updated_at
        BEGIN
            SELECT RAISE(
                ABORT,
                'AssetReleaseHead 必须按 generation 和 lock_version 严格加一推进'
            );
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_asset_release_heads_protect_delete
        BEFORE DELETE ON asset_release_heads
        BEGIN
            SELECT RAISE(ABORT, 'AssetReleaseHead 不可删除，只能推进');
        END
        """
    )
