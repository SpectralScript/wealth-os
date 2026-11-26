"""因子只读目录与当前 WealthQuant 公共契约一致。"""

from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.api.v1.auth import get_current_user
from app.application.quant_gateway import QuantGatewayDependencyError
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway
from app.main import create_app


def test_因子目录与定义一致且不计算或读取市场数据(tmp_path, monkeypatch):
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.providers.tushare import TushareConfig, TushareProvider
    from wealth_quant.workspace.factors import FactorAccessor

    forbidden = Mock(side_effect=AssertionError("元数据读取不应运行评估或访问数据来源"))
    monkeypatch.setattr(TushareConfig, "resolve", forbidden)
    for operation in ("fetch_raw", "fetch_scope", "fetch_native", "fetch_snapshot"):
        monkeypatch.setattr(TushareProvider, operation, forbidden)
    monkeypatch.setattr(FactorAccessor, "evaluate", forbidden)
    monkeypatch.setattr(FactorAccessor, "values", forbidden)
    monkeypatch.setattr(FactorAccessor, "definition", property(forbidden))

    root = tmp_path / "customer-data"
    gateway = WealthQuantGateway(runtime_root=root)
    catalog = gateway.list_factors()
    with open_workspace(WorkspaceConfig(root=tmp_path / "public")) as workspace:
        availability = workspace.factors.availability()
        assert {item.name: item.availability_reason for item in catalog.items} == availability
        assert {item.name for item in catalog.items if item.availability_reason is None} == set(
            workspace.factors.available_factors()
        )
        for name in ("book_to_price", "close_to_moving_average_5d"):
            detail = gateway.describe_factor(name)
            assert detail is not None
            definition = workspace.features.definition(name)
            assert detail.source_identity == catalog.source_identity
            assert detail.factor.definition_hash == str(definition.definition_hash)
            assert detail.evaluation_frequency == "daily"
            assert detail.window_length == definition.window.length
            assert detail.parameters["required_columns"] == list(
                definition.calculation.parameters["required_columns"]
            )
            assert [(f.name, f.type, f.nullable, f.unit) for f in detail.fields] == [
                (
                    f.name,
                    str(f.type),
                    f.nullable,
                    (f.metadata or {}).get(b"unit", b"").decode() or None,
                )
                for f in workspace.features.schema(name)
            ]
            assert [
                (d.column, d.sources, d.frequency, d.observation_lag_sessions)
                for d in detail.dependencies
            ] == [
                (d.column, d.sources, d.frequency, d.observation_lag_sessions)
                for d in workspace.features.dependencies(name)
            ]
        blocked = gateway.describe_factor("announced_holder_contraction")
        assert blocked is not None
        assert blocked.factor.availability_reason == availability[blocked.factor.name]
        assert blocked.dependency_reason and blocked.evaluation_frequency is None
        assert blocked.dependencies and all(d.frequency is None for d in blocked.dependencies)
    assert gateway.describe_factor("unknown_factor") is None
    assert not root.exists()
    forbidden.assert_not_called()


def test_目录与详情通过认证并按公开身份读取(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "cannot-create")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    with TestClient(app) as client:
        assert client.get("/api/v1/quant/factors").status_code == 401
        assert client.get("/api/v1/quant/factors/book_to_price").status_code == 401
        app.dependency_overrides[get_current_user] = lambda: object()
        catalog = client.get("/api/v1/quant/factors")
        assert catalog.status_code == 200
        detail = client.get("/api/v1/quant/factors/book_to_price")
        assert detail.status_code == 200
        assert detail.json()["factor"] in catalog.json()["items"]
        assert detail.json()["source_identity"] == catalog.json()["source_identity"]
        assert client.get("/api/v1/quant/factors/unknown_factor").status_code == 404
        assert client.get("/api/v1/quant/factors/INVALID!").status_code == 422


def test_目录与详情在依赖不可用时返回可恢复错误():
    app = create_app()
    gateway = Mock(
        list_factors=Mock(side_effect=QuantGatewayDependencyError("因子目录依赖不可用。")),
        describe_factor=Mock(side_effect=QuantGatewayDependencyError("因子目录依赖不可用。")),
    )
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        for path in ("/api/v1/quant/factors", "/api/v1/quant/factors/book_to_price"):
            result = client.get(path)
            assert result.status_code == 503
            assert result.json()["error"]["code"] == "quant_dependency_unavailable"
