from __future__ import annotations

import ast
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.api.dependencies.data_platform import (
    get_data_platform_catalog_service,
    get_data_platform_principal,
)
from app.application.data import (
    AssetCatalogFilter,
    CatalogPageRequest,
    CatalogPrincipal,
    DataCatalogService,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    AssetKey,
    AssetKind,
    AssetStatus,
    AssetVisibility,
    CapabilityCode,
    ConnectorCode,
    ConnectorImplementationRef,
    ContentHash,
    DataAsset,
    DataClassification,
    PaginationMode,
    SourceConnector,
    StreamDefinition,
    StreamKey,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)
from app.main import create_app

NOW = datetime(2026, 7, 30, 9, tzinfo=UTC)
CONNECTOR_CODE = ConnectorCode("catalog_test")
STREAM_ID = "a1000000-0000-0000-0000-000000000001"
OBJECT_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}


@dataclass(frozen=True)
class CatalogTestContext:
    engine: sa.Engine
    factory: DataPlatformUnitOfWorkFactory
    service: DataCatalogService


def _asset(index: int) -> DataAsset:
    return DataAsset(
        id=f"a2000000-0000-0000-0000-{index:012d}",
        asset_key=AssetKey(f"catalog_asset_{index:02d}"),
        name=f"目录资产 {index}",
        description="用于验证目标数据资产目录。",
        domain="market_data" if index % 2 else "reference_data",
        owner="team:data-platform",
        asset_kind=AssetKind.TIMESERIES,
        classification=DataClassification.INTERNAL,
        visibility=AssetVisibility.ORGANIZATION,
        status=AssetStatus.ACTIVE,
        created_at=NOW,
    )


