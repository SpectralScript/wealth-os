from __future__ import annotations

import ast
import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlalchemy as sa

import app.models  # noqa: F401
from app.db.base import Base
from app.infrastructure.data import (
    DATA_PLATFORM_NAMING_CONVENTION,
    DATA_PLATFORM_SCHEMA,
    DataAssetModel,
    DataContractModel,
    DataPlatformBase,
    DataPlatformDatabaseConfigurationError,
    MaterializationDefinitionModel,
    MaterializationInputModel,
    SourceConnectorModel,
    SourceHealthCheckModel,
    SourceModel,
    SourceSelectionPolicyEntryModel,
    SourceSelectionPolicyModel,
    SourceStreamModel,
    StreamDefinitionModel,
    data_platform_execution_options,
)

API_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = API_ROOT / "alembic/versions/20260728_0093_data_platform_schema.py"


def run_alembic(
    database_url: str,
    *arguments: str,
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["DATABASE_URL"] = database_url
    environment["DATA_PLATFORM_SCHEMA_TRANSLATE_FOR_TESTS"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=API_ROOT,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
    )


def test_data_platform_metadata_is_isolated_and_schema_qualified() -> None:
    assert DataPlatformBase.metadata is not Base.metadata
    assert DataPlatformBase.metadata.schema == DATA_PLATFORM_SCHEMA
    assert set(DATA_PLATFORM_NAMING_CONVENTION) == {
        "ix",
        "uq",
        "ck",
        "fk",
        "pk",
    }
    assert set(DataPlatformBase.metadata.tables).isdisjoint(Base.metadata.tables)


def test_sqlite_test_mapping_creates_schema_qualified_tables_in_main_database() -> None:
    probe = sa.Table(
        "schema_probe",
        DataPlatformBase.metadata,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
    )
    engine = sa.create_engine("sqlite://")
    options = data_platform_execution_options("sqlite", test_mode=True)

    try:
        with engine.begin() as raw_connection:
            connection = raw_connection.execution_options(**options)
            DataPlatformBase.metadata.create_all(connection, tables=[probe])
            inspector = sa.inspect(connection)

            assert inspector.has_table("schema_probe")
            assert {row["name"] for row in inspector.get_columns("schema_probe")} == {"id", "code"}
            connection.execute(probe.insert().values(id=1, code="ready"))
            assert (
                connection.execute(sa.select(probe.c.code).where(probe.c.id == 1)).scalar_one()
                == "ready"
            )
    finally:
        with engine.begin() as raw_connection:
            connection = raw_connection.execution_options(**options)
            DataPlatformBase.metadata.drop_all(connection, tables=[probe])
        DataPlatformBase.metadata.remove(probe)
        engine.dispose()


def test_sqlite_schema_downgrade_is_rejected_outside_test_mode() -> None:
    with pytest.raises(
        DataPlatformDatabaseConfigurationError,
        match="只能用于测试",
    ):
        data_platform_execution_options("sqlite")

    assert data_platform_execution_options("postgresql") == {}
    assert data_platform_execution_options("postgresql", test_mode=True) == {}
    with pytest.raises(
        DataPlatformDatabaseConfigurationError,
        match="不支持",
    ):
        data_platform_execution_options("mysql")


def test_empty_sqlite_database_upgrade_and_schema_revision_round_trip(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "data-platform-migration.sqlite"
    database_url = f"sqlite:///{database_path}"

    upgrade = run_alembic(database_url, "upgrade", "20260730_0111")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    downgrade = run_alembic(database_url, "downgrade", "20260724_0092")
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    reupgrade = run_alembic(database_url, "upgrade", "head")
    assert reupgrade.returncode == 0, reupgrade.stdout + reupgrade.stderr

    with sqlite3.connect(database_path) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        databases = {row[1] for row in connection.execute("PRAGMA database_list")}

    assert revision == ("20260818_0125",)
    assert databases == {"main"}


def test_postgresql_offline_migration_has_schema_permissions_and_local_search_path() -> None:
    result = run_alembic(
        "postgresql+psycopg://migration:unused@localhost/wealth_quant",
        "upgrade",
        "20260724_0092:20260728_0093",
        "--sql",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    sql = result.stdout
    assert "CREATE SCHEMA IF NOT EXISTS data_platform AUTHORIZATION CURRENT_USER" in sql
    assert "REVOKE CREATE ON SCHEMA data_platform FROM PUBLIC" in sql
    assert "GRANT USAGE, CREATE ON SCHEMA data_platform TO CURRENT_USER" in sql
    assert "SET LOCAL search_path TO data_platform, public" in sql
    assert "ALTER ROLE" not in sql
    assert "ALTER DATABASE" not in sql


def test_postgresql_upgrade_creates_isolated_schema_with_explicit_permissions() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith("postgresql"):
        pytest.skip("仅在隔离 PostgreSQL 测试环境验证实际 schema。")

    upgrade = run_alembic(database_url, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    engine = sa.create_engine(database_url)
    try:
        with engine.connect() as connection:
            schemas = set(sa.inspect(connection).get_schema_names())
            data_platform_tables = set(
                sa.inspect(connection).get_table_names(schema=DATA_PLATFORM_SCHEMA)
            )
            partial_unique_indexes = {
                row.indexname: row.indexdef
                for row in connection.execute(
                    sa.text(
                        "SELECT indexname, indexdef "
                        "FROM pg_indexes "
                        "WHERE schemaname = 'data_platform' "
                        "AND indexname IN ("
                        "'uq_source_connectors_active_code', "
                        "'uq_stream_definitions_active_key', "
                        "'uq_data_contracts_active_asset', "
                        "'uq_materialization_definitions_active_code', "
                        "'uq_source_selection_policies_active_contract', "
                        "'uq_asset_check_definitions_active_code', "
                        "'uq_quality_policy_versions_active_contract', "
                        "'uq_data_automation_policies_operational_key', "
                        "'uq_data_execution_attempts_active_task'"
                        ")"
                    )
                )
            }
            source_stream_foreign_keys = {
                tuple(foreign_key["constrained_columns"])
                for foreign_key in sa.inspect(connection).get_foreign_keys(
                    "source_streams",
                    schema=DATA_PLATFORM_SCHEMA,
                )
            }
            immutable_health_trigger_count = connection.execute(
                sa.text(
                    "SELECT count(*) "
                    "FROM pg_trigger trigger "
                    "JOIN pg_class relation ON relation.oid = trigger.tgrelid "
                    "JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace "
                    "WHERE namespace.nspname = 'data_platform' "
                    "AND relation.relname = 'source_health_checks' "
                    "AND trigger.tgname = 'trg_source_health_checks_immutable' "
                    "AND NOT trigger.tgisinternal"
                )
            ).scalar_one()
            asset_identity_trigger_count = connection.execute(
                sa.text(
                    "SELECT count(*) "
                    "FROM pg_trigger trigger "
                    "JOIN pg_class relation ON relation.oid = trigger.tgrelid "
                    "JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace "
                    "WHERE namespace.nspname = 'data_platform' "
                    "AND relation.relname = 'data_assets' "
                    "AND trigger.tgname = 'trg_data_assets_protect_identity' "
                    "AND NOT trigger.tgisinternal"
                )
            ).scalar_one()
            contract_revision_trigger_count = connection.execute(
                sa.text(
                    "SELECT count(*) "
                    "FROM pg_trigger trigger "
                    "JOIN pg_class relation ON relation.oid = trigger.tgrelid "
                    "JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace "
                    "WHERE namespace.nspname = 'data_platform' "
                    "AND relation.relname = 'data_contracts' "
                    "AND trigger.tgname = 'trg_data_contracts_protect_revision' "
                    "AND NOT trigger.tgisinternal"
                )
            ).scalar_one()
            materialization_definition_trigger_count = connection.execute(
                sa.text(
                    "SELECT count(*) "
                    "FROM pg_trigger trigger "
                    "JOIN pg_class relation ON relation.oid = trigger.tgrelid "
                    "JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace "
                    "WHERE namespace.nspname = 'data_platform' "
                    "AND relation.relname = 'materialization_definitions' "
                    "AND trigger.tgname = 'trg_materialization_definitions_protect' "
                    "AND NOT trigger.tgisinternal"
                )
            ).scalar_one()
            materialization_input_trigger_count = connection.execute(
                sa.text(
                    "SELECT count(*) "
                    "FROM pg_trigger trigger "
                    "JOIN pg_class relation ON relation.oid = trigger.tgrelid "
                    "JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace "
                    "WHERE namespace.nspname = 'data_platform' "
                    "AND relation.relname = 'materialization_inputs' "
                    "AND trigger.tgname = 'trg_materialization_inputs_protect' "
                    "AND NOT trigger.tgisinternal"
                )
            ).scalar_one()
            source_selection_policy_trigger_count = connection.execute(
                sa.text(
                    "SELECT count(*) "
                    "FROM pg_trigger trigger "
                    "JOIN pg_class relation ON relation.oid = trigger.tgrelid "
                    "JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace "
                    "WHERE namespace.nspname = 'data_platform' "
                    "AND relation.relname = 'source_selection_policies' "
                    "AND trigger.tgname = 'trg_source_selection_policies_protect' "
                    "AND NOT trigger.tgisinternal"
                )
            ).scalar_one()
            source_selection_entry_trigger_count = connection.execute(
                sa.text(
                    "SELECT count(*) "
                    "FROM pg_trigger trigger "
                    "JOIN pg_class relation ON relation.oid = trigger.tgrelid "
                    "JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace "
                    "WHERE namespace.nspname = 'data_platform' "
                    "AND relation.relname = 'source_selection_policy_entries' "
                    "AND trigger.tgname = 'trg_source_selection_entries_protect' "
                    "AND NOT trigger.tgisinternal"
                )
            ).scalar_one()
            quality_trigger_names = {
                row.tgname
                for row in connection.execute(
                    sa.text(
                        "SELECT trigger.tgname "
                        "FROM pg_trigger trigger "
                        "JOIN pg_class relation ON relation.oid = trigger.tgrelid "
                        "JOIN pg_namespace namespace "
                        "ON namespace.oid = relation.relnamespace "
                        "WHERE namespace.nspname = 'data_platform' "
                        "AND trigger.tgname IN ("
                        "'trg_asset_check_definitions_protect', "
                        "'trg_quality_policy_versions_protect', "
                        "'trg_quality_policy_check_specs_protect', "
                        "'trg_asset_check_results_immutable', "
                        "'trg_quality_issues_protect', "
                        "'trg_quality_issue_result_links_protect'"
                        ") AND NOT trigger.tgisinternal"
                    )
                )
            }
            orchestration_trigger_names = {
                row.tgname
                for row in connection.execute(
                    sa.text(
                        "SELECT trigger.tgname "
                        "FROM pg_trigger trigger "
                        "JOIN pg_class relation ON relation.oid = trigger.tgrelid "
                        "JOIN pg_namespace namespace "
                        "ON namespace.oid = relation.relnamespace "
                        "WHERE namespace.nspname = 'data_platform' "
                        "AND trigger.tgname IN ("
                        "'trg_data_automation_policies_protect', "
                        "'trg_data_runs_protect', "
                        "'trg_run_partitions_protect', "
                        "'trg_data_task_runs_protect', "
                        "'trg_data_execution_attempts_protect'"
                        ") AND NOT trigger.tgisinternal"
                    )
                )
            }
            materialization_fact_trigger_names = {
                row.tgname
                for row in connection.execute(
                    sa.text(
                        "SELECT trigger.tgname "
                        "FROM pg_trigger trigger "
                        "JOIN pg_class relation ON relation.oid = trigger.tgrelid "
                        "JOIN pg_namespace namespace "
                        "ON namespace.oid = relation.relnamespace "
                        "WHERE namespace.nspname = 'data_platform' "
                        "AND trigger.tgname IN ("
                        "'trg_raw_objects_immutable', "
                        "'trg_extraction_events_immutable', "
                        "'trg_canonical_partitions_immutable', "
                        "'trg_asset_materializations_protect'"
                        ") AND NOT trigger.tgisinternal"
                    )
                )
            }
            release_trigger_names = {
                row.tgname
                for row in connection.execute(
                    sa.text(
                        "SELECT trigger.tgname "
                        "FROM pg_trigger trigger "
                        "JOIN pg_class relation ON relation.oid = trigger.tgrelid "
                        "JOIN pg_namespace namespace "
                        "ON namespace.oid = relation.relnamespace "
                        "WHERE namespace.nspname = 'data_platform' "
                        "AND trigger.tgname IN ("
                        "'trg_dataset_snapshots_immutable', "
                        "'trg_dataset_snapshots_validate', "
                        "'trg_asset_releases_immutable', "
                        "'trg_asset_releases_validate', "
                        "'trg_asset_release_heads_protect'"
                        ") AND NOT trigger.tgisinternal"
                    )
                )
            }
            lineage_trigger_names = {
                row.tgname
                for row in connection.execute(
                    sa.text(
                        "SELECT trigger.tgname "
                        "FROM pg_trigger trigger "
                        "JOIN pg_class relation ON relation.oid = trigger.tgrelid "
                        "JOIN pg_namespace namespace "
                        "ON namespace.oid = relation.relnamespace "
                        "WHERE namespace.nspname = 'data_platform' "
                        "AND trigger.tgname IN ("
                        "'trg_lineage_events_immutable', "
                        "'trg_lineage_events_validate', "
                        "'trg_data_query_receipts_immutable', "
                        "'trg_data_query_receipts_validate'"
                        ") AND NOT trigger.tgisinternal"
                    )
                )
            }
            asset_check_run_foreign_keys = {
                tuple(foreign_key["constrained_columns"])
                for foreign_key in sa.inspect(connection).get_foreign_keys(
                    "asset_check_results",
                    schema=DATA_PLATFORM_SCHEMA,
                )
                if foreign_key["name"] == "fk_asset_check_results_run_context"
            }
            asset_check_materialization_foreign_keys = {
                tuple(foreign_key["constrained_columns"])
                for foreign_key in sa.inspect(connection).get_foreign_keys(
                    "asset_check_results",
                    schema=DATA_PLATFORM_SCHEMA,
                )
                if foreign_key["name"]
                == "fk_asset_check_results_materialization_context"
            }
            current_role_permissions = connection.execute(
                sa.text(
                    "SELECT "
                    "has_schema_privilege(current_user, 'data_platform', 'USAGE'), "
                    "has_schema_privilege(current_user, 'data_platform', 'CREATE')"
                )
            ).one()
            public_can_create = connection.execute(
                sa.text("SELECT has_schema_privilege('public', 'data_platform', 'CREATE')")
            ).scalar_one()
    finally:
        engine.dispose()

    assert DATA_PLATFORM_SCHEMA in schemas
    assert {
        "data_assets",
        "data_contracts",
        "data_sources",
        "materialization_definitions",
        "materialization_inputs",
        "source_connectors",
        "source_health_checks",
        "source_selection_policies",
        "source_selection_policy_entries",
        "asset_check_definitions",
        "quality_policy_versions",
        "quality_policy_check_specs",
        "asset_check_results",
        "quality_issues",
        "quality_issue_result_links",
        "data_automation_policies",
        "data_runs",
        "run_partitions",
        "data_task_runs",
        "data_execution_attempts",
        "raw_objects",
        "extraction_events",
        "asset_materializations",
        "canonical_partitions",
        "dataset_snapshots",
        "asset_releases",
        "asset_release_heads",
        "lineage_events",
        "data_query_receipts",
        "source_streams",
        "stream_definitions",
    } <= data_platform_tables
    assert set(partial_unique_indexes) == {
        "uq_data_contracts_active_asset",
        "uq_materialization_definitions_active_code",
        "uq_source_selection_policies_active_contract",
        "uq_asset_check_definitions_active_code",
        "uq_quality_policy_versions_active_contract",
        "uq_data_automation_policies_operational_key",
        "uq_data_execution_attempts_active_task",
        "uq_source_connectors_active_code",
        "uq_stream_definitions_active_key",
    }
    assert all(
        "UNIQUE INDEX" in definition and "WHERE" in definition
        for definition in partial_unique_indexes.values()
    )
    assert source_stream_foreign_keys == {
        ("source_id", "source_connector_id"),
        ("stream_definition_id", "source_connector_id"),
    }
    assert immutable_health_trigger_count == 1
    assert asset_identity_trigger_count == 1
    assert contract_revision_trigger_count == 1
    assert materialization_definition_trigger_count == 1
    assert materialization_input_trigger_count == 1
    assert source_selection_policy_trigger_count == 1
    assert source_selection_entry_trigger_count == 1
    assert quality_trigger_names == {
        "trg_asset_check_definitions_protect",
        "trg_quality_policy_versions_protect",
        "trg_quality_policy_check_specs_protect",
        "trg_asset_check_results_immutable",
        "trg_quality_issues_protect",
        "trg_quality_issue_result_links_protect",
    }
    assert orchestration_trigger_names == {
        "trg_data_automation_policies_protect",
        "trg_data_runs_protect",
        "trg_run_partitions_protect",
        "trg_data_task_runs_protect",
        "trg_data_execution_attempts_protect",
    }
    assert materialization_fact_trigger_names == {
        "trg_raw_objects_immutable",
        "trg_extraction_events_immutable",
        "trg_canonical_partitions_immutable",
        "trg_asset_materializations_protect",
    }
    assert release_trigger_names == {
        "trg_dataset_snapshots_immutable",
        "trg_dataset_snapshots_validate",
        "trg_asset_releases_immutable",
        "trg_asset_releases_validate",
        "trg_asset_release_heads_protect",
    }
    assert lineage_trigger_names == {
        "trg_lineage_events_immutable",
        "trg_lineage_events_validate",
        "trg_data_query_receipts_immutable",
        "trg_data_query_receipts_validate",
    }
    assert asset_check_run_foreign_keys == {
        (
            "run_id",
            "data_asset_id",
            "data_contract_id",
            "quality_policy_version_id",
        )
    }
    assert asset_check_materialization_foreign_keys == {
        (
            "asset_materialization_id",
            "run_id",
            "data_asset_id",
            "data_contract_id",
            "quality_policy_version_id",
        )
    }
    assert current_role_permissions == (True, True)
    assert public_can_create is False


def test_postgresql_health_check_trigger_rejects_update() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith("postgresql"):
        pytest.skip("仅在隔离 PostgreSQL 测试环境验证不可变健康事实。")

    upgrade = run_alembic(database_url, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    connector_id = "81000000-0000-0000-0000-000000000001"
    stream_definition_id = "82000000-0000-0000-0000-000000000001"
    source_id = "83000000-0000-0000-0000-000000000001"
    source_stream_id = "84000000-0000-0000-0000-000000000001"
    health_check_id = "85000000-0000-0000-0000-000000000001"
    checked_at = datetime(2026, 7, 29, 9, tzinfo=UTC)
    engine = sa.create_engine(database_url)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.execute(
                    SourceConnectorModel.__table__.insert().values(
                        id=connector_id,
                        code="postgres_trigger_probe",
                        revision=1,
                        implementation_ref="postgres_trigger_probe",
                        connector_version="1.0.0",
                        capability_schema={"type": "object"},
                        config_schema={"type": "object"},
                        credential_schema={"type": "object"},
                        status="active",
                        created_at=checked_at,
                    )
                )
                connection.execute(
                    StreamDefinitionModel.__table__.insert().values(
                        id=stream_definition_id,
                        source_connector_id=connector_id,
                        stream_key="probe",
                        revision=1,
                        capability_code="probe",
                        request_schema={"type": "object"},
                        response_schema_hash=f"sha256:{'a' * 64}",
                        pagination_mode="none",
                        page_limit=None,
                        default_rate_limit_policy={},
                        timeout_policy={},
                        retry_policy={},
                        supports_incremental=False,
                        supports_backfill=False,
                        license_scope={},
                        retention_constraints={},
                        status="active",
                        created_at=checked_at,
                    )
                )
                connection.execute(
                    SourceModel.__table__.insert().values(
                        id=source_id,
                        source_connector_id=connector_id,
                        connector_code="postgres_trigger_probe",
                        source_key="postgres_trigger_probe",
                        name="PostgreSQL trigger probe",
                        environment="test",
                        credential_ref="vault://test/postgres-trigger-probe",
                        config={},
                        enabled=True,
                        health_status="unknown",
                        quota_policy={},
                        compliance_policy={},
                        created_by="system:test",
                        updated_by="system:test",
                        lock_version=1,
                        created_at=checked_at,
                        updated_at=checked_at,
                    )
                )
                connection.execute(
                    SourceStreamModel.__table__.insert().values(
                        id=source_stream_id,
                        source_id=source_id,
                        stream_definition_id=stream_definition_id,
                        source_connector_id=connector_id,
                        enabled=True,
                        rate_limit_override={},
                        timeout_override={},
                        coverage_constraints={},
                        permission_evidence={},
                        health_status="unknown",
                        lock_version=1,
                        created_at=checked_at,
                        updated_at=checked_at,
                    )
                )
                connection.execute(
                    SourceHealthCheckModel.__table__.insert().values(
                        id=health_check_id,
                        source_id=source_id,
                        source_stream_id=source_stream_id,
                        kind="connectivity",
                        status="healthy",
                        latency_ms=10,
                        quota_summary={},
                        checked_at=checked_at,
                        created_at=checked_at,
                    )
                )
                with pytest.raises(sa.exc.DBAPIError, match="不可变追加事实"):
                    connection.execute(
                        SourceHealthCheckModel.__table__.update()
                        .where(SourceHealthCheckModel.id == health_check_id)
                        .values(latency_ms=11)
                    )
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_postgresql_asset_and_contract_triggers_protect_published_identity() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith("postgresql"):
        pytest.skip("仅在隔离 PostgreSQL 测试环境验证资产与契约不可变性。")

    upgrade = run_alembic(database_url, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    asset_id = "86000000-0000-0000-0000-000000000001"
    contract_id = "87000000-0000-0000-0000-000000000001"
    observed_at = datetime(2026, 7, 29, 10, tzinfo=UTC)
    schema_definition = {
        "fields": [
            {
                "name": field_name,
                "type": "timestamp" if field_name.endswith("_at") else "uuid",
                "unit": None,
                "nullable": False,
                "description": field_name,
            }
            for field_name in (
                "instrument_id",
                "effective_at",
                "known_at",
                "ingested_at",
            )
        ]
    }
    engine = sa.create_engine(database_url)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.execute(
                    DataAssetModel.__table__.insert().values(
                        id=asset_id,
                        asset_key="postgres_asset_guard_probe",
                        name="PostgreSQL asset guard probe",
                        description="验证稳定资产身份 trigger。",
                        domain="test",
                        owner="system:test",
                        asset_kind="timeseries",
                        classification="internal",
                        visibility="private",
                        status="active",
                        created_at=observed_at,
                        updated_at=observed_at,
                    )
                )
                connection.execute(
                    DataContractModel.__table__.insert().values(
                        id=contract_id,
                        data_asset_id=asset_id,
                        version=1,
                        status="active",
                        schema_definition=schema_definition,
                        schema_hash=f"sha256:{'c' * 64}",
                        primary_key=["instrument_id", "effective_at"],
                        entity_keys=["instrument_id"],
                        grain={"description": "probe"},
                        partition_spec={"fields": ["effective_at"]},
                        sort_spec={"fields": ["instrument_id"]},
                        effective_time_field="effective_at",
                        known_time_field="known_at",
                        ingested_time_field="ingested_at",
                        timezone="UTC",
                        frequency="1d",
                        currency_semantics={},
                        normalization_semantics={},
                        contract_constraints={},
                        freshness_policy={},
                        retention_policy={},
                        storage_policy={"format": "parquet"},
                        preview_policy={},
                        access_policy={"purposes": ["test"]},
                        compatibility=None,
                        definition_hash=f"sha256:{'d' * 64}",
                        created_by="system:test",
                        published_at=observed_at,
                        created_at=observed_at,
                    )
                )

                contract_savepoint = connection.begin_nested()
                try:
                    with pytest.raises(sa.exc.DBAPIError, match="必须创建新 version"):
                        connection.execute(
                            DataContractModel.__table__.update()
                            .where(DataContractModel.id == contract_id)
                            .values(storage_policy={"format": "csv"})
                        )
                finally:
                    if contract_savepoint.is_active:
                        contract_savepoint.rollback()

                asset_savepoint = connection.begin_nested()
                try:
                    with pytest.raises(sa.exc.DBAPIError, match="永久目录身份"):
                        connection.execute(
                            DataAssetModel.__table__.delete().where(DataAssetModel.id == asset_id)
                        )
                finally:
                    if asset_savepoint.is_active:
                        asset_savepoint.rollback()
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_postgresql_materialization_triggers_freeze_definition_and_inputs() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith("postgresql"):
        pytest.skip("仅在隔离 PostgreSQL 测试环境验证物化定义和输入不可变性。")

    upgrade = run_alembic(database_url, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    asset_id = "88000000-0000-0000-0000-000000000001"
    contract_id = "89000000-0000-0000-0000-000000000001"
    definition_id = "8a000000-0000-0000-0000-000000000001"
    observed_at = datetime(2026, 7, 29, 11, tzinfo=UTC)
    schema_definition = {
        "fields": [
            {
                "name": field_name,
                "type": "timestamp" if field_name.endswith("_at") else "uuid",
                "unit": None,
                "nullable": False,
                "description": field_name,
            }
            for field_name in (
                "instrument_id",
                "effective_at",
                "known_at",
                "ingested_at",
            )
        ]
    }
    engine = sa.create_engine(database_url)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.execute(
                    DataAssetModel.__table__.insert().values(
                        id=asset_id,
                        asset_key="postgres_materialization_guard_probe",
                        name="PostgreSQL materialization guard probe",
                        description="验证物化定义 trigger。",
                        domain="test",
                        owner="system:test",
                        asset_kind="timeseries",
                        classification="internal",
                        visibility="private",
                        status="active",
                        created_at=observed_at,
                        updated_at=observed_at,
                    )
                )
                connection.execute(
                    DataContractModel.__table__.insert().values(
                        id=contract_id,
                        data_asset_id=asset_id,
                        version=1,
                        status="draft",
                        schema_definition=schema_definition,
                        schema_hash=f"sha256:{'e' * 64}",
                        primary_key=["instrument_id", "effective_at"],
                        entity_keys=["instrument_id"],
                        grain={"description": "probe"},
                        partition_spec={"fields": ["effective_at"]},
                        sort_spec={"fields": ["instrument_id"]},
                        effective_time_field="effective_at",
                        known_time_field="known_at",
                        ingested_time_field="ingested_at",
                        timezone="UTC",
                        frequency="1d",
                        currency_semantics={},
                        normalization_semantics={},
                        contract_constraints={},
                        freshness_policy={},
                        retention_policy={},
                        storage_policy={"format": "parquet"},
                        preview_policy={},
                        access_policy={"purposes": ["test"]},
                        compatibility=None,
                        definition_hash=f"sha256:{'f' * 64}",
                        created_by="system:test",
                        created_at=observed_at,
                    )
                )
                connection.execute(
                    MaterializationDefinitionModel.__table__.insert().values(
                        id=definition_id,
                        data_contract_id=contract_id,
                        code="postgres_materialization_guard_probe",
                        version=1,
                        status="draft",
                        materialization_kind="ingestion",
                        transform_ref="postgres_materialization_transform",
                        transform_version=1,
                        code_hash=f"sha256:{'1' * 64}",
                        parameter_schema={
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {},
                        },
                        default_parameters={},
                        output_schema_hash=f"sha256:{'e' * 64}",
                        resource_policy={
                            "memory_mb": 128,
                            "timeout_seconds": 60,
                            "max_rows": 1000,
                            "max_output_bytes": 1_000_000,
                        },
                        partition_planner_ref="daily_range_planner",
                        asset_check_codes=[],
                        deterministic=True,
                        definition_hash=f"sha256:{'2' * 64}",
                        created_by="system:test",
                        created_at=observed_at,
                    )
                )
                connection.execute(
                    MaterializationInputModel.__table__.insert().values(
                        materialization_definition_id=definition_id,
                        input_name="bars",
                        sequence=1,
                        input_kind="source_stream",
                        stream_capability_code="equity_daily_bar",
                        required=True,
                        join_role="primary",
                        request_mapping={},
                        selection_policy={},
                        required_schema_hash=f"sha256:{'3' * 64}",
                        allow_empty=False,
                        completeness_rule={"mode": "all_pages"},
                    )
                )
                connection.execute(
                    MaterializationDefinitionModel.__table__.update()
                    .where(MaterializationDefinitionModel.id == definition_id)
                    .values(status="testing")
                )
                connection.execute(
                    MaterializationDefinitionModel.__table__.update()
                    .where(MaterializationDefinitionModel.id == definition_id)
                    .values(status="active", activated_at=observed_at)
                )

                definition_savepoint = connection.begin_nested()
                try:
                    with pytest.raises(sa.exc.DBAPIError, match="必须创建新 version"):
                        connection.execute(
                            MaterializationDefinitionModel.__table__.update()
                            .where(MaterializationDefinitionModel.id == definition_id)
                            .values(transform_version=2)
                        )
                finally:
                    if definition_savepoint.is_active:
                        definition_savepoint.rollback()

                input_savepoint = connection.begin_nested()
                try:
                    with pytest.raises(sa.exc.DBAPIError, match="只有 draft"):
                        connection.execute(
                            MaterializationInputModel.__table__.update()
                            .where(
                                MaterializationInputModel.materialization_definition_id
                                == definition_id
                            )
                            .values(selection_policy={"coverage": "full"})
                        )
                finally:
                    if input_savepoint.is_active:
                        input_savepoint.rollback()
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_postgresql_source_selection_triggers_freeze_policy_and_entries() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith("postgresql"):
        pytest.skip("仅在隔离 PostgreSQL 测试环境验证来源选择政策不可变性。")

    upgrade = run_alembic(database_url, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    asset_id = "8b000000-0000-0000-0000-000000000001"
    contract_id = "8c000000-0000-0000-0000-000000000001"
    definition_id = "8d000000-0000-0000-0000-000000000001"
    connector_id = "8e000000-0000-0000-0000-000000000001"
    source_id = "8f000000-0000-0000-0000-000000000001"
    policy_id = "90000000-0000-0000-0000-000000000001"
    observed_at = datetime(2026, 7, 29, 12, tzinfo=UTC)
    schema_definition = {
        "fields": [
            {
                "name": field_name,
                "type": "timestamp" if field_name.endswith("_at") else "uuid",
                "unit": None,
                "nullable": False,
                "description": field_name,
            }
            for field_name in (
                "instrument_id",
                "effective_at",
                "known_at",
                "ingested_at",
            )
        ]
    }
    engine = sa.create_engine(database_url)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.execute(
                    SourceConnectorModel.__table__.insert().values(
                        id=connector_id,
                        code="postgres_selection_guard_connector",
                        revision=1,
                        implementation_ref="postgres_selection_guard_connector",
                        connector_version="1.0.0",
                        capability_schema={"type": "object"},
                        config_schema={"type": "object"},
                        credential_schema={"type": "object"},
                        status="active",
                        created_at=observed_at,
                    )
                )
                connection.execute(
                    SourceModel.__table__.insert().values(
                        id=source_id,
                        source_connector_id=connector_id,
                        connector_code="postgres_selection_guard_connector",
                        source_key="postgres_selection_guard_source",
                        name="PostgreSQL selection guard source",
                        environment="test",
                        credential_ref="vault://test/postgres-selection-guard",
                        config={},
                        enabled=True,
                        health_status="healthy",
                        quota_policy={},
                        compliance_policy={},
                        created_by="system:test",
                        updated_by="system:test",
                        lock_version=1,
                        created_at=observed_at,
                        updated_at=observed_at,
                    )
                )
                connection.execute(
                    DataAssetModel.__table__.insert().values(
                        id=asset_id,
                        asset_key="postgres_selection_guard_asset",
                        name="PostgreSQL selection guard asset",
                        description="验证来源选择政策 trigger。",
                        domain="test",
                        owner="system:test",
                        asset_kind="timeseries",
                        classification="internal",
                        visibility="private",
                        status="active",
                        created_at=observed_at,
                        updated_at=observed_at,
                    )
                )
                connection.execute(
                    DataContractModel.__table__.insert().values(
                        id=contract_id,
                        data_asset_id=asset_id,
                        version=1,
                        status="active",
                        schema_definition=schema_definition,
                        schema_hash=f"sha256:{'4' * 64}",
                        primary_key=["instrument_id", "effective_at"],
                        entity_keys=["instrument_id"],
                        grain={},
                        partition_spec={},
                        sort_spec={},
                        effective_time_field="effective_at",
                        known_time_field="known_at",
                        ingested_time_field="ingested_at",
                        timezone="UTC",
                        frequency="1d",
                        currency_semantics={},
                        normalization_semantics={},
                        contract_constraints={},
                        freshness_policy={},
                        retention_policy={},
                        storage_policy={},
                        preview_policy={},
                        access_policy={},
                        compatibility=None,
                        definition_hash=f"sha256:{'5' * 64}",
                        created_by="system:test",
                        published_at=observed_at,
                        created_at=observed_at,
                    )
                )
                connection.execute(
                    MaterializationDefinitionModel.__table__.insert().values(
                        id=definition_id,
                        data_contract_id=contract_id,
                        code="postgres_selection_guard_definition",
                        version=1,
                        status="active",
                        materialization_kind="ingestion",
                        transform_ref="postgres_selection_guard_transform",
                        transform_version=1,
                        code_hash=f"sha256:{'6' * 64}",
                        parameter_schema={
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {},
                        },
                        default_parameters={},
                        output_schema_hash=f"sha256:{'4' * 64}",
                        resource_policy={
                            "memory_mb": 128,
                            "timeout_seconds": 60,
                            "max_rows": 1000,
                            "max_output_bytes": 1_000_000,
                        },
                        partition_planner_ref="daily_range_planner",
                        asset_check_codes=[],
                        deterministic=True,
                        definition_hash=f"sha256:{'7' * 64}",
                        created_by="system:test",
                        created_at=observed_at,
                        activated_at=observed_at,
                    )
                )
                connection.execute(
                    SourceSelectionPolicyModel.__table__.insert().values(
                        id=policy_id,
                        data_asset_id=asset_id,
                        data_contract_id=contract_id,
                        version=1,
                        status="draft",
                        selection_granularity="run",
                        fallback_policy={
                            "enabled": False,
                            "max_candidates_per_partition": 0,
                            "mark_degraded": False,
                            "require_difference_evidence": False,
                        },
                        mixed_source_policy={
                            "mode": "single_source",
                            "manifest_attribution_required": True,
                            "field_level_mixing_allowed": False,
                        },
                        quality_thresholds={},
                        quota_budget={},
                        manual_approval_rules={},
                        definition_hash=f"sha256:{'8' * 64}",
                        created_by="system:test",
                        created_at=observed_at,
                    )
                )
                connection.execute(
                    SourceSelectionPolicyEntryModel.__table__.insert().values(
                        source_selection_policy_id=policy_id,
                        priority=1,
                        data_contract_id=contract_id,
                        role="primary",
                        materialization_definition_id=definition_id,
                        source_id=source_id,
                        source_stream_id=None,
                        coverage_filter={"dimensions": {}},
                        enabled=True,
                    )
                )
                connection.execute(
                    SourceSelectionPolicyModel.__table__.update()
                    .where(SourceSelectionPolicyModel.id == policy_id)
                    .values(status="validating")
                )
                connection.execute(
                    SourceSelectionPolicyModel.__table__.update()
                    .where(SourceSelectionPolicyModel.id == policy_id)
                    .values(status="active", activated_at=observed_at)
                )

                policy_savepoint = connection.begin_nested()
                try:
                    with pytest.raises(sa.exc.DBAPIError, match="必须创建新 version"):
                        connection.execute(
                            SourceSelectionPolicyModel.__table__.update()
                            .where(SourceSelectionPolicyModel.id == policy_id)
                            .values(selection_granularity="partition")
                        )
                finally:
                    if policy_savepoint.is_active:
                        policy_savepoint.rollback()

                entry_savepoint = connection.begin_nested()
                try:
                    with pytest.raises(sa.exc.DBAPIError, match="只有 draft"):
                        connection.execute(
                            SourceSelectionPolicyEntryModel.__table__.update()
                            .where(
                                SourceSelectionPolicyEntryModel.source_selection_policy_id
                                == policy_id
                            )
                            .values(priority=2)
                        )
                finally:
                    if entry_savepoint.is_active:
                        entry_savepoint.rollback()
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_schema_downgrade_uses_restrict_instead_of_cascade() -> None:
    source = MIGRATION_PATH.read_text(encoding="utf-8")

    assert "DROP SCHEMA IF EXISTS {DATA_PLATFORM_SCHEMA} RESTRICT" in source
    assert "CASCADE" not in source


def test_alembic_tracks_both_legacy_and_data_platform_metadata() -> None:
    source = (API_ROOT / "alembic/env.py").read_text(encoding="utf-8")

    assert "target_metadata = (Base.metadata, DataPlatformBase.metadata)" in source
    assert 'TEST_SCHEMA_TRANSLATION_ENV = "DATA_PLATFORM_SCHEMA_TRANSLATE_FOR_TESTS"' in source
    assert 'data_platform_execution_options("sqlite", test_mode=True)' in source
    assert "get_settings" not in source


def test_legacy_and_data_platform_metadata_have_no_cross_generation_foreign_keys() -> None:
    old_to_new = [
        f"{table.fullname}.{foreign_key.parent.name}"
        for table in Base.metadata.tables.values()
        for foreign_key in table.foreign_keys
        if foreign_key.target_fullname.startswith(f"{DATA_PLATFORM_SCHEMA}.")
    ]
    old_table_names = {table.fullname for table in Base.metadata.tables.values()}
    new_to_old = [
        f"{table.fullname}.{foreign_key.parent.name}"
        for table in DataPlatformBase.metadata.tables.values()
        for foreign_key in table.foreign_keys
        if foreign_key.target_fullname in old_table_names
    ]

    assert old_to_new == []
    assert new_to_old == []


def test_schema_foundation_migration_does_not_create_g1_business_tables() -> None:
    source = MIGRATION_PATH.read_text(encoding="utf-8")

    assert "op.create_table" not in source
    assert "op.create_index" not in source


def test_data_platform_migration_identifiers_fit_postgresql_limit() -> None:
    violations: list[str] = []
    migration_paths = sorted((API_ROOT / "alembic/versions").glob("202607*.py"))
    for path in migration_paths:
        revision_number = int(path.stem.split("_", maxsplit=2)[1])
        if revision_number < 93:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for keyword in node.keywords:
                if (
                    keyword.arg == "name"
                    and isinstance(keyword.value, ast.Constant)
                    and isinstance(keyword.value.value, str)
                    and len(keyword.value.value) > 63
                ):
                    violations.append(f"{path.name}:{keyword.value.value}")

    assert violations == []
