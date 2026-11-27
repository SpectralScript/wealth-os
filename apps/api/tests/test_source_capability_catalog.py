"""P02-S01：公共元数据、配置/依赖分层与来源执行失败关闭。"""

from dataclasses import replace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.dependencies.data_platform import (
    get_data_platform_principal,
    get_source_control_service,
)
from app.application.quant_gateway import QuantGatewayDependencyError, QuantGatewayIncompatibleError
from app.application.source_control_contracts import (
    CatalogPermissionDeniedError,
    CatalogPrincipal,
    CatalogServiceUnavailableError,
    ConfigureSourceRequest,
    SetSourceEnabledRequest,
    SourceConnectionTestRequest,
)
from app.infrastructure.wealth_quant import WealthQuantGateway
from app.main import create_app
from app.models.source_control import SourceControlConnection
from tests.test_source_control_plane import _service

ADMIN = CatalogPrincipal(subject="user:admin", roles=frozenset({"admin"}))
VIEWER = CatalogPrincipal(subject="user:viewer", roles=frozenset({"viewer"}))


def test_real_catalog_matches_public_provider_and_schema_without_io(tmp_path, monkeypatch):
    from wealth_quant.data.processing.catalog import STANDARD_SPECS
    from wealth_quant.providers.tushare import TushareConfig, TushareProvider

    provider = TushareConfig().create_provider()
    forbidden = Mock(side_effect=AssertionError("目录查询不得采集或读取凭证。"))
    monkeypatch.setattr(TushareConfig, "resolve", forbidden)
    for method in ("fetch_raw", "fetch_native", "fetch_scope", "fetch_snapshot"):
        monkeypatch.setattr(TushareProvider, method, forbidden)
    runtime = tmp_path / "never-create-workspace"
    catalog = WealthQuantGateway(runtime_root=runtime).describe_sources()
    tushare = next(item for item in catalog if item.connector_code == "tushare")
    assert tushare.native_methods == provider.native_endpoints
    assert {item.name for item in tushare.data_types} == {
        item.data_name for item in provider.capabilities.resources
    }
    for item in tushare.data_types:
        spec = STANDARD_SPECS[item.name]
        assert item.schema_hash == str(spec.spec_hash)
        assert [(f.name, f.type, f.nullable, f.unit) for f in item.fields] == [
            (f.name, str(f.type), f.nullable, (f.metadata or {}).get(b"unit", b"").decode() or None)
            for f in spec.schema
        ]
    fund = next(item for item in tushare.data_types if item.name == "fund_prices")
    assert next(f for f in fund.fields if f.name == "close").unit == "CNY/unit"
    daily = next(item for item in tushare.data_types if item.name == "daily_prices")
    assert next(f for f in daily.fields if f.name == "volume").unit is None
    assert not any(item.probe_supported for item in catalog)
    assert not runtime.exists()
    forbidden.assert_not_called()


def test_missing_optional_sdk_does_not_erase_library_metadata(monkeypatch):
    from types import SimpleNamespace

    import wealth_quant.providers
    from wealth_quant.providers.akshare.provider import SUPPORTED_ENDPOINTS

    monkeypatch.setattr(
        wealth_quant.providers,
        "optional_dependency_status",
        lambda names: tuple(SimpleNamespace(name=n, installed=False) for n in names),
    )
    catalog = WealthQuantGateway().describe_sources()
    assert all(not item.dependency_installed for item in catalog)
    assert catalog[0].data_types
    assert set(catalog[1].native_methods) == SUPPORTED_ENDPOINTS
    assert catalog[1].data_types == ()


