from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.application.data import (
    SourceHealthCheckRepository,
    SourceRepository,
    SourceStreamRepository,
)
from app.domain.data import (
    ConnectorCode,
    CredentialRef,
    HealthCheckKind,
    HealthErrorCategory,
    Source,
    SourceEnvironment,
    SourceHealthCheck,
    SourceHealthStatus,
    SourceKey,
    SourceStream,
    StreamKey,
)
from app.infrastructure.data import (
    DataPlatformBase,
    ImmutableHealthFactError,
    SourceConnectorModel,
    SourceHealthCheckModel,
    SourceModel,
    SourceStreamModel,
    StreamDefinitionModel,
    data_platform_execution_options,
)

API_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = API_ROOT / "alembic/versions/20260729_0095_sources_streams_health.py"
CONNECTOR_ID = "10000000-0000-0000-0000-000000000001"
STREAM_DEFINITION_ID = "20000000-0000-0000-0000-000000000001"
SOURCE_ID = "30000000-0000-0000-0000-000000000001"
SECOND_SOURCE_ID = "30000000-0000-0000-0000-000000000002"
SOURCE_STREAM_ID = "40000000-0000-0000-0000-000000000001"
HEALTH_CHECK_ID = "50000000-0000-0000-0000-000000000001"
CHECKED_AT = datetime(2026, 7, 29, 8, 30, tzinfo=UTC)


def source(**overrides: object) -> Source:
    values: dict[str, object] = {
        "id": SOURCE_ID,
        "connector_code": ConnectorCode("tushare"),
        "connector_revision": 1,
        "source_key": SourceKey("tushare_primary_account"),
        "name": "TuShare 主账号",
        "environment": SourceEnvironment.PRODUCTION,
        "credential_ref": CredentialRef("vault://wealth-quant/data-sources/tushare-primary"),
        "config": {"base_url": "https://api.tushare.pro"},
        "enabled": True,
        "health_status": SourceHealthStatus.UNKNOWN,
        "last_checked_at": None,
        "quota_policy": {"requests": 80, "window_seconds": 60},
        "compliance_policy": {"allowed_purposes": ["research", "production"]},
        "created_by": "system:catalog",
        "updated_by": "system:catalog",
        "lock_version": 1,
    }
    values.update(overrides)
    return Source(**values)  # type: ignore[arg-type]


def source_stream(**overrides: object) -> SourceStream:
    values: dict[str, object] = {
        "id": SOURCE_STREAM_ID,
        "source_id": SOURCE_ID,
        "source_key": SourceKey("tushare_primary_account"),
        "connector_code": ConnectorCode("tushare"),
        "connector_revision": 1,
        "stream_definition_id": STREAM_DEFINITION_ID,
        "stream_key": StreamKey("daily"),
        "stream_revision": 1,
        "enabled": True,
        "rate_limit_override": {"requests": 60},
        "timeout_override": {"seconds": 20},
        "coverage_constraints": {"markets": ["CN"]},
        "permission_evidence": {"license_id": "tushare-commercial-2026"},
        "health_status": SourceHealthStatus.UNKNOWN,
        "last_schema_probe_at": None,
        "lock_version": 1,
    }
    values.update(overrides)
    return SourceStream(**values)  # type: ignore[arg-type]


def health_check(**overrides: object) -> SourceHealthCheck:
    values: dict[str, object] = {
        "id": HEALTH_CHECK_ID,
        "source_id": SOURCE_ID,
        "source_stream_id": SOURCE_STREAM_ID,
        "kind": HealthCheckKind.CONNECTIVITY,
        "status": SourceHealthStatus.HEALTHY,
        "latency_ms": 120,
        "error_category": None,
        "error_code": None,
        "quota_summary": {"remaining": 1000, "resets_at": "2026-07-30T00:00:00Z"},
        "observed_schema_hash": None,
        "checked_at": CHECKED_AT,
    }
    values.update(overrides)
    return SourceHealthCheck(**values)  # type: ignore[arg-type]


