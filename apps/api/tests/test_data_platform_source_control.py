from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from collections.abc import Callable
from dataclasses import fields
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa

from app.application.data import (
    ConfigureSourceStreamCommand,
    CreateSourceCommand,
    DataPlatformUnitOfWorkFactory,
    DeleteSourceCommand,
    SourceControlConcurrencyError,
    SourceHealthService,
    SourceManager,
    SourceProbeObservation,
    SourceValidationError,
    UpdateSourceCommand,
)
from app.domain.data import (
    CapabilityCode,
    ConnectorCode,
    ConnectorImplementationRef,
    ContentHash,
    CredentialRef,
    HealthCheckKind,
    HealthErrorCategory,
    PaginationMode,
    SourceConnector,
    SourceEnvironment,
    SourceHealthStatus,
    SourceKey,
    StreamDefinition,
    StreamKey,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
    SourceConfigurationAuditEventModel,
    SourceHealthCheckModel,
    SourceModel,
    SourceStreamModel,
    SqlAlchemyDataPlatformUnitOfWork,
    SqlAlchemySourceStreamRepository,
    create_data_platform_session_factory,
)

API_ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 7, 29, 9, tzinfo=UTC)
CONNECTOR_CODE = ConnectorCode("source_control_probe")
STREAM_ID = "20000000-0000-0000-0000-000000000015"
SOURCE_ID = "30000000-0000-0000-0000-000000000015"
SOURCE_STREAM_ID = "40000000-0000-0000-0000-000000000015"
EXPECTED_HASH = ContentHash(f"sha256:{'a' * 64}")

OBJECT_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}


@pytest.fixture
def unit_of_work_factory(tmp_path: Path) -> DataPlatformUnitOfWorkFactory:
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'source-control.db'}")
    mapped = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped)
    session_factory = create_data_platform_session_factory(engine, test_mode=True)

    def factory() -> SqlAlchemyDataPlatformUnitOfWork:
        return SqlAlchemyDataPlatformUnitOfWork(session_factory)

    with factory() as unit_of_work:
        unit_of_work.source_connectors.add_revision(
            SourceConnector(
                code=CONNECTOR_CODE,
                revision=1,
                implementation_ref=ConnectorImplementationRef("source_control_probe"),
                connector_version="1.0.0",
                capability_schema=OBJECT_SCHEMA,
                config_schema={
                    **OBJECT_SCHEMA,
                    "properties": {
                        "base_url": {"type": "string", "format": "uri"},
                    },
                    "required": ["base_url"],
                },
                credential_schema={
                    **OBJECT_SCHEMA,
                    "properties": {"access_token": {"type": "string"}},
                    "required": ["access_token"],
                },
            )
        )
        unit_of_work.stream_definitions.add_revision(
            StreamDefinition(
                id=STREAM_ID,
                connector_code=CONNECTOR_CODE,
                connector_revision=1,
                stream_key=StreamKey("daily"),
                revision=1,
                capability_code=CapabilityCode("equity_daily_bar"),
                request_schema=OBJECT_SCHEMA,
                response_schema_hash=EXPECTED_HASH,
                pagination_mode=PaginationMode.PAGE,
                page_limit=5000,
                default_rate_limit_policy={"requests": 80, "window_seconds": 60},
                timeout_policy={"seconds": 30},
                retry_policy={"max_attempts": 3},
                supports_incremental=True,
                supports_backfill=True,
                license_scope={"purposes": ["research"]},
                retention_constraints={"raw_days": 365},
            )
        )
        unit_of_work.commit()
    return factory


def _id_factory(*values: str) -> Callable[[], str]:
    iterator = iter(values)
    return lambda: next(iterator)


def _manager(
    factory: DataPlatformUnitOfWorkFactory,
    *,
    ids: tuple[str, ...],
) -> SourceManager:
    return SourceManager(
        factory,
        clock=lambda: NOW,
        id_factory=_id_factory(*ids),
    )


