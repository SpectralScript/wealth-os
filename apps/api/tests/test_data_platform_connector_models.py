from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.application.data import (
    SourceConnectorRepository,
    StreamDefinitionRepository,
)
from app.domain.data import (
    CapabilityCode,
    ConnectorCode,
    ConnectorImplementationRef,
    ContentHash,
    PaginationMode,
    PublishedDefinitionStatus,
    SourceConnector,
    StreamDefinition,
    StreamKey,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
    DefinitionRevisionMutationError,
    SourceConnectorModel,
    StreamDefinitionModel,
    data_platform_execution_options,
)

API_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = API_ROOT / "alembic/versions/20260729_0094_connector_stream_definitions.py"

OBJECT_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}


def source_connector(**overrides: object) -> SourceConnector:
    values: dict[str, object] = {
        "code": ConnectorCode("tushare"),
        "revision": 1,
        "implementation_ref": ConnectorImplementationRef("tushare_connector"),
        "connector_version": "1.4.29",
        "capability_schema": {
            **OBJECT_SCHEMA,
            "properties": {"equity_daily_bar": {"type": "object"}},
        },
        "config_schema": {
            **OBJECT_SCHEMA,
            "properties": {"base_url": {"type": "string"}},
        },
        "credential_schema": {
            **OBJECT_SCHEMA,
            "properties": {"access_token": {"type": "string"}},
        },
    }
    values.update(overrides)
    return SourceConnector(**values)  # type: ignore[arg-type]


def stream_definition(**overrides: object) -> StreamDefinition:
    values: dict[str, object] = {
        "id": "20000000-0000-0000-0000-000000000001",
        "connector_code": ConnectorCode("tushare"),
        "connector_revision": 1,
        "stream_key": StreamKey("daily"),
        "revision": 1,
        "capability_code": CapabilityCode("equity_daily_bar"),
        "request_schema": OBJECT_SCHEMA,
        "response_schema_hash": ContentHash(f"sha256:{'a' * 64}"),
        "pagination_mode": PaginationMode.PAGE,
        "page_limit": 5000,
        "default_rate_limit_policy": {"requests": 80, "window_seconds": 60},
        "timeout_policy": {"seconds": 30},
        "retry_policy": {"max_attempts": 3, "backoff": "exponential"},
        "supports_incremental": True,
        "supports_backfill": True,
        "license_scope": {"purposes": ["research", "production"]},
        "retention_constraints": {"raw_days": 365},
    }
    values.update(overrides)
    return StreamDefinition(**values)  # type: ignore[arg-type]


def connector_model(**overrides: object) -> SourceConnectorModel:
    values: dict[str, object] = {
        "code": "tushare",
        "revision": 1,
        "implementation_ref": "tushare_connector",
        "connector_version": "1.4.29",
        "capability_schema": {"type": "object"},
        "config_schema": {"type": "object"},
        "credential_schema": {"type": "object"},
        "status": "active",
    }
    values.update(overrides)
    return SourceConnectorModel(**values)


def stream_model(connector: SourceConnectorModel, **overrides: object) -> StreamDefinitionModel:
    values: dict[str, object] = {
        "connector": connector,
        "stream_key": "daily",
        "revision": 1,
        "capability_code": "equity_daily_bar",
        "request_schema": {"type": "object"},
        "response_schema_hash": f"sha256:{'a' * 64}",
        "pagination_mode": "page",
        "page_limit": 5000,
        "default_rate_limit_policy": {"requests": 80, "window_seconds": 60},
        "timeout_policy": {"seconds": 30},
        "retry_policy": {"max_attempts": 3},
        "supports_incremental": True,
        "supports_backfill": True,
        "license_scope": {"purposes": ["research"]},
        "retention_constraints": {"raw_days": 365},
        "status": "active",
    }
    values.update(overrides)
    return StreamDefinitionModel(**values)


def test_connector_definition_uses_registry_key_and_separates_secret_schema() -> None:
    connector = source_connector()

    assert connector.implementation_ref == ConnectorImplementationRef("tushare_connector")
    assert connector.status is PublishedDefinitionStatus.ACTIVE
    assert "access_token" not in connector.config_schema["properties"]
    assert "access_token" in connector.credential_schema["properties"]

    with pytest.raises(ValueError, match="小写 snake_case"):
        ConnectorImplementationRef("app.sources.tushare:TushareConnector")
    with pytest.raises(ValueError, match="非敏感配置"):
        source_connector(
            config_schema={
                **OBJECT_SCHEMA,
                "properties": {
                    "transport": {
                        "type": "object",
                        "properties": {"api_token": {"type": "string"}},
                    }
                },
            }
        )
    with pytest.raises(ValueError, match="不能包含凭证值"):
        source_connector(
            credential_schema={
                **OBJECT_SCHEMA,
                "properties": {
                    "access_token": {
                        "type": "string",
                        "default": "not-allowed",
                    }
                },
            }
        )


def test_connector_and_stream_revisions_are_deeply_immutable() -> None:
    connector = source_connector()
    stream = stream_definition()

    with pytest.raises(FrozenInstanceError):
        connector.connector_version = "1.4.30"  # type: ignore[misc]
    with pytest.raises(TypeError):
        connector.config_schema["base_url"] = "https://example.test"  # type: ignore[index]
    with pytest.raises(TypeError):
        stream.retry_policy["max_attempts"] = 4  # type: ignore[index]

    deprecated = connector.deprecate()
    retired = deprecated.retire()
    assert connector.status is PublishedDefinitionStatus.ACTIVE
    assert deprecated.status is PublishedDefinitionStatus.DEPRECATED
    assert retired.status is PublishedDefinitionStatus.RETIRED
    with pytest.raises(ValueError, match="只有 active"):
        deprecated.deprecate()