def connector_model() -> SourceConnectorModel:
    return SourceConnectorModel(
        id=CONNECTOR_ID,
        code="tushare",
        revision=1,
        implementation_ref="tushare_connector",
        connector_version="1.4.29",
        capability_schema={"type": "object"},
        config_schema={"type": "object"},
        credential_schema={"type": "object"},
        status="active",
    )


def stream_definition_model() -> StreamDefinitionModel:
    return StreamDefinitionModel(
        id=STREAM_DEFINITION_ID,
        source_connector_id=CONNECTOR_ID,
        stream_key="daily",
        revision=1,
        capability_code="equity_daily_bar",
        request_schema={"type": "object"},
        response_schema_hash=f"sha256:{'a' * 64}",
        pagination_mode="page",
        page_limit=5000,
        default_rate_limit_policy={"requests": 80},
        timeout_policy={"seconds": 30},
        retry_policy={"max_attempts": 3},
        supports_incremental=True,
        supports_backfill=True,
        license_scope={"purposes": ["research"]},
        retention_constraints={"raw_days": 365},
        status="active",
    )


def source_model(
    *,
    source_id: str = SOURCE_ID,
    source_key: str = "tushare_primary_account",
) -> SourceModel:
    return SourceModel(
        id=source_id,
        source_connector_id=CONNECTOR_ID,
        connector_code="tushare",
        source_key=source_key,
        name="TuShare 主账号",
        environment="production",
        credential_ref="vault://wealth-quant/data-sources/tushare-primary",
        config={"base_url": "https://api.tushare.pro"},
        enabled=True,
        health_status="unknown",
        quota_policy={"requests": 80},
        compliance_policy={"allowed_purposes": ["research"]},
        created_by="system:catalog",
        updated_by="system:catalog",
    )


def source_stream_model() -> SourceStreamModel:
    return SourceStreamModel(
        id=SOURCE_STREAM_ID,
        source_id=SOURCE_ID,
        stream_definition_id=STREAM_DEFINITION_ID,
        source_connector_id=CONNECTOR_ID,
        enabled=True,
        rate_limit_override={"requests": 60},
        timeout_override={"seconds": 20},
        coverage_constraints={"markets": ["CN"]},
        permission_evidence={"license_id": "tushare-commercial-2026"},
        health_status="unknown",
    )


def health_check_model() -> SourceHealthCheckModel:
    return SourceHealthCheckModel(
        id=HEALTH_CHECK_ID,
        source_id=SOURCE_ID,
        source_stream_id=SOURCE_STREAM_ID,
        kind="connectivity",
        status="healthy",
        latency_ms=120,
        error_category=None,
        error_code=None,
        quota_summary={"remaining": 1000},
        observed_schema_hash=f"sha256:{'b' * 64}",
        checked_at=CHECKED_AT,
    )


def test_credential_ref_is_vault_only_and_redacted_by_default() -> None:
    credential_ref = CredentialRef("vault://wealth-quant/data-sources/tushare-primary")

    assert credential_ref.to_persistence_value().startswith("vault://")
    assert repr(credential_ref) == "CredentialRef('vault://***')"
    with pytest.raises(ValueError, match="vault://"):
        CredentialRef("https://example.test/token")
    with pytest.raises(ValueError, match="查询和片段"):
        CredentialRef("vault://wealth-quant/data-sources/tushare?token=secret")


def test_source_and_stream_log_values_exclude_credentials_and_configuration() -> None:
    configured_source = source()
    configured_stream = source_stream()
    encoded_log = json.dumps(
        {
            "source": configured_source.to_log_value(),
            "stream": configured_stream.to_log_value(),
        },
        ensure_ascii=False,
    )

    assert "vault://" not in repr(configured_source)
    assert "api.tushare.pro" not in repr(configured_source)
    assert "vault://" not in encoded_log
    assert "credential_ref" not in encoded_log
    assert "base_url" not in encoded_log
    assert "permission_evidence" not in encoded_log
    assert "primary" not in configured_source.to_log_value()
    assert "backup" not in configured_source.to_log_value()


