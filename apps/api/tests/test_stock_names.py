from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.dependencies.data_platform import get_data_platform_principal
from app.application.source_control_contracts import CatalogPrincipal
from app.db.session import get_db
from app.main import create_app
from app.models import Exchange, Instrument, Market


def test_名称目录按权限和登记股票范围读取():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    for table in (Market, Exchange, Instrument):
        table.__table__.create(engine)
    app = create_app()
    url = "/api/v1/market-monitor/instruments/stock-names"
    with Session(engine) as db, TestClient(app) as client:
        market = Market(code="CN", name="境内", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(market=market, code="SSE", name="上交所")
        for code, kind in [
            ("600000", "stock"),
            ("000001", "index"),
            ("511010", "etf"),
            ("920001.BJ", "stock"),
        ]:
            db.add(
                Instrument(
                    market=market,
                    exchange=exchange,
                    symbol=code,
                    name="测试证券",
                    instrument_type=kind,
                    lot_size=100,
                    tick_size=0.01,
                    listing_status="active",
                )
            )
        db.commit()
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:test", frozenset({"guest"})
        )
        assert client.get(url).status_code == 403
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:test", frozenset({"viewer"})
        )
        assert client.get(url).json() == [
            {"market": "CN", "exchange": "SSE", "symbol": "600000", "name": "测试证券"}
        ]

        assert [
            row["symbol"] for row in client.get(url, params={"include_securities": True}).json()
        ] == ["511010", "600000"]


def test_证券目录只读已授权的历史股票与基金并隔离缺失和歧义(monkeypatch):
    from datetime import date
    from types import SimpleNamespace as Row

    from app.infrastructure.wealth_quant import market_instrument_search as search

    app = create_app()
    url = "/api/v1/market-monitor/instruments/security-names"
    with TestClient(app) as client:
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:test", frozenset({"guest"})
        )
        assert client.get(url).status_code == 403
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:test", frozenset({"viewer"})
        )
        monkeypatch.setattr(search, "_enabled_source", lambda: None)
        assert client.get(url).json()["status"] == "unconfigured"
        monkeypatch.setattr(
            search, "_enabled_source", lambda: Row(source_id="test", source_revision=1)
        )
        day = search.market_directory_day()

        def stocks(*args, **kwargs):
            return Row(
                day=day,
                value=[
                    Row(
                        symbol="600001.SH",
                        name="退市样本",
                        listed_on=date(2000, 1, 1),
                        delisted_on=date(2010, 1, 1),
                    ),
                    Row(symbol="600002.SH", name="未上市", listed_on=date.max),
                    Row(symbol="920001.BJ", name="范围外", listed_on=date.min),
                ],
            )

        monkeypatch.setattr(search, "read_market_listing_directory", stocks)
        monkeypatch.setattr(search, "_fund_directory", lambda _: None)
        result = client.get(url).json()
        assert result["status"] == "partial" and result["names"] == {"600001.SH": "退市样本"}
        funds = [Row(listed_on=date.min, instrument=Row(symbol="511010.SH", name="国债 ETF"))]
        monkeypatch.setattr(search, "_fund_directory", lambda _: Row(day=day, value=funds))
        result = client.get(url).json()
        assert result["status"] == "ok" and result["names"]["511010.SH"] == "国债 ETF"
        assert result["fund_symbols"] == ["511010.SH"]
        funds.append(Row(listed_on=date.min, instrument=Row(symbol="511010.SH", name="冲突名称")))
        result = client.get(url).json()
        assert "511010.SH" not in result["names"] and not result["fund_symbols"]
        monkeypatch.setattr(search, "_fund_directory", lambda _: None)
        monkeypatch.setattr(search, "read_market_listing_directory", lambda *a, **kw: None)
        assert client.get(url).json()["status"] == "unavailable"