def _create_source(manager: SourceManager) -> None:
    manager.create(
        CreateSourceCommand(
            connector_code=CONNECTOR_CODE,
            connector_revision=1,
            source_key=SourceKey("primary_market_data"),
            name="主行情来源",
            environment=SourceEnvironment.PRODUCTION,
            credential_ref=CredentialRef("vault://wealth-quant/sources/primary"),
            config={"base_url": "https://example.test"},
            health_check_interval_seconds=3600,
            quota_policy={"requests": 80},
            compliance_policy={"allowed_purposes": ["research"]},
            actor="user:data-admin",
        )
    )


def _configure_stream(manager: SourceManager) -> None:
    manager.configure_stream(
        ConfigureSourceStreamCommand(
            source_id=SOURCE_ID,
            stream_key=StreamKey("daily"),
            stream_revision=1,
            enabled=True,
            rate_limit_override={"requests": 60},
            timeout_override={"seconds": 20},
            coverage_constraints={"markets": ["CN"]},
            permission_evidence={"license_id": "commercial-2026"},
            actor="user:data-admin",
        )
    )


def test_source_manager_validates_schema_and_never_exposes_vault_binding(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
) -> None:
    manager = _manager(
        unit_of_work_factory,
        ids=(
            SOURCE_ID,
            "60000000-0000-0000-0000-000000000015",
            "60000000-0000-0000-0000-000000000016",
        ),
    )
    _create_source(manager)

    read = manager.get(SOURCE_ID)
    audit = manager.list_audit(SOURCE_ID)
    rendered = json.dumps(
        {
            "source_fields": [item.name for item in fields(read)],
            "source": repr(read),
            "audit": repr(audit),
        },
        ensure_ascii=False,
    )
    assert read.credential_configured is True
    assert "credential_ref" not in {item.name for item in fields(read)}
    assert "vault://" not in rendered
    assert audit[0].changed_fields == (
        "compliance_policy",
        "config",
        "environment",
        "health_check_interval_seconds",
        "name",
        "quota_policy",
        "source_key",
        "vault_binding",
    )
    assert audit[0].vault_binding_changed is True

    with pytest.raises(SourceValidationError) as captured:
        manager.create(
            CreateSourceCommand(
                connector_code=CONNECTOR_CODE,
                connector_revision=1,
                source_key=SourceKey("invalid_source"),
                name="非法来源",
                environment=SourceEnvironment.TEST,
                credential_ref=CredentialRef("vault://wealth-quant/sources/invalid"),
                config={
                    "base_url": "https://example.test",
                    "innocent_unknown_field": "raw-secret-value",
                },
                health_check_interval_seconds=3600,
                quota_policy={},
                compliance_policy={},
                actor="user:data-admin",
            )
        )
    assert "raw-secret-value" not in str(captured.value)


def test_source_update_rotates_vault_binding_with_field_only_audit(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
) -> None:
    manager = _manager(
        unit_of_work_factory,
        ids=(
            SOURCE_ID,
            "60000000-0000-0000-0000-000000000015",
            "60000000-0000-0000-0000-000000000016",
        ),
    )
    _create_source(manager)
    result = manager.update(
        UpdateSourceCommand(
            source_id=SOURCE_ID,
            expected_lock_version=1,
            actor="user:security-admin",
            credential_ref=CredentialRef("vault://wealth-quant/sources/primary-v2"),
        )
    )

    assert result.changed is True
    assert result.source.lock_version == 2
    assert "vault://" not in repr(result)
    audit = manager.list_audit(SOURCE_ID)
    assert audit[0].changed_fields == ("vault_binding",)
    assert audit[0].vault_binding_changed is True
    with pytest.raises(SourceControlConcurrencyError):
        manager.update(
            UpdateSourceCommand(
                source_id=SOURCE_ID,
                expected_lock_version=1,
                actor="user:data-admin",
                name="过期更新",
            )
        )