@pytest.mark.parametrize("version", ["1", "v1.2.3", "01.2.3", "1.2"])
def test_connector_version_rejects_non_semver(version: str) -> None:
    with pytest.raises(ValueError, match="SemVer"):
        source_connector(connector_version=version)


def test_stream_definition_validates_pagination_and_policy_shapes() -> None:
    assert stream_definition().supports_incremental is True
    no_pagination = stream_definition(
        pagination_mode=PaginationMode.NONE,
        page_limit=None,
    )
    assert no_pagination.page_limit is None

    with pytest.raises(ValueError, match="不能设置 page_limit"):
        stream_definition(pagination_mode=PaginationMode.NONE, page_limit=1)
    with pytest.raises(ValueError, match="正整数"):
        stream_definition(page_limit=0)
    with pytest.raises(TypeError, match="JSON object"):
        stream_definition(timeout_policy=["30"])  # type: ignore[list-item]


def test_repository_ports_only_expose_revision_and_lifecycle_operations() -> None:
    connector_methods = {
        name
        for name, value in SourceConnectorRepository.__dict__.items()
        if not name.startswith("_") and callable(value)
    }
    stream_methods = {
        name
        for name, value in StreamDefinitionRepository.__dict__.items()
        if not name.startswith("_") and callable(value)
    }

    assert connector_methods == {
        "add_revision",
        "get_active",
        "get_revision",
        "list_active",
        "list_revisions",
        "transition_status",
    }
    assert stream_methods == connector_methods
    assert "save" not in connector_methods | stream_methods
    assert "update" not in connector_methods | stream_methods


def test_orm_metadata_is_schema_qualified_and_contains_no_runtime_source_state() -> None:
    connector_table = SourceConnectorModel.__table__
    stream_table = StreamDefinitionModel.__table__
    prohibited_columns = {
        "config",
        "credential_ref",
        "enabled",
        "health_status",
        "last_checked_at",
        "secret",
        "token",
    }

    assert connector_table.schema == DATA_PLATFORM_SCHEMA
    assert stream_table.schema == DATA_PLATFORM_SCHEMA
    assert connector_table.fullname == "data_platform.source_connectors"
    assert stream_table.fullname == "data_platform.stream_definitions"
    assert prohibited_columns.isdisjoint(connector_table.columns.keys())
    assert prohibited_columns.isdisjoint(stream_table.columns.keys())
    assert {foreign_key.target_fullname for foreign_key in stream_table.foreign_keys} == {
        "data_platform.source_connectors.id"
    }
    assert {
        index.name for index in connector_table.indexes | stream_table.indexes if index.unique
    } == {
        "uq_source_connectors_active_code",
        "uq_stream_definitions_active_key",
    }


def test_sqlite_persistence_enforces_active_uniqueness_and_immutable_revisions() -> None:
    engine = sa.create_engine("sqlite://")
    options = data_platform_execution_options("sqlite", test_mode=True)
    mapped_engine = engine.execution_options(**options)
    try:
        DataPlatformBase.metadata.create_all(
            mapped_engine,
            tables=[
                SourceConnectorModel.__table__,
                StreamDefinitionModel.__table__,
            ],
        )
        session = Session(bind=mapped_engine)
        try:
            connector = connector_model()
            stream = stream_model(connector)
            session.add_all([connector, stream])
            session.commit()

            connector.connector_version = "1.4.30"
            with pytest.raises(DefinitionRevisionMutationError, match="不可原地修改"):
                session.commit()
            session.rollback()

            connector = session.get(SourceConnectorModel, connector.id)
            assert connector is not None
            connector.status = "deprecated"
            session.commit()
            assert connector.deprecated_at is not None

            next_connector = connector_model(
                revision=2,
                connector_version="1.4.30",
            )
            session.add(next_connector)
            session.commit()

            session.add(
                connector_model(
                    revision=3,
                    connector_version="1.4.31",
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
        finally:
            session.close()
            DataPlatformBase.metadata.drop_all(
                mapped_engine,
                tables=[
                    StreamDefinitionModel.__table__,
                    SourceConnectorModel.__table__,
                ],
            )
    finally:
        mapped_engine.dispose()
        engine.dispose()


def test_database_rejects_arbitrary_implementation_import_path() -> None:
    engine = sa.create_engine("sqlite://")
    options = data_platform_execution_options("sqlite", test_mode=True)
    mapped_engine = engine.execution_options(**options)
    try:
        SourceConnectorModel.__table__.create(mapped_engine)
        session = Session(bind=mapped_engine)
        try:
            session.add(
                connector_model(
                    implementation_ref="app.sources.tushare:TushareConnector",
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
        finally:
            session.close()
            SourceConnectorModel.__table__.drop(mapped_engine)
    finally:
        mapped_engine.dispose()
        engine.dispose()


def test_migration_creates_only_connector_catalog_tables_without_source_configuration() -> None:
    source = MIGRATION_PATH.read_text(encoding="utf-8")

    assert '"source_connectors"' in source
    assert '"stream_definitions"' in source
    assert '"data_sources"' not in source
    assert '"source_streams"' not in source
    assert '"source_health_checks"' not in source
    assert "credential_ref" not in source
    assert "health_status" not in source
    assert "implementation_ref NOT LIKE '%:%'" in source
