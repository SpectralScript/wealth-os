from __future__ import annotations

import ast
import inspect
import os
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlalchemy as sa

import app.application.data as application
import app.infrastructure.data as infrastructure
from app.application.data import (
    DataConcurrencyError,
    DataPlatformUnitOfWork,
    DataUnitOfWorkStateError,
)
from app.domain.data import (
    ConnectorCode,
    ConnectorImplementationRef,
    CredentialRef,
    PublishedDefinitionStatus,
    Source,
    SourceConnector,
    SourceEnvironment,
    SourceHealthStatus,
    SourceKey,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)

NOW = datetime(2026, 7, 29, 16, tzinfo=UTC)
SOURCE_ID = "a1000000-0000-0000-0000-000000000001"
OBJECT_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}

REPOSITORY_BINDINGS = {
    "control_audits": (
        "ControlAuditRepository",
        "SqlAlchemyControlAuditRepository",
    ),
    "catalog_revisions": (
        "CatalogRevisionRepository",
        "SqlAlchemyCatalogRevisionRepository",
    ),
    "source_connectors": (
        "SourceConnectorRepository",
        "SqlAlchemySourceConnectorRepository",
    ),
    "source_configuration_audits": (
        "SourceConfigurationAuditRepository",
        "SqlAlchemySourceConfigurationAuditRepository",
    ),
    "stream_definitions": (
        "StreamDefinitionRepository",
        "SqlAlchemyStreamDefinitionRepository",
    ),
    "sources": ("SourceRepository", "SqlAlchemySourceRepository"),
    "source_streams": ("SourceStreamRepository", "SqlAlchemySourceStreamRepository"),
    "source_health_checks": (
        "SourceHealthCheckRepository",
        "SqlAlchemySourceHealthCheckRepository",
    ),
    "data_assets": ("DataAssetRepository", "SqlAlchemyDataAssetRepository"),
    "data_contracts": ("DataContractRepository", "SqlAlchemyDataContractRepository"),
    "materialization_definitions": (
        "MaterializationDefinitionRepository",
        "SqlAlchemyMaterializationDefinitionRepository",
    ),
    "source_selection_policies": (
        "SourceSelectionPolicyRepository",
        "SqlAlchemySourceSelectionPolicyRepository",
    ),
    "asset_check_definitions": (
        "AssetCheckDefinitionRepository",
        "SqlAlchemyAssetCheckDefinitionRepository",
    ),
    "quality_policy_versions": (
        "QualityPolicyVersionRepository",
        "SqlAlchemyQualityPolicyVersionRepository",
    ),
    "asset_check_results": (
        "AssetCheckResultRepository",
        "SqlAlchemyAssetCheckResultRepository",
    ),
    "quality_issues": ("QualityIssueRepository", "SqlAlchemyQualityIssueRepository"),
    "automation_policies": (
        "AutomationPolicyRepository",
        "SqlAlchemyAutomationPolicyRepository",
    ),
    "automation_firings": (
        "AutomationFiringRepository",
        "SqlAlchemyAutomationFiringRepository",
    ),
    "data_runs": ("DataRunRepository", "SqlAlchemyDataRunRepository"),
    "outbox_events": (
        "DataOutboxEventRepository",
        "SqlAlchemyDataOutboxEventRepository",
    ),
    "run_partitions": ("RunPartitionRepository", "SqlAlchemyRunPartitionRepository"),
    "data_watermarks": (
        "DataWatermarkRepository",
        "SqlAlchemyDataWatermarkRepository",
    ),
    "source_quota_accounts": (
        "SourceQuotaAccountRepository",
        "SqlAlchemySourceQuotaAccountRepository",
    ),
    "source_quota_ledger": (
        "SourceQuotaLedgerRepository",
        "SqlAlchemySourceQuotaLedgerRepository",
    ),
    "source_replica_coverage": (
        "SourceReplicaCoverageRepository",
        "SqlAlchemySourceReplicaCoverageRepository",
    ),
    "data_task_runs": ("DataTaskRunRepository", "SqlAlchemyDataTaskRunRepository"),
    "execution_attempts": (
        "DataExecutionAttemptRepository",
        "SqlAlchemyDataExecutionAttemptRepository",
    ),
    "raw_objects": ("RawObjectRepository", "SqlAlchemyRawObjectRepository"),
    "raw_object_write_intents": (
        "RawObjectWriteIntentRepository",
        "SqlAlchemyRawObjectWriteIntentRepository",
    ),
    "extraction_events": (
        "ExtractionEventRepository",
        "SqlAlchemyExtractionEventRepository",
    ),
    "asset_materializations": (
        "AssetMaterializationRepository",
        "SqlAlchemyAssetMaterializationRepository",
    ),
    "canonical_partitions": (
        "CanonicalPartitionRepository",
        "SqlAlchemyCanonicalPartitionRepository",
    ),
    "dataset_snapshots": (
        "DatasetSnapshotRepository",
        "SqlAlchemyDatasetSnapshotRepository",
    ),
    "asset_releases": ("AssetReleaseRepository", "SqlAlchemyAssetReleaseRepository"),
    "asset_release_heads": (
        "AssetReleaseHeadRepository",
        "SqlAlchemyAssetReleaseHeadRepository",
    ),
    "lineage_events": ("LineageEventRepository", "SqlAlchemyLineageEventRepository"),
    "query_receipts": ("QueryReceiptRepository", "SqlAlchemyQueryReceiptRepository"),
}