def test_schema_probe_appends_fact_and_projects_source_health(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
) -> None:
    manager = _manager(
        unit_of_work_factory,
        ids=(
            SOURCE_ID,
            "60000000-0000-0000-0000-000000000015",
            SOURCE_STREAM_ID,
            "60000000-0000-0000-0000-000000000016",
        ),
    )
    _create_source(manager)
    _configure_stream(manager)

    class Gateway:
        def probe(self, target: object) -> SourceProbeObservation:
            assert "vault://" not in repr(target)
            return SourceProbeObservation(
                kind=HealthCheckKind.SCHEMA,
                status=SourceHealthStatus.HEALTHY,
                latency_ms=42,
                quota_summary={
                    "remaining": 100,
                    "provider_response": "raw-secret-value",
                },
                observed_schema_hash=EXPECTED_HASH,
            )

    service = SourceHealthService(
        unit_of_work_factory,
        Gateway(),
        clock=lambda: NOW + timedelta(minutes=1),
        id_factory=_id_factory("50000000-0000-0000-0000-000000000015"),
    )
    result = service.probe(SOURCE_STREAM_ID)

    assert result.health_check.status == "healthy"
    assert result.health_check.observed_schema_hash == EXPECTED_HASH.value
    assert result.health_check.quota_summary == {"remaining": 100}
    assert "raw-secret-value" not in repr(result)
    assert result.source_stream.health_status == "healthy"
    assert result.source_stream.last_schema_probe_at == NOW + timedelta(minutes=1)
    assert result.source.health_status == "healthy"
    with unit_of_work_factory() as unit_of_work:
        facts = unit_of_work.source_health_checks.list_for_stream(
            SOURCE_STREAM_ID,
            limit=10,
        )
    assert len(facts) == 1
    assert facts[0].kind is HealthCheckKind.SCHEMA


def test_schema_drift_and_gateway_failure_are_sanitized(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
) -> None:
    manager = _manager(
        unit_of_work_factory,
        ids=(
            SOURCE_ID,
            "60000000-0000-0000-0000-000000000015",
            SOURCE_STREAM_ID,
            "60000000-0000-0000-0000-000000000016",
        ),
    )
    _create_source(manager)
    _configure_stream(manager)

    class DriftGateway:
        def probe(self, _target: object) -> SourceProbeObservation:
            return SourceProbeObservation(
                kind=HealthCheckKind.SCHEMA,
                status=SourceHealthStatus.HEALTHY,
                latency_ms=40,
                observed_schema_hash=ContentHash(f"sha256:{'b' * 64}"),
            )

    drift = SourceHealthService(
        unit_of_work_factory,
        DriftGateway(),
        clock=lambda: NOW + timedelta(minutes=1),
        id_factory=_id_factory("50000000-0000-0000-0000-000000000015"),
    ).probe(SOURCE_STREAM_ID)
    assert drift.health_check.status == "unhealthy"
    assert drift.health_check.error_category == "schema_drift"
    assert drift.health_check.error_code == "response_schema_hash_mismatch"

    class FailingGateway:
        def probe(self, _target: object) -> SourceProbeObservation:
            raise RuntimeError("upstream leaked secret raw-secret-value")

    failed = SourceHealthService(
        unit_of_work_factory,
        FailingGateway(),
        clock=lambda: NOW + timedelta(minutes=2),
        id_factory=_id_factory("50000000-0000-0000-0000-000000000016"),
    ).probe(SOURCE_STREAM_ID)
    assert failed.health_check.error_code == "probe_execution_failed"
    assert "raw-secret-value" not in repr(failed)


def test_latest_formal_connection_check_determines_health(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
) -> None:
    manager = _manager(
        unit_of_work_factory,
        ids=(
            SOURCE_ID,
            "60000000-0000-0000-0000-000000000015",
            SOURCE_STREAM_ID,
            "60000000-0000-0000-0000-000000000016",
        ),
    )
    _create_source(manager)
    _configure_stream(manager)

    class Gateway:
        def __init__(self) -> None:
            self.healthy = False

        def probe(self, _target: object) -> SourceProbeObservation:
            return SourceProbeObservation(
                kind=(
                    HealthCheckKind.CONNECTIVITY
                    if self.healthy
                    else HealthCheckKind.SCHEMA
                ),
                status=(
                    SourceHealthStatus.HEALTHY
                    if self.healthy
                    else SourceHealthStatus.UNHEALTHY
                ),
                latency_ms=12,
                error_category=None if self.healthy else HealthErrorCategory.UPSTREAM,
                error_code=None if self.healthy else "temporary_failure",
            )

    gateway = Gateway()
    observed_at = [NOW + timedelta(minutes=1)]
    service = SourceHealthService(
        unit_of_work_factory,
        gateway,
        clock=lambda: observed_at[0],
        id_factory=_id_factory(
            "50000000-0000-0000-0000-000000000015",
            "50000000-0000-0000-0000-000000000016",
        ),
    )
    assert service.probe(SOURCE_STREAM_ID).source.health_status == "unhealthy"

    gateway.healthy = True
    observed_at[0] = NOW + timedelta(minutes=2)
    assert service.probe(SOURCE_STREAM_ID).source.health_status == "healthy"