@pytest.mark.parametrize("invalid", ["schema_mismatch", "unbounded_catalog"])
def test_catalog_rejects_mismatched_schema_or_unbounded_metadata(monkeypatch, invalid):
    from types import SimpleNamespace

    from wealth_quant.providers.tushare import TushareConfig

    resources = TushareConfig().create_provider().capabilities.resources
    values = (
        (replace(resources[0], spec_hash=resources[1].spec_hash),)
        if invalid == "schema_mismatch"
        else resources * 257
    )
    monkeypatch.setattr(
        TushareConfig,
        "create_provider",
        lambda _: SimpleNamespace(
            capabilities=SimpleNamespace(resources=values),
            native_endpoints=(),
        ),
    )
    with pytest.raises(QuantGatewayIncompatibleError, match="不一致|超过"):
        WealthQuantGateway().describe_sources()


def _catalog_service(tmp_path):
    service, sessions = _service(tmp_path)
    capabilities = tuple(
        replace(item, probe_supported=False) for item in service._quant.describe_sources()
    )
    gateway = Mock(wraps=service._quant)
    gateway.describe_sources.return_value = capabilities
    gateway.probe_source.side_effect = AssertionError("未接入的来源不得执行。")
    service._quant = gateway
    return service, sessions, gateway


def _configure(service):
    return service.configure_source(
        "tushare",
        ConfigureSourceRequest(
            connector_revision=1,
            expected_lock_version=None,
            name="目录测试来源",
            environment="test",
            credential_ref=None,
            credentials={"access_token": "source-catalog-disposable-token"},
            config={"timeout_seconds": 10},
            enabled=False,
            health_check_interval_seconds=3600,
            quota_policy={},
            compliance_policy={},
        ),
        ADMIN,
    )["source"]


def test_akshare_can_save_and_edit_without_credentials_or_online_access(tmp_path):
    service, sessions, gateway = _catalog_service(tmp_path)
    gateway.describe_sources.return_value = tuple(
        replace(item, dependency_installed=False) if item.connector_code == "akshare" else item
        for item in gateway.describe_sources.return_value
    )
    app = create_app()
    app.dependency_overrides[get_source_control_service] = lambda: service
    app.dependency_overrides[get_data_platform_principal] = lambda: ADMIN
    url = "/api/v1/data/source-connectors/akshare/configuration"
    payload = {
        "connector_revision": 1,
        "name": "AKShare 公开来源",
        "environment": "test",
        "config": {"timeout_seconds": 45},
        "enabled": False,
    }
    with TestClient(app) as client:
        private_reference = client.put(url, json={**payload, "credential_ref": "vault://private"})
        assert private_reference.status_code == 422
        assert client.put(url, json={**payload, "credentials": {}}).status_code == 422
        created = client.put(url, json=payload)
        assert created.status_code == 200
        source = created.json()["source"]
        assert source["credential_configured"] is False
        assert source["enabled"] is False
        assert source["config"]["timeout_seconds"] == 45

        updated = client.put(
            url,
            json={
                **payload,
                "expected_lock_version": source["lock_version"],
                "config": {"timeout_seconds": 60},
                "credential_ref": "vault://public/akshare",
            },
        )
        assert updated.status_code == 200
        assert updated.json()["source"]["config"]["timeout_seconds"] == 60
        enabled = client.patch(
            f"/api/v1/data/sources/{source['id']}/enabled",
            json={
                "expected_lock_version": updated.json()["source"]["lock_version"],
                "enabled": True,
            },
        )
        assert enabled.status_code == 200
        assert enabled.json()["source"]["enabled"] is True
        assert "health_check" not in enabled.json()["allowed_actions"]
    with sessions() as db:
        assert db.scalar(select(SourceControlConnection)).credential_ref == "vault://public/akshare"
    gateway.probe_source.assert_not_called()