@pytest.mark.parametrize(
    "field_value",
    [
        {"api_token": "plaintext"},
        {"nested": {"password": "plaintext"}},
        {"headers": [{"Authorization": "Bearer plaintext"}]},
    ],
)
def test_source_runtime_configuration_rejects_secret_fields(
    field_value: dict[str, object],
) -> None:
    with pytest.raises(ValueError, match="不得包含敏感字段"):
        source(config=field_value)
    with pytest.raises(ValueError, match="不得包含敏感字段"):
        source_stream(permission_evidence=field_value)
    with pytest.raises(ValueError, match="不得包含敏感字段"):
        health_check(quota_summary=field_value)


def test_health_check_is_consistent_and_deeply_immutable() -> None:
    check = health_check()
    degraded = health_check(
        status=SourceHealthStatus.DEGRADED,
        error_category=HealthErrorCategory.RATE_LIMITED,
        error_code="quota_near_limit",
    )

    assert check.status is SourceHealthStatus.HEALTHY
    assert degraded.error_category is HealthErrorCategory.RATE_LIMITED
    with pytest.raises(TypeError):
        check.quota_summary["remaining"] = 0  # type: ignore[index]
    with pytest.raises(ValueError, match="不能携带错误"):
        health_check(
            error_category=HealthErrorCategory.NETWORK,
            error_code="network_error",
        )
    with pytest.raises(ValueError, match="必须携带"):
        health_check(status=SourceHealthStatus.UNHEALTHY)
    with pytest.raises(ValueError, match="只能是"):
        health_check(status=SourceHealthStatus.UNKNOWN)


def test_source_repository_ports_require_optimistic_updates_and_append_only_health() -> None:
    source_methods = {
        name
        for name, value in SourceRepository.__dict__.items()
        if not name.startswith("_") and callable(value)
    }
    stream_methods = {
        name
        for name, value in SourceStreamRepository.__dict__.items()
        if not name.startswith("_") and callable(value)
    }
    health_methods = {
        name
        for name, value in SourceHealthCheckRepository.__dict__.items()
        if not name.startswith("_") and callable(value)
    }

    assert source_methods == {
        "add",
        "get",
        "get_by_key",
        "list_all",
        "list_by_connector",
        "update",
        "update_health_projection",
    }
    assert stream_methods == {
        "add",
        "get",
        "get_by_definition",
        "list_by_source",
        "update",
        "update_health_projection",
    }
    assert health_methods == {
        "append",
        "latest_by_kind",
        "latest_for_stream",
        "list_for_stream",
    }
    assert "update" not in health_methods
    assert "delete" not in health_methods


def test_orm_tables_separate_configuration_projection_and_health_facts() -> None:
    source_columns = set(SourceModel.__table__.columns.keys())
    stream_columns = set(SourceStreamModel.__table__.columns.keys())
    health_columns = set(SourceHealthCheckModel.__table__.columns.keys())
    forbidden_roles = {
        "primary",
        "backup",
        "validation",
        "role",
        "priority",
        "is_primary",
    }

    assert {"credential_ref", "lock_version", "health_status"} <= source_columns
    assert {"lock_version", "health_status", "last_schema_probe_at"} <= stream_columns
    assert {
        "source_stream_id",
        "status",
        "latency_ms",
        "error_category",
        "quota_summary",
        "checked_at",
    } <= health_columns
    assert forbidden_roles.isdisjoint(source_columns | stream_columns | health_columns)
    assert "credential_value" not in source_columns
    assert "error_message" not in health_columns