def test_periodic_health_check_only_probes_sources_after_their_interval(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
) -> None:
    manager = _manager(
        unit_of_work_factory,
        ids=(
            SOURCE_ID,
            "60000000-0000-0000-0000-000000000015",
            SOURCE_STREAM_ID,
            "60000000-0000-0000-0000-000000000016",
        ),
    )
    _create_source(manager)
    _configure_stream(manager)

    class Gateway:
        def probe(self, _target: object) -> SourceProbeObservation:
            return SourceProbeObservation(
                kind=HealthCheckKind.CONNECTIVITY,
                status=SourceHealthStatus.HEALTHY,
                latency_ms=8,
            )

    observed_at = [NOW + timedelta(minutes=1)]
    service = SourceHealthService(
        unit_of_work_factory,
        Gateway(),
        clock=lambda: observed_at[0],
        id_factory=_id_factory(
            "50000000-0000-0000-0000-000000000015",
            "50000000-0000-0000-0000-000000000016",
        ),
    )
    service.probe(SOURCE_STREAM_ID)

    observed_at[0] = NOW + timedelta(minutes=30)
    assert service.probe_due() == 0

    observed_at[0] = NOW + timedelta(minutes=62)
    assert service.probe_due() == 1


def test_configured_source_can_be_checked_without_source_level_enablement(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
) -> None:
    manager = _manager(
        unit_of_work_factory,
        ids=(
            SOURCE_ID,
            "60000000-0000-0000-0000-000000000015",
            SOURCE_STREAM_ID,
            "60000000-0000-0000-0000-000000000016",
            "60000000-0000-0000-0000-000000000017",
        ),
    )
    _create_source(manager)
    _configure_stream(manager)
    class Gateway:
        def probe(self, _target: object) -> SourceProbeObservation:
            return SourceProbeObservation(
                kind=HealthCheckKind.SCHEMA,
                status=SourceHealthStatus.HEALTHY,
                latency_ms=25,
                observed_schema_hash=EXPECTED_HASH,
            )

    result = SourceHealthService(
        unit_of_work_factory,
        Gateway(),
        clock=lambda: NOW + timedelta(minutes=1),
        id_factory=_id_factory("50000000-0000-0000-0000-000000000015"),
    ).probe(SOURCE_STREAM_ID)

    assert result.health_check.status == "healthy"
    assert result.source.health_status == "healthy"


def test_delete_source_retires_it_without_deleting_audit_history(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
) -> None:
    manager = _manager(
        unit_of_work_factory,
        ids=(
            SOURCE_ID,
            "60000000-0000-0000-0000-000000000015",
            "60000000-0000-0000-0000-000000000016",
        ),
    )
    _create_source(manager)

    manager.delete(
        DeleteSourceCommand(
            source_id=SOURCE_ID,
            expected_lock_version=1,
            actor="user:data-admin",
        )
    )

    with unit_of_work_factory() as unit_of_work:
        assert unit_of_work.sources.get(SOURCE_ID) is None
        assert unit_of_work.sources.list_all() == ()
        retired = unit_of_work.sources.get_by_key(SourceKey("primary_market_data"))
        assert retired is not None
        assert retired.enabled is False
        assert retired.is_retired is True
        assert retired.compliance_policy["_platform_retirement"] == {
            "retired_at": NOW.isoformat(),
            "status": "deleted",
        }
        audits = unit_of_work.source_configuration_audits.list_for_source(
            SOURCE_ID,
            limit=100,
        )
    assert {item.action.value for item in audits} == {"source_created", "source_updated"}
    deleted_audit = next(item for item in audits if item.action.value == "source_updated")
    assert deleted_audit.changes["changed_fields"] == ("compliance_policy", "enabled")


