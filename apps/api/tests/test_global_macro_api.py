from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from wealth_quant.features.global_macro import SovereignCurve, YieldFrame, YieldPoint

from app.api.dependencies.data_platform import get_data_platform_principal
from app.application.source_control_contracts import CatalogPrincipal
from app.infrastructure import managed_data
from app.infrastructure.wealth_quant import global_macro
from app.main import create_app
from tests.managed_data_fixtures import seed_managed_source

pytest_plugins = ["tests.test_program_run_execution"]


def test全球利率接口独立降级并返回同日利差(monkeypatch, database):
    monkeypatch.setattr(managed_data, "SessionLocal", lambda: Session(database))
    with Session(database) as db:
        for code in ("us_treasury", "china_bond", "japan_mof", "ny_fed", "ecb"):
            seed_managed_source(db, code)
        db.commit()

    day = date(2026, 11, 27)

    def curve(market, end):
        if market in {"JP", "US_REAL"}:
            raise ConnectionError("样本源中断")
        values = {"CN": (1.2, 1.6), "US": (4.6, 4.8)}[market]
        return SovereignCurve(
            market,
            market,
            "测试来源",
            "https://example.test",
            (YieldFrame(day, (YieldPoint(24, values[0]), YieldPoint(120, values[1]))),),
        )

    monkeypatch.setattr(global_macro, "_read_cache", lambda *_: None)
    monkeypatch.setattr(global_macro, "_write_cache", lambda *_: None)
    monkeypatch.setattr(global_macro, "read_sovereign_curve", curve)
    monkeypatch.setattr(global_macro, "read_ny_fed_rates", lambda _: ())
    monkeypatch.setattr(global_macro, "read_ecb_policy_rate", lambda _: None)
    app = create_app()
    path = "/api/v1/market-monitor/global-macro"
    with TestClient(app) as client:
        assert client.get(f"{path}/rates").status_code == 401
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:market-viewer", frozenset({"viewer"})
        )
        assert client.get(f"{path}/invalid").status_code == 422
        response = client.get(f"{path}/rates")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "partial"
    assert {curve["market"] for curve in data["curves"]} == {"CN", "US"}
    spread = next(row for row in data["series"] if row["code"] == "CN-US10Y")
    assert spread["points"] == [{"date": "2026-11-27", "value": -320.0}]
    assert any(issue["source"] == "日本财务省" for issue in data["issues"])