def test_connector_rejects_second_active_source_and_streams_enforce_connector_match() -> None:
    engine = sa.create_engine("sqlite://")

    @sa.event.listens_for(engine, "connect")
    def _enable_foreign_keys(
        dbapi_connection: object,
        _connection_record: object,
    ) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    mapped_engine = engine.execution_options(
        **data_platform_execution_options("sqlite", test_mode=True)
    )
    try:
        DataPlatformBase.metadata.create_all(mapped_engine)
        with Session(mapped_engine) as session:
            session.add_all(
                [
                    connector_model(),
                    stream_definition_model(),
                    source_model(),
                ]
            )
            session.commit()
            session.add(
                source_model(
                    source_id=SECOND_SOURCE_ID,
                    source_key="tushare_backup_account",
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
            connector_count = session.scalar(sa.select(sa.func.count(SourceModel.id)))
            assert connector_count == 1

            session.add(source_stream_model())
            session.commit()
            persisted = session.get(SourceStreamModel, SOURCE_STREAM_ID)
            assert persisted is not None
            assert persisted.source_connector_id == CONNECTOR_ID

            persisted.source_connector_id = "10000000-0000-0000-0000-000000000099"
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
    finally:
        DataPlatformBase.metadata.drop_all(mapped_engine)
        mapped_engine.dispose()
        engine.dispose()


def test_source_optimistic_lock_and_health_fact_immutability() -> None:
    engine = sa.create_engine("sqlite://")
    mapped_engine = engine.execution_options(
        **data_platform_execution_options("sqlite", test_mode=True)
    )
    try:
        DataPlatformBase.metadata.create_all(mapped_engine)
        with Session(mapped_engine) as setup:
            setup.add_all(
                [
                    connector_model(),
                    stream_definition_model(),
                    source_model(),
                    source_stream_model(),
                    health_check_model(),
                ]
            )
            setup.commit()

        with Session(mapped_engine) as first, Session(mapped_engine) as second:
            first_source = first.get(SourceModel, SOURCE_ID)
            second_source = second.get(SourceModel, SOURCE_ID)
            assert first_source is not None
            assert second_source is not None
            first_source.name = "TuShare 正式账号"
            first.commit()
            assert first_source.lock_version == 2
            second_source.name = "过期并发写入"
            with pytest.raises(StaleDataError):
                second.commit()

        with Session(mapped_engine) as session:
            fact = session.get(SourceHealthCheckModel, HEALTH_CHECK_ID)
            assert fact is not None
            fact.latency_ms = 121
            with pytest.raises(ImmutableHealthFactError, match="不可变追加事实"):
                session.commit()
            session.rollback()

            fact = session.get(SourceHealthCheckModel, HEALTH_CHECK_ID)
            assert fact is not None
            session.delete(fact)
            with pytest.raises(ImmutableHealthFactError, match="不可变追加事实"):
                session.commit()
            session.rollback()
    finally:
        DataPlatformBase.metadata.drop_all(mapped_engine)
        mapped_engine.dispose()
        engine.dispose()


def test_orm_validators_reject_plaintext_secret_configuration() -> None:
    with pytest.raises(ValueError, match="vault://"):
        SourceModel(
            source_connector_id=CONNECTOR_ID,
            connector_code="tushare",
            source_key="invalid",
            name="无效来源",
            environment="test",
            credential_ref="plaintext-token",
            config={},
            quota_policy={},
            compliance_policy={},
            created_by="system:test",
            updated_by="system:test",
        )
    with pytest.raises(ValueError, match="不得包含敏感字段"):
        source_model().config = {"api_key": "plaintext"}


def test_migration_has_append_only_guards_and_no_source_roles_or_secret_values() -> None:
    migration = MIGRATION_PATH.read_text(encoding="utf-8")

    assert '"data_sources"' in migration
    assert '"source_streams"' in migration
    assert '"source_health_checks"' in migration
    assert "reject_source_health_check_mutation" in migration
    assert "trg_source_health_checks_no_update" in migration
    assert "trg_source_health_checks_no_delete" in migration
    assert "credential_ref" in migration
    assert "credential_value" not in migration
    assert '"primary"' not in migration
    assert '"backup"' not in migration
    assert '"validation"' not in migration