def test_health_projection_can_be_rebuilt_only_from_append_facts(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
) -> None:
    manager = _manager(
        unit_of_work_factory,
        ids=(
            SOURCE_ID,
            "60000000-0000-0000-0000-000000000015",
            SOURCE_STREAM_ID,
            "60000000-0000-0000-0000-000000000016",
        ),
    )
    _create_source(manager)
    _configure_stream(manager)

    class Gateway:
        def probe(self, _target: object) -> SourceProbeObservation:
            return SourceProbeObservation(
                kind=HealthCheckKind.AUTHENTICATION,
                status=SourceHealthStatus.UNHEALTHY,
                latency_ms=12,
                error_category=HealthErrorCategory.AUTHENTICATION,
                error_code="credential_rejected",
            )

    service = SourceHealthService(
        unit_of_work_factory,
        Gateway(),
        clock=lambda: NOW + timedelta(minutes=1),
        id_factory=_id_factory("50000000-0000-0000-0000-000000000015"),
    )
    service.probe(SOURCE_STREAM_ID)

    with unit_of_work_factory() as unit_of_work:
        source = unit_of_work.sources.get(SOURCE_ID)
        source_stream = unit_of_work.source_streams.get(SOURCE_STREAM_ID)
        assert source is not None and source_stream is not None
        assert unit_of_work.sources.update_health_projection(
            SOURCE_ID,
            health_status=SourceHealthStatus.HEALTHY,
            last_checked_at=None,
            expected_lock_version=source.lock_version,
        )
        assert unit_of_work.source_streams.update_health_projection(
            SOURCE_STREAM_ID,
            health_status=SourceHealthStatus.HEALTHY,
            last_schema_probe_at=None,
            expected_lock_version=source_stream.lock_version,
        )
        unit_of_work.commit()

    rebuilt = service.rebuild(SOURCE_ID)
    assert rebuilt.changed is True
    assert rebuilt.source.health_status == "unhealthy"
    assert rebuilt.source.last_checked_at == NOW + timedelta(minutes=1)
    assert rebuilt.source_streams[0].health_status == "unhealthy"


def test_probe_detects_configuration_change_before_appending_fact(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
) -> None:
    manager = _manager(
        unit_of_work_factory,
        ids=(
            SOURCE_ID,
            "60000000-0000-0000-0000-000000000015",
            SOURCE_STREAM_ID,
            "60000000-0000-0000-0000-000000000016",
            "60000000-0000-0000-0000-000000000017",
        ),
    )
    _create_source(manager)
    _configure_stream(manager)

    class RacingGateway:
        def probe(self, _target: object) -> SourceProbeObservation:
            manager.update(
                UpdateSourceCommand(
                    source_id=SOURCE_ID,
                    expected_lock_version=1,
                    actor="user:data-admin",
                    name="并发更新后的名称",
                )
            )
            return SourceProbeObservation(
                kind=HealthCheckKind.CONNECTIVITY,
                status=SourceHealthStatus.HEALTHY,
                latency_ms=10,
            )

    service = SourceHealthService(
        unit_of_work_factory,
        RacingGateway(),
        clock=lambda: NOW + timedelta(minutes=1),
        id_factory=_id_factory("50000000-0000-0000-0000-000000000015"),
    )
    with pytest.raises(SourceControlConcurrencyError):
        service.probe(SOURCE_STREAM_ID)
    with unit_of_work_factory() as unit_of_work:
        assert (
            unit_of_work.source_health_checks.latest_for_stream(SOURCE_STREAM_ID)
            is None
        )