def test_configuration_dependency_and_host_admission_are_independent(tmp_path):
    service, sessions, gateway = _catalog_service(tmp_path)
    catalog = {item["code"]: item for item in service.list_source_connectors(VIEWER)}
    assert catalog["tushare"]["availability"]["code"] == "not_configured"
    assert all(item["allowed_actions"] == ("view",) for item in catalog.values())
    source = _configure(service)
    assert service.list_source_connectors(ADMIN)[1]["availability"]["code"] == "disabled"
    service.set_source_enabled(source["id"], SetSourceEnabledRequest(1, True), ADMIN)
    assert service.list_source_connectors(ADMIN)[1]["availability"]["code"] == "not_integrated"
    with sessions() as db:
        row = db.scalar(select(SourceControlConnection))
        row.health_status = "unhealthy"
        db.commit()
    assert service.list_source_connectors(ADMIN)[1]["availability"]["code"] == "source_failed"
    gateway.describe_sources.return_value = tuple(
        replace(item, dependency_installed=False) for item in gateway.describe_sources.return_value
    )
    state = service.list_source_connectors(ADMIN)[1]["availability"]
    assert state["code"] == "dependency_missing"
    assert state["configuration_state"] == "configured" and state["health_status"] == "unhealthy"
    assert "source-catalog-disposable-token" not in str(service.list_source_connectors(ADMIN))
    gateway.probe_source.assert_not_called()


def test_unadmitted_probe_is_blocked_before_credential_resolution_and_worker_call(tmp_path):
    service, _, gateway = _catalog_service(tmp_path)
    source = _configure(service)
    service.set_source_enabled(source["id"], SetSourceEnabledRequest(1, True), ADMIN)
    service._resolver = Mock()
    with pytest.raises(CatalogServiceUnavailableError, match="仅接通来源能力目录"):
        service.test_source_connection(
            SourceConnectionTestRequest("tushare", 1, "vault://sensitive", {}), ADMIN
        )
    with pytest.raises(CatalogServiceUnavailableError):
        service.run_source_health_check(source["id"], ADMIN)
    assert service.probe_due() == 0
    service._resolver.resolve.assert_not_called()
    gateway.probe_source.assert_not_called()
    assert "health_check" not in service.get_source(source["id"], ADMIN)["allowed_actions"]


def test_saved_control_facts_and_disable_remain_available_when_library_is_unavailable(tmp_path):
    service, _, gateway = _catalog_service(tmp_path)
    source = _configure(service)
    service.set_source_enabled(source["id"], SetSourceEnabledRequest(1, True), ADMIN)
    gateway.describe_sources.side_effect = QuantGatewayDependencyError("library-unavailable")
    assert service.get_source(source["id"], VIEWER)["source"]["enabled"] is True
    disabled = service.set_source_enabled(source["id"], SetSourceEnabledRequest(2, False), ADMIN)
    assert disabled["source"]["enabled"] is False
    assert "health_check" not in disabled["allowed_actions"]


def test_catalog_http_auth_permission_and_unavailable_contract(tmp_path):
    service, _, gateway = _catalog_service(tmp_path)
    app = create_app()
    app.dependency_overrides[get_source_control_service] = lambda: service
    with TestClient(app) as client:
        assert client.get("/api/v1/data/source-connectors").status_code == 401
        app.dependency_overrides[get_data_platform_principal] = lambda: VIEWER
        response = client.get("/api/v1/data/source-connectors")
        assert response.status_code == 200
        assert all(item["allowed_actions"] == ["view"] for item in response.json())
        assert (
            client.put(
                "/api/v1/data/source-connectors/tushare/configuration",
                json={
                    "connector_revision": 1,
                    "name": "禁止写入",
                    "environment": "test",
                    "config": {},
                    "enabled": False,
                    "health_check_interval_seconds": 3600,
                    "quota_policy": {},
                    "compliance_policy": {},
                },
            ).status_code
            == 403
        )
        gateway.describe_sources.side_effect = QuantGatewayDependencyError("private-path-or-secret")
        response = client.get("/api/v1/data/source-connectors")
        assert response.status_code == 503
        assert "private" not in response.text
    with pytest.raises(CatalogPermissionDeniedError):
        service.list_source_connectors(CatalogPrincipal("unknown", frozenset({"unknown"})))