@pytest.fixture
def session_factory(
    tmp_path: Path,
) -> infrastructure.DataPlatformSessionFactory:
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'repositories.db'}")
    mapped_engine = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped_engine)
    return create_data_platform_session_factory(engine, test_mode=True)


def connector(
    *,
    code: str = "repository_probe",
    revision: int = 1,
) -> SourceConnector:
    return SourceConnector(
        code=ConnectorCode(code),
        revision=revision,
        implementation_ref=ConnectorImplementationRef("repository_probe_connector"),
        connector_version=f"1.0.{revision - 1}",
        capability_schema=OBJECT_SCHEMA,
        config_schema={
            **OBJECT_SCHEMA,
            "properties": {"base_url": {"type": "string"}},
        },
        credential_schema={
            **OBJECT_SCHEMA,
            "properties": {"access_token": {"type": "string"}},
        },
    )


def source() -> Source:
    return Source(
        id=SOURCE_ID,
        connector_code=ConnectorCode("repository_probe"),
        connector_revision=1,
        source_key=SourceKey("repository_probe_source"),
        name="Repository 测试来源",
        environment=SourceEnvironment.TEST,
        credential_ref=CredentialRef("vault://wealth-quant/data-sources/repository-probe"),
        config={"base_url": "https://example.test"},
        enabled=True,
        health_status=SourceHealthStatus.UNKNOWN,
        last_checked_at=None,
        quota_policy={"requests": 10},
        compliance_policy={"allowed_purposes": ["research"]},
        created_by="system:test",
        updated_by="system:test",
        lock_version=1,
    )