def test_health_fact_rolls_back_when_projection_compare_and_swap_fails(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = _manager(
        unit_of_work_factory,
        ids=(
            SOURCE_ID,
            "60000000-0000-0000-0000-000000000015",
            SOURCE_STREAM_ID,
            "60000000-0000-0000-0000-000000000016",
        ),
    )
    _create_source(manager)
    _configure_stream(manager)

    class Gateway:
        def probe(self, _target: object) -> SourceProbeObservation:
            return SourceProbeObservation(
                kind=HealthCheckKind.CONNECTIVITY,
                status=SourceHealthStatus.HEALTHY,
                latency_ms=10,
            )

    monkeypatch.setattr(
        SqlAlchemySourceStreamRepository,
        "update_health_projection",
        lambda *_args, **_kwargs: False,
    )
    service = SourceHealthService(
        unit_of_work_factory,
        Gateway(),
        clock=lambda: NOW + timedelta(minutes=1),
        id_factory=_id_factory("50000000-0000-0000-0000-000000000015"),
    )
    with pytest.raises(SourceControlConcurrencyError):
        service.probe(SOURCE_STREAM_ID)
    with unit_of_work_factory() as unit_of_work:
        assert (
            unit_of_work.source_health_checks.latest_for_stream(SOURCE_STREAM_ID)
            is None
        )


def test_source_configuration_audit_migration_is_append_only(tmp_path: Path) -> None:
    database_path = tmp_path / "source-audit-migration.db"
    database_url = f"sqlite:///{database_path}"
    environment = os.environ.copy()
    environment["APP_ENV"] = "test"
    environment["DATABASE_URL"] = database_url
    environment["DATA_PLATFORM_SCHEMA_TRANSLATE_FOR_TESTS"] = "1"
    upgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "20260730_0111"],
        cwd=API_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    with sqlite3.connect(database_path) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        triggers = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'trigger'"
            )
        }
        connection.execute(
            """
            INSERT INTO source_connectors (
                id, code, revision, implementation_ref, connector_version,
                capability_schema, config_schema, credential_schema, status, created_at
            ) VALUES (?, ?, 1, ?, '1.0.0', '{}', '{}', '{}', 'active', ?)
            """,
            (
                "10000000-0000-0000-0000-000000000015",
                "migration_probe",
                "migration_probe",
                NOW.isoformat(),
            ),
        )
        connection.execute(
            """
            INSERT INTO data_sources (
                id, source_connector_id, source_key, name, environment, credential_ref,
                config, enabled, health_status, quota_policy, compliance_policy,
                created_by, updated_by, lock_version, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'test', ?, '{}', 1, 'unknown', '{}', '{}',
                      'system:test', 'system:test', 1, ?, ?)
            """,
            (
                SOURCE_ID,
                "10000000-0000-0000-0000-000000000015",
                "migration_probe",
                "迁移探针",
                "vault://wealth-quant/migration/probe",
                NOW.isoformat(),
                NOW.isoformat(),
            ),
        )
        connection.execute(
            """
            INSERT INTO source_configuration_audit_events (
                id, source_id, source_stream_id, action, changes, actor, occurred_at
            ) VALUES (?, ?, NULL, 'source_created', ?, 'system:test', ?)
            """,
            (
                "60000000-0000-0000-0000-000000000015",
                SOURCE_ID,
                json.dumps(
                    {
                        "changed_fields": ["vault_binding"],
                        "vault_binding_changed": True,
                    }
                ),
                NOW.isoformat(),
            ),
        )
        with pytest.raises(sqlite3.IntegrityError, match="不可变追加事实"):
            connection.execute(
                "UPDATE source_configuration_audit_events SET actor = 'system:other'"
            )
        with pytest.raises(sqlite3.IntegrityError, match="不可变追加事实"):
            connection.execute("DELETE FROM source_configuration_audit_events")

    assert revision == ("20260730_0111",)
    assert {
        "trg_source_configuration_audits_no_update",
        "trg_source_configuration_audits_no_delete",
    } <= triggers
    downgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "20260729_0104"],
        cwd=API_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    with sqlite3.connect(database_path) as connection:
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name = 'source_configuration_audit_events'"
            ).fetchone()
            is None
        )
    reupgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=API_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert reupgrade.returncode == 0, reupgrade.stdout + reupgrade.stderr


