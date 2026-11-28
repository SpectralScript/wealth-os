from contextlib import nullcontext
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
from wealth_quant.providers.tushare import instrument_details

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.v1 import market_monitor
from app.application.source_control_contracts import CatalogPrincipal
from app.infrastructure.wealth_quant import market_equity_snapshot as adapter
from app.main import create_app
from app.schemas.market_equity_snapshot import MarketEquitySnapshotRead, MarketEquitySnapshotRequest


def test按日期缓存批量行情且每日指标失败时保留价格(monkeypatch):
    day = date(2026, 11, 27)
    source = SimpleNamespace(key="source", provider=Mock())
    cache = {}
    monkeypatch.setattr(adapter, "_enabled_source", lambda: source)
    monkeypatch.setattr(adapter, "market_data_cutoff", lambda: day)
    monkeypatch.setattr(adapter, "read_market_calendar", lambda *_: (day,))
    monkeypatch.setattr(adapter, "refresh_lock", lambda _: nullcontext(True))
    monkeypatch.setattr(
        adapter, "_read_cache",
        lambda key, schema: schema.validate_json(cache[key]) if key in cache else None,
    )
    monkeypatch.setattr(
        adapter, "_write_cache", lambda key, content, _: cache.update({key: content})
    )
    daily = Mock(return_value={"600000.SH": {"close": 10}, "000001.SZ": {"close": 15}})
    indicators = Mock(side_effect=ValueError)
    monkeypatch.setattr(instrument_details, "stock_session_quotes", daily)
    monkeypatch.setattr(instrument_details, "stock_session_indicators", indicators)

    first = adapter.read_equity_snapshot(MarketEquitySnapshotRequest(symbols=["600000.SH"]))
    assert first.trade_date == day
    assert first.quotes_status == "ok"
    assert first.indicators_status == "unavailable"
    assert first.items["600000.SH"].close == 10
    assert first.items["600000.SH"].turnover_rate is None
    second = adapter.read_equity_snapshot(MarketEquitySnapshotRequest(
        symbols=["000001.SZ", "000002.SZ"], trade_date=day, include="quotes",
    ))
    assert list(second.items) == ["000001.SZ"]
    assert second.indicators_status is None
    assert daily.call_count == 1
    assert indicators.call_count == 1


def test成分快照接口要求登录并校验输入和省略未发布指标(monkeypatch):
    endpoint = "/api/v1/market-monitor/equity-snapshot"
    body = {"symbols": ["920001.BJ"], "trade_date": "2026-11-27"}
    with TestClient(create_app()) as client:
        assert client.post(endpoint, json=body).status_code == 401

    def read(request):
        assert request.trade_date == date(2026, 11, 27)
        assert request.symbols == ["920001.BJ"]
        return MarketEquitySnapshotRead(
            trade_date=request.trade_date, quotes_status="ok", indicators_status="permission",
            items={"920001.BJ": {"close": 10}},
        )

    monkeypatch.setattr(market_monitor, "read_equity_snapshot", read)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        assert client.post(endpoint, json={"symbols": ["600000"]}).status_code == 422
        response = client.post(endpoint, json=body)
    assert response.status_code == 200
    assert response.json()["items"] == {"920001.BJ": {"close": 10.0}}
    assert response.json()["indicators_status"] == "permission"