def run_alembic(
    database_url: str,
    *arguments: str,
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["APP_ENV"] = "test"
    environment["DATABASE_URL"] = database_url
    return subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=Path(__file__).resolve().parents[1],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def test_uow_registers_all_data_platform_repository_contracts(
    session_factory: infrastructure.DataPlatformSessionFactory,
) -> None:
    unit_of_work = SqlAlchemyDataPlatformUnitOfWork(session_factory)

    with unit_of_work as active:
        assert isinstance(active, DataPlatformUnitOfWork)
        for attribute, (protocol_name, implementation_name) in REPOSITORY_BINDINGS.items():
            repository = getattr(active, attribute)
            protocol = getattr(application, protocol_name)
            implementation = getattr(infrastructure, implementation_name)
            assert isinstance(repository, protocol), attribute
            assert isinstance(repository, implementation), attribute
            for method_name, protocol_method in protocol.__dict__.items():
                if method_name.startswith("_") or not callable(protocol_method):
                    continue
                implementation_method = getattr(implementation, method_name)
                protocol_parameters = tuple(inspect.signature(protocol_method).parameters.values())
                implementation_parameters = tuple(
                    inspect.signature(implementation_method).parameters.values()
                )
                assert [
                    (parameter.name, parameter.kind, parameter.default)
                    for parameter in implementation_parameters
                ] == [
                    (parameter.name, parameter.kind, parameter.default)
                    for parameter in protocol_parameters
                ], f"{implementation_name}.{method_name}"


def test_uow_commit_round_trips_domain_values_and_owns_commit(
    session_factory: infrastructure.DataPlatformSessionFactory,
) -> None:
    expected_connector = connector()
    expected_source = source()

    with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
        unit_of_work.source_connectors.add_revision(expected_connector)
        unit_of_work.sources.add(expected_source)
        unit_of_work.commit()

    with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
        persisted_connector = unit_of_work.source_connectors.get_active(
            ConnectorCode("repository_probe")
        )
        persisted_source = unit_of_work.sources.get_by_key(SourceKey("repository_probe_source"))

    assert persisted_connector == expected_connector
    assert persisted_source == expected_source
    assert persisted_source is not None
    assert isinstance(persisted_source.credential_ref, CredentialRef)


def test_uow_rolls_back_when_not_committed_or_when_context_fails(
    session_factory: infrastructure.DataPlatformSessionFactory,
) -> None:
    with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
        unit_of_work.source_connectors.add_revision(connector(code="not_committed"))

    with pytest.raises(RuntimeError, match="故障注入"):
        with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
            unit_of_work.source_connectors.add_revision(connector(code="failed_context"))
            raise RuntimeError("故障注入")

    with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
        assert unit_of_work.source_connectors.get_active(ConnectorCode("not_committed")) is None
        assert unit_of_work.source_connectors.get_active(ConnectorCode("failed_context")) is None


def test_uow_maps_unique_conflict_and_rejects_repeated_commit(
    session_factory: infrastructure.DataPlatformSessionFactory,
) -> None:
    with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
        unit_of_work.source_connectors.add_revision(connector())
        unit_of_work.commit()
        with pytest.raises(DataUnitOfWorkStateError, match="只能提交一次"):
            unit_of_work.commit()

    with pytest.raises(DataConcurrencyError, match="并发或唯一身份冲突"):
        with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
            unit_of_work.source_connectors.add_revision(connector())
            unit_of_work.commit()


def test_repository_compare_and_swap_rejects_stale_lock_version(
    session_factory: infrastructure.DataPlatformSessionFactory,
) -> None:
    original = source()
    with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
        unit_of_work.source_connectors.add_revision(connector())
        unit_of_work.sources.add(original)
        unit_of_work.commit()

    first_update = replace(
        original,
        name="第一次更新",
        updated_by="user:first",
        lock_version=2,
    )
    stale_update = replace(
        original,
        name="过期更新",
        updated_by="user:stale",
        lock_version=2,
    )

    with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
        assert unit_of_work.sources.update(first_update, expected_lock_version=1)
        unit_of_work.commit()

    with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
        assert not unit_of_work.sources.update(stale_update, expected_lock_version=1)

    with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
        persisted = unit_of_work.sources.get(SOURCE_ID)
    assert persisted == first_update


def test_definition_status_transition_uses_compare_and_swap(
    session_factory: infrastructure.DataPlatformSessionFactory,
) -> None:
    with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
        unit_of_work.source_connectors.add_revision(connector())
        unit_of_work.commit()

    with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
        assert unit_of_work.source_connectors.transition_status(
            ConnectorCode("repository_probe"),
            1,
            expected=PublishedDefinitionStatus.ACTIVE,
            target=PublishedDefinitionStatus.DEPRECATED,
        )
        assert not unit_of_work.source_connectors.transition_status(
            ConnectorCode("repository_probe"),
            1,
            expected=PublishedDefinitionStatus.ACTIVE,
            target=PublishedDefinitionStatus.DEPRECATED,
        )
        unit_of_work.commit()


def test_repository_layer_has_no_transaction_commit_capability() -> None:
    repository_path = (
        Path(__file__).resolve().parents[1] / "app/infrastructure/data/repositories.py"
    )
    tree = ast.parse(repository_path.read_text(encoding="utf-8"))
    forbidden = {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and node.attr in {"commit", "rollback", "begin", "begin_nested"}
    }
    assert forbidden == set()

    for path in (
        Path(__file__).resolve().parents[1] / "app/application/data",
        Path(__file__).resolve().parents[1] / "app/infrastructure/data",
        Path(__file__).resolve().parents[1] / "app/workers/data",
    ):
        for source_path in path.glob("*.py"):
            if source_path.name == "unit_of_work.py":
                continue
            source_text = source_path.read_text(encoding="utf-8")
            assert ".commit(" not in source_text, source_path
            assert ".rollback(" not in source_text, source_path


def test_postgresql_uow_round_trip_rollback_and_compare_and_swap() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith("postgresql"):
        pytest.skip("仅在隔离 PostgreSQL 测试环境验证真实事务与 CAS。")

    upgrade = run_alembic(database_url, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    engine = sa.create_engine(database_url)
    session_factory = create_data_platform_session_factory(engine)
    try:
        with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
            unit_of_work.source_connectors.add_revision(connector())
            unit_of_work.sources.add(source())
            unit_of_work.commit()

        with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
            persisted = unit_of_work.sources.get(SOURCE_ID)
        assert persisted == source()

        changed = replace(
            source(),
            name="PostgreSQL CAS 更新",
            updated_by="user:postgres",
            lock_version=2,
        )
        with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
            assert unit_of_work.sources.update(changed, expected_lock_version=1)
            unit_of_work.commit()

        with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
            assert not unit_of_work.sources.update(changed, expected_lock_version=1)

        with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
            unit_of_work.source_connectors.add_revision(connector(code="postgres_rollback_probe"))
        with SqlAlchemyDataPlatformUnitOfWork(session_factory) as unit_of_work:
            assert (
                unit_of_work.source_connectors.get_active(ConnectorCode("postgres_rollback_probe"))
                is None
            )
    finally:
        engine.dispose()