def test_postgresql_source_configuration_audit_trigger_rejects_mutation() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith("postgresql"):
        pytest.skip("需要显式 APP_ENV=test 的隔离 PostgreSQL。")
    upgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=API_ROOT,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    engine = sa.create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(
            sa.text(
                """
                INSERT INTO data_platform.source_connectors (
                    id, code, revision, implementation_ref, connector_version,
                    capability_schema, config_schema, credential_schema, status, created_at
                ) VALUES (
                    '10000000-0000-0000-0000-000000000915',
                    'postgres_source_audit_probe', 1, 'postgres_source_audit_probe',
                    '1.0.0', '{}', '{}', '{}', 'active', :now
                )
                ON CONFLICT (id) DO NOTHING
                """
            ),
            {"now": NOW},
        )
        connection.execute(
            sa.text(
                """
                INSERT INTO data_platform.data_sources (
                    id, source_connector_id, source_key, name, environment, credential_ref,
                    config, enabled, health_status, quota_policy, compliance_policy,
                    created_by, updated_by, lock_version, created_at, updated_at
                ) VALUES (
                    '30000000-0000-0000-0000-000000000915',
                    '10000000-0000-0000-0000-000000000915',
                    'postgres_source_audit_probe', 'PostgreSQL 审计探针', 'test',
                    'vault://wealth-quant/postgres/source-audit', '{}', true, 'unknown',
                    '{}', '{}', 'system:test', 'system:test', 1, :now, :now
                )
                ON CONFLICT (id) DO NOTHING
                """
            ),
            {"now": NOW},
        )
        connection.execute(
            sa.text(
                """
                INSERT INTO data_platform.source_configuration_audit_events (
                    id, source_id, source_stream_id, action, changes, actor, occurred_at
                    ) VALUES (
                        '60000000-0000-0000-0000-000000000915',
                        '30000000-0000-0000-0000-000000000915',
                        NULL, 'source_created',
                        CAST(:changes AS json),
                        'system:test', :now
                    )
                ON CONFLICT (id) DO NOTHING
                """
            ),
                {
                    "now": NOW,
                    "changes": json.dumps(
                        {
                            "changed_fields": ["vault_binding"],
                            "vault_binding_changed": True,
                        }
                    ),
                },
            )
        with pytest.raises(sa.exc.DBAPIError, match="不可变追加事实"):
            connection.execute(
                sa.text(
                    "UPDATE data_platform.source_configuration_audit_events "
                    "SET actor = 'system:other' "
                    "WHERE id = '60000000-0000-0000-0000-000000000915'"
                )
            )
        connection.rollback()


def test_source_control_application_layer_has_no_http_dependency() -> None:
    source = (
        API_ROOT / "app/application/data/commands/sources.py"
    ).read_text(encoding="utf-8")
    lowered = source.lower()
    assert "fastapi" not in lowered
    assert "apirouter" not in lowered
    assert "httpx" not in lowered
    assert "requests." not in lowered
    assert SourceConfigurationAuditEventModel.__tablename__ == (
        "source_configuration_audit_events"
    )
    assert SourceHealthCheckModel.__tablename__ == "source_health_checks"
    assert SourceModel.__tablename__ == "data_sources"
    assert SourceStreamModel.__tablename__ == "source_streams"

    with pytest.raises(ValueError, match="只能保存字段名"):
        SourceConfigurationAuditEventModel(
            id="60000000-0000-0000-0000-000000000099",
            source_id=SOURCE_ID,
            action="source_updated",
            changes={
                "before": {"name": "旧名称"},
                "after": {"name": "新名称"},
            },
            actor="system:test",
            occurred_at=NOW,
        )
    with pytest.raises(ValueError, match="不得包含敏感字段"):
        SourceConfigurationAuditEventModel(
            id="60000000-0000-0000-0000-000000000100",
            source_id=SOURCE_ID,
            action="source_updated",
            changes={
                "changed_fields": ["vault_binding"],
                "vault_binding_changed": True,
                "credential_ref": "vault://should-not-be-stored",
            },
            actor="system:test",
            occurred_at=NOW,
        )