def _context(tmp_path: Path) -> CatalogTestContext:
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'catalog-api.db'}")
    mapped = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped)
    session_factory = create_data_platform_session_factory(engine, test_mode=True)
    factory = cast(
        DataPlatformUnitOfWorkFactory,
        lambda: SqlAlchemyDataPlatformUnitOfWork(session_factory),
    )
    with factory() as unit_of_work:
        unit_of_work.source_connectors.add_revision(
            SourceConnector(
                code=CONNECTOR_CODE,
                revision=1,
                implementation_ref=ConnectorImplementationRef("catalog_test"),
                connector_version="1.0.0",
                capability_schema=OBJECT_SCHEMA,
                config_schema={
                    **OBJECT_SCHEMA,
                    "properties": {"base_url": {"type": "string"}},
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
                response_schema_hash=ContentHash(f"sha256:{'a' * 64}"),
                pagination_mode=PaginationMode.PAGE,
                page_limit=5000,
                default_rate_limit_policy={"requests": 80},
                timeout_policy={"seconds": 30},
                retry_policy={"max_attempts": 3},
                supports_incremental=True,
                supports_backfill=True,
                license_scope={"purposes": ["research"]},
                retention_constraints={"raw_days": 30},
            )
        )
        for index in range(1, 7):
            unit_of_work.data_assets.add(_asset(index))
        unit_of_work.commit()
    return CatalogTestContext(
        engine=engine,
        factory=factory,
        service=DataCatalogService(factory),
    )


def _client(
    context: CatalogTestContext,
) -> tuple[TestClient, dict[str, CatalogPrincipal]]:
    app = create_app()
    principal = {
        "value": CatalogPrincipal(
            subject="user:catalog-admin",
            roles=frozenset({"admin"}),
        )
    }
    app.dependency_overrides[get_data_platform_catalog_service] = lambda: context.service
    app.dependency_overrides[get_data_platform_principal] = lambda: principal["value"]
    return TestClient(app), principal


def test_asset_api_has_filter_bound_cursor_and_context_honest_health(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    client, principal = _client(context)
    principal["value"] = CatalogPrincipal(
        subject="user:viewer",
        roles=frozenset({"viewer"}),
    )

    first = client.get("/api/v1/data/assets", params={"limit": 2})
    assert first.status_code == 200
    assert first.json()["total"] == 6
    assert len(first.json()["items"]) == 2
    assert "create_run" not in first.json()["items"][0]["allowed_actions"]
    cursor = first.json()["next_cursor"]
    second = client.get(
        "/api/v1/data/assets",
        params={"limit": 2, "cursor": cursor},
    )
    assert second.status_code == 200
    assert {item["asset_key"] for item in first.json()["items"]}.isdisjoint(
        item["asset_key"] for item in second.json()["items"]
    )

    mismatched = client.get(
        "/api/v1/data/assets",
        params={"limit": 2, "cursor": cursor, "domain": "market_data"},
    )
    assert mismatched.status_code == 422
    assert mismatched.json()["detail"]["code"] == "invalid_cursor"
    invalid_filter = client.get(
        "/api/v1/data/assets",
        params={"asset_kind": "provider_bound_product"},
    )
    assert invalid_filter.status_code == 422
    assert invalid_filter.json()["detail"]["code"] == "invalid_request"

    detail = client.get("/api/v1/data/assets/catalog_asset_01")
    assert detail.status_code == 200
    assert detail.json()["health"]["status"] == "unhealthy"
    assert detail.json()["default_fitness"] is None
    assert detail.json()["default_fitness_context"] is None
    assert len(detail.json()["health"]["facets"]) == 7
    assert "view_materializations" in detail.json()["asset"]["allowed_actions"]
    assert client.get("/api/v1/data/assets/catalog_asset_01/contracts").json()["items"] == []
    assert (
        client.get("/api/v1/data/assets/catalog_asset_01/materialization-definitions").json()[
            "items"
        ]
        == []
    )
    materializations = client.get(
        "/api/v1/data/assets/catalog_asset_01/materializations"
    )
    assert materializations.status_code == 200
    assert materializations.json() == {
        "items": [],
        "total": 0,
        "next_cursor": None,
    }
    invalid_materialization_status = client.get(
        "/api/v1/data/assets/catalog_asset_01/materializations",
        params={"status": "published"},
    )
    assert invalid_materialization_status.status_code == 422


def test_source_api_enforces_roles_and_never_returns_credential_binding(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    client, principal = _client(context)
    payload = {
        "connector_code": CONNECTOR_CODE.value,
        "connector_revision": 1,
        "source_key": "primary_catalog_source",
        "name": "主目录来源",
        "environment": "production",
        "credential_ref": "vault://wealth-quant/sources/catalog-primary",
        "config": {"base_url": "https://example.test"},
        "enabled": True,
        "quota_policy": {"requests": 80},
        "compliance_policy": {"purposes": ["research"]},
    }
    created = client.post("/api/v1/data/sources", json=payload)
    assert created.status_code == 201
    source_id = created.json()["source"]["id"]
    serialized = json.dumps(created.json(), ensure_ascii=False)
    assert "vault://" not in serialized
    assert "catalog-primary" not in serialized
    assert created.json()["source"]["credential_configured"] is True

    principal["value"] = CatalogPrincipal(
        subject="user:viewer",
        roles=frozenset({"viewer"}),
    )
    denied = client.post("/api/v1/data/sources", json=payload)
    assert denied.status_code == 403
    assert denied.json()["detail"]["code"] == "permission_denied"
    listed = client.get("/api/v1/data/sources")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["allowed_actions"] == ["view", "view_streams"]

    principal["value"] = CatalogPrincipal(
        subject="user:operator",
        roles=frozenset({"operator"}),
    )
    updated = client.patch(
        f"/api/v1/data/sources/{source_id}",
        json={"expected_lock_version": 1, "name": "主目录来源（已更新）"},
    )
    assert updated.status_code == 200
    assert updated.json()["source"]["lock_version"] == 2
    credential_denied = client.patch(
        f"/api/v1/data/sources/{source_id}",
        json={
            "expected_lock_version": 2,
            "credential_ref": "vault://wealth-quant/sources/catalog-rotated",
        },
    )
    assert credential_denied.status_code == 403
    unavailable = client.post(
        f"/api/v1/data/sources/{source_id}/health-check",
        json={},
    )
    assert unavailable.status_code == 503
    assert unavailable.json()["detail"]["code"] == "service_unavailable"


def test_connector_catalog_and_list_queries_are_bounded(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    principal = CatalogPrincipal(
        subject="user:catalog-admin",
        roles=frozenset({"admin"}),
    )
    statements: list[str] = []

    def record_statement(
        _connection: object,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: object,
    ) -> None:
        statements.append(statement)

    sa.event.listen(context.engine, "before_cursor_execute", record_statement)
    try:
        page = context.service.list_assets(
            AssetCatalogFilter(),
            CatalogPageRequest(limit=200),
            principal,
        )
        asset_query_count = len(statements)
        statements.clear()
        connectors = context.service.list_source_connectors(principal)
        connector_query_count = len(statements)
    finally:
        sa.event.remove(context.engine, "before_cursor_execute", record_statement)

    assert len(page.items) == 6
    assert asset_query_count == 1
    assert len(connectors) == 1
    assert connector_query_count == 2
    assert connectors[0].credential_field_names == ("access_token",)
    assert not hasattr(connectors[0], "credential_schema")


def test_openapi_only_exposes_target_dtos_for_new_routes() -> None:
    schema = create_app().openapi()
    target_paths = {
        path: value
        for path, value in schema["paths"].items()
        if path.startswith("/api/v1/data/assets")
        or path.startswith("/api/v1/data/sources")
        or path == "/api/v1/data/source-connectors"
    }
    serialized = json.dumps(target_paths, sort_keys=True)

    assert len(target_paths) == 13
    assert "/api/v1/data/assets/{asset_key}/materializations" in target_paths
    for legacy_name in (
        "DataProductRead",
        "DataProviderWithHealthRead",
        "DataDatasetCatalogItemRead",
    ):
        assert legacy_name not in serialized
    assert "DataAssetPageRead" in serialized
    assert "DataSourceCreate" in serialized
    assert "AssetCheckResultPageRead" in serialized
    assert "AssetMaterializationPageRead" in serialized
    assert "FitnessEvaluationCreate" in serialized
    assert (
        schema["components"]["schemas"]["DataSourceCreate"]["properties"]["credential_ref"][
            "writeOnly"
        ]
        is True
    )


def test_target_route_is_thin_and_isolated_from_orm_and_old_datahub() -> None:
    route_path = Path(__file__).resolve().parents[1] / "app/api/v1/data_platform.py"
    source = route_path.read_text(encoding="utf-8")
    imports = {
        node.module
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }

    assert "app.application.data" in imports
    assert "app.schemas.data_platform" in imports
    assert not any(
        module == forbidden or module.startswith(f"{forbidden}.")
        for module in imports
        for forbidden in (
            "sqlalchemy",
            "app.domain",
            "app.infrastructure",
            "app.datahub",
            "app.schemas.datahub",
            "app.schemas.data_products",
        )
    )
    assert "Session" not in source
