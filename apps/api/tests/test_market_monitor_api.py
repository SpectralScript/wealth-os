from datetime import date, datetime, timedelta
from math import sin
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from wealth_quant.providers.instrument_search import SearchInstrument
from wealth_quant.providers.tushare.market_monitor import EquityMarketSession

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.v1 import market_monitor
from app.application.source_control_contracts import CatalogPrincipal
from app.infrastructure.wealth_quant import (
    market_board_index,
    market_instrument_search,
    market_theme_indices,
    recovery_monitor,
    strategy_history,
)
from app.infrastructure.wealth_quant import market_environment as market_environment_adapter
from app.infrastructure.wealth_quant import market_monitor as market_monitor_adapter
from app.infrastructure.wealth_quant.market_directory_cache import DailyDirectory
from app.main import create_app
from app.schemas.instrument_market_details import InstrumentMarketDetailRead
from app.schemas.market_activity import MarketActivityRead
from app.schemas.market_breadth import MarketBreadthHistoryRead, MarketBreadthRead
from app.schemas.market_direction import MarketDirectionRead
from app.schemas.market_environment import (
    MarketEnvironmentEvidenceRead,
    MarketEnvironmentRead,
    MarketEnvironmentStateRead,
)
from app.schemas.market_instrument_search import MarketInstrumentSearchRead
from app.schemas.market_monitor import MarketMonitorBar, MarketMonitorSeries
from app.schemas.market_risk import MarketRiskRead
from app.schemas.market_sentiment import MarketSentimentRead
from app.schemas.market_stock_board import MarketStockBoardRead
from app.schemas.market_structure import MarketStructureRead, SectorGroupRead
from app.schemas.strategy_observations import EarningsBoardRead, PeerBoardRead


@pytest.fixture
def board_source(monkeypatch):
    """在接口用例中固定板块范围，避免读取开发环境的来源登记表。"""
    source = SimpleNamespace(key="板块范围测试")
    monkeypatch.setattr(market_monitor, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(
        market_monitor, "beijing_only_boards", lambda selected, day=None: {"899050.BJ"}
    )


def test_market_series_requires_authentication():
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/market-monitor/environment/examples").status_code == 401
        assert client.get("/api/v1/market-monitor/environment/intraday").status_code == 401
        assert client.get("/api/v1/market-monitor/environment").status_code == 401
        assert client.get("/api/v1/market-monitor/risk").status_code == 401
        assert client.get("/api/v1/market-monitor/sentiment").status_code == 401
        assert client.get("/api/v1/market-monitor/stock-board").status_code == 401
        assert client.get("/api/v1/market-monitor/broad-indices").status_code == 401
        assert client.get("/api/v1/market-monitor/instruments/search?q=浦发").status_code == 401
        assert client.get("/api/v1/market-monitor/listing-boards/star").status_code == 401
        assert client.get("/api/v1/market-monitor/boards/listing/main/index").status_code == 401
        board_members = "/api/v1/market-monitor/boards/industry/801780.SI/constituents"
        assert client.get(board_members).status_code == 401
        assert client.get("/api/v1/market-monitor/structure").status_code == 401
        assert client.get("/api/v1/market-monitor/activity").status_code == 401
        assert client.get("/api/v1/market-monitor/breadth").status_code == 401
        assert client.get("/api/v1/market-monitor/breadth/history").status_code == 401
        assert client.get("/api/v1/market-monitor/direction").status_code == 401
        assert client.get("/api/v1/market-monitor/series/stock/600000.SH").status_code == 401
        assert (
            client.get("/api/v1/market-monitor/series/stock/600000.SH/observation").status_code
            == 401
        )
        assert (
            client.get("/api/v1/market-monitor/series/stock/600000.SH/history").status_code == 401
        )
        assert client.get("/api/v1/market-monitor/constituents/000300.SH").status_code == 401
        assert (
            client.get("/api/v1/market-monitor/details/stock/600000.SH/profile").status_code == 401
        )


def test_上市板块复用受管股票名录并先筛选再分页(monkeypatch):
    day = date(2026, 12, 2)
    rows = (
        SearchInstrument("stock", "688001.SH", "科创甲"),
        SearchInstrument("stock", "600000.SH", "主板甲"),
        SearchInstrument("stock", "688002.SH", "科创乙"),
    )
    monkeypatch.setattr(
        market_instrument_search,
        "_enabled_source",
        lambda: SimpleNamespace(source_id="tushare-listings", source_revision=2),
    )
    monkeypatch.setattr(market_instrument_search, "market_directory_day", lambda: day)
    monkeypatch.setattr(
        market_instrument_search, "_stock_search_section", lambda *_: DailyDirectory(day, rows)
    )
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        base = "/api/v1/market-monitor/listing-boards"
        result = client.get(f"{base}/star", params={"q": "科创", "offset": 1, "limit": 1}).json()
        assert result["status"] == "ok" and result["catalog_date"] == day.isoformat()
        assert result["total"] == 2
        assert (result["source"], result["source_id"], result["source_revision"]) == (
            "TuShare",
            "tushare-listings",
            2,
        )
        assert [(row["symbol"], row["listing_board"]) for row in result["items"]] == [
            ("688002.SH", "star")
        ]
        assert client.get(f"{base}/other").status_code == 422
        assert result["board_index"] == {
            "kind": "published",
            "symbol": "000681.SH",
            "name": "科创价格指数",
            "relationship": "represents_board",
        }
        assert client.get(f"{base}/main").json()["board_index"]["kind"] == "calculated"
        monkeypatch.setattr(market_instrument_search, "_enabled_source", lambda: None)
        assert client.get(f"{base}/star").json()["status"] == "unconfigured"


def test_宽基列表覆盖主要指数且与市场环境清单独立(monkeypatch):
    cache = {}
    monkeypatch.setattr(market_monitor_adapter, "_enabled_source", lambda: None)
    monkeypatch.setattr(market_monitor_adapter, "standard_data_admission", lambda *_: None)
    monkeypatch.setattr(market_monitor_adapter, "_cache", lambda: None)
    monkeypatch.setattr(
        market_monitor_adapter,
        "Lock",
        lambda *args, **kwargs: SimpleNamespace(
            acquire=lambda: True,
            release=lambda: None,
        ),
    )
    monkeypatch.setattr(
        market_monitor_adapter,
        "_read_cache",
        lambda key, schema: schema.validate_json(cache[key]) if key in cache else None,
    )
    monkeypatch.setattr(
        market_monitor_adapter,
        "_write_cache",
        lambda key, value, ttl: cache.update({key: value}),
    )
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer",
        frozenset({"viewer"}),
    )
    with TestClient(app) as client:
        root = "/api/v1/market-monitor"
        overview = client.get(root)
        broad = client.get(f"{root}/broad-indices")
        assert overview.status_code == broad.status_code == 200
        items = broad.json()["items"]
        symbols = {item["symbol"] for item in items}
        assert len(symbols) == len(items)
        assert {item["group"] for item in items} == {"market", "size", "exchange"}
        assert {
            "000001.SH",
            "399106.SZ",
            "000985.CSI",
            "399317.SZ",
            "881001.WI",
            "000300.SH",
            "000905.SH",
            "000906.SH",
            "000852.SH",
            "932000.CSI",
            "930050.CSI",
            "000903.SH",
            "000510.SH",
            "399303.SZ",
            "000016.SH",
            "000010.SH",
            "000009.SH",
            "950580.CSI",
            "399330.SZ",
            "000680.SH",
            "000688.SH",
            "000698.SH",
            "000699.SH",
            "399006.SZ",
            "399673.SZ",
            "399019.SZ",
            "399012.SZ",
            "399020.SZ",
        } <= symbols
        assert "000922.CSI" not in symbols
        assert "899050.BJ" not in symbols
        assert "000922.CSI" in {item["symbol"] for item in overview.json()["items"]}
        assert all(item["status"] == "unconfigured" for item in items)
        assert len(cache) == 2


def test_自编指数仅聚合板块成分并按权重方法分别计算():
    days = tuple(date(2026, 11, value) for value in (23, 24, 25, 26, 27, 30))
    first, second, outside = "600000.SH", "600001.SH", "600002.SH"
    returns = {first: 0.10, second: -0.10, outside: 0.90}
    closes = {first: 11.0, second: 27.0, outside: 100.0}
    sessions = {days[i]: EquityMarketSession(days[i], returns, 0, closes=closes) for i in (1, 3, 4)}
    members = frozenset({first, second})
    equal = market_board_index.project_board_index(days, sessions, members, days[-1], "equal")
    price = market_board_index.project_board_index(days, sessions, members, days[-1], "price")
    assert equal.status == price.status == "incomplete"
    assert equal.base_date == price.base_date == days[2]
    assert [point.trade_date for point in price.rows] == [days[3], days[4]]
    assert [point.close for point in equal.rows] == [1000.0, 1000.0]
    assert [point.close for point in price.rows] == pytest.approx([950, 902.5])
    assert price.member_count == price.valid_members == 2


def test策略观察缺少行情仍返回来源状态(monkeypatch):
    monkeypatch.setattr(market_monitor_adapter, "_enabled_source", lambda: None)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        root = "/api/v1/market-monitor/series"
        response = client.get(f"{root}/fund/510300.SH/observation")
        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "unconfigured"
        assert result["observation"] is None
        assert result["benchmark_symbol"] == "000300.SH"
        assert client.get(f"{root}/fund/881001.WI/observation").status_code == 422


def test看板专项数据由行情接口独立读取且保留权限缺项(monkeypatch):
    def earnings(symbol):
        assert symbol == "600000.SH"
        return EarningsBoardRead(
            quarterly_status="ok", annual_status="ok", forecast_status="permission"
        )

    monkeypatch.setattr(market_monitor, "read_earnings_board", earnings)
    monkeypatch.setattr(
        market_monitor,
        "read_peer_board",
        lambda symbol, trade_date: PeerBoardRead(
            status="empty",
            trade_date=trade_date,
        ),
    )
    app = create_app()
    base = "/api/v1/market-monitor/strategy-observations/600000.SH"
    with TestClient(app) as client:
        assert client.get(f"{base}/earnings").status_code == 401
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:market-viewer", frozenset({"viewer"})
        )
        response = client.get(f"{base}/earnings")
        peers = client.get(f"{base}/peers", params={"trade_date": "2025-06-03"})
        assert client.get(f"{base}/events", params={"trade_date": "2999-05-01"}).status_code == 422
    assert response.status_code == peers.status_code == 200
    assert response.json()["earnings"]["forecast_status"] == "permission"
    assert peers.json()["peers"]["trade_date"] == "2025-06-03"


def test看板指标历史按日期连续分页并与后续行情隔离(monkeypatch, board_source):
    cutoff = date(2026, 6, 30)
    monkeypatch.setattr(market_theme_indices, "_enabled_source", lambda: None)
    monkeypatch.setattr(strategy_history, "market_data_cutoff", lambda: cutoff)
    monkeypatch.setattr(
        strategy_history, "_enabled_source", lambda: SimpleNamespace(key="历史验收")
    )
    monkeypatch.setattr(
        strategy_history, "cached_projection", lambda _, inputs, schema, load, **kwargs: load()
    )

    def bars(symbol, kind, start, end, _):
        rows = []
        for i in range((end - start).days + 1):
            day = start + timedelta(days=i)
            value = 10 + (day - date(2020, 1, 1)).days / 100
            rows.append(
                MarketMonitorBar(
                    trade_date=day,
                    open=value,
                    high=value + 0.1,
                    low=value - 0.1,
                    close=value,
                    previous_close=value - 0.01,
                    volume=1000,
                    amount=10000,
                )
            )
        return MarketMonitorSeries(
            symbol=symbol, kind=kind, source="TuShare", status="ok", rows=rows
        )

    monkeypatch.setattr(strategy_history, "_market_series", bars)
    app = create_app()
    path = "/api/v1/market-monitor/strategy-history"
    with TestClient(app) as client:
        assert client.get(f"{path}/price/600000.SH").status_code == 401
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:market-viewer", frozenset({"viewer"})
        )
        first = client.get(f"{path}/price/600000.SH").json()
        second = client.get(
            f"{path}/price/600000.SH", params={"before": first["next_before"]}
        ).json()
        assert client.get(f"{path}/theme/600000.SH").status_code == 422
        assert client.get(f"{path}/residual/600000.SH").status_code == 422
        index = client.get(f"{path}/price/000985.CSI", params={"kind": "index"})
        assert index.status_code == 200
        index_values = index.json()["points"][-1]["values"]
        assert index_values["ma250"] is not None
        assert index_values["efficiency60"] == 1.0
        assert index_values["open"] == index_values["close"]
        assert client.get(f"{path}/price/NOTANINDEX", params={"kind": "index"}).status_code == 422
    assert first["scope"] == "price"
    assert first["points"][-1]["date"] == cutoff.isoformat()
    assert second["points"][-1]["date"] < first["points"][0]["date"]
    point = first["points"][-1]["values"]
    assert point["high20"] < point["high"]
    assert point["atr20"] > 0 and point["volume"] == 1000
    assert point["macdDif"] > 0 and point["macdDea"] > 0
    assert point["macdHistogram"] == pytest.approx(point["macdDif"] - point["macdDea"])
    assert abs(point["relative20"]) < 1e-12


def test超跌修复历史翻页和阶段快照遵循各自的截止日(monkeypatch):
    cutoff = date(2026, 11, 27)
    symbol = "801080.SI"
    data_start = date(2021, 1, 1)
    source = SimpleNamespace(key="修复历史验收")

    def calendar(_source, start, end):
        return tuple(
            day
            for offset in range((end - start).days + 1)
            if (day := start + timedelta(days=offset)).weekday() < 5
        )

    def series(code, kind, start, end, selected):
        assert selected is source and kind == "index"
        rows = []
        for day in calendar(selected, max(start, data_start), end):
            offset = (day - data_start).days
            close = 100 + offset / 20 + sin(offset / 6)
            if code == symbol:
                close += 2 * sin(offset / 11)
            rows.append(
                SimpleNamespace(
                    trade_date=day,
                    close=close,
                    open=close,
                    high=close + 1,
                    low=close - 1,
                    amount=100_000_000,
                )
            )
        return SimpleNamespace(rows=rows)

    monkeypatch.setattr(strategy_history, "market_data_cutoff", lambda: cutoff)
    monkeypatch.setattr(strategy_history, "_enabled_source", lambda: source)
    monkeypatch.setattr(recovery_monitor, "market_data_cutoff", lambda: cutoff)
    monkeypatch.setattr(recovery_monitor, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(recovery_monitor, "read_market_calendar", calendar)
    monkeypatch.setattr(recovery_monitor, "_market_series", series)
    monkeypatch.setattr(recovery_monitor, "shenwan_catalog", lambda *args: {symbol: "电子"})
    monkeypatch.setattr(recovery_monitor, "read_cached_equity_sessions", lambda *args: {})
    monkeypatch.setattr(recovery_monitor, "_memberships", lambda *args: ({}, None))
    monkeypatch.setattr(
        recovery_monitor,
        "read_market_risk_for_source",
        lambda *args: (SimpleNamespace(rows=[]), None),
    )
    monkeypatch.setattr(
        recovery_monitor,
        "read_market_environment",
        lambda: (SimpleNamespace(trade_date=None), None),
    )
    monkeypatch.setattr(
        recovery_monitor, "cached_projection", lambda _, inputs, schema, load, **kwargs: load()
    )
    app = create_app()
    path = "/api/v1/market-monitor/strategy-history/recovery"
    monitor_path = f"/api/v1/market-monitor/recovery-monitor/{symbol}"
    with TestClient(app) as client:
        assert client.get(f"{path}/{symbol}").status_code == 401
        assert client.get(monitor_path, params={"as_of": "2026-11-08"}).status_code == 401
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:market-viewer", frozenset({"viewer"})
        )
        latest = client.get(f"{path}/{symbol}").json()
        older = client.get(f"{path}/{symbol}", params={"before": latest["next_before"]}).json()
        assert client.get(f"{path}/600377.SH").status_code == 422
        assert client.get(f"{path}/000300.SH").status_code == 200
        first = client.get(f"{path}/{symbol}", params={"before": "2021-01-06"}).json()
        latest_monitor = client.get(monitor_path).json()
        historical = client.get(monitor_path, params={"as_of": "2026-11-08"}).json()
        assert client.get(monitor_path, params={"as_of": "1899-12-31"}).status_code == 422
        assert client.get(monitor_path, params={"as_of": "2999-01-01"}).status_code == 422

    assert latest["points"][-1]["date"] == cutoff.isoformat()
    assert older["points"][-1]["date"] < latest["points"][0]["date"]
    for page in (latest, older):
        assert len(page["points"]) > 60
        for point in page["points"]:
            assert point["recovery_phase"] in {"none", "PH0", "PH1", "PH2", "PH3", "FAIL", "END"}
            assert point["values"]["close"] is not None
            assert point["values"]["drawdownRank"] is not None
            assert point["values"]["residualRank"] is not None
            assert point["values"]["breadth"] is None
    assert first["next_before"] is None
    assert latest_monitor["result"]["latest"]["day"] == cutoff.isoformat()
    latest_observation = latest_monitor["result"]["latest"]
    evidence = latest_observation["diagnostics"]["confirmation"]
    assert evidence["breadth_threshold"] == 0.10
    assert evidence["minimum_space_ratio"] == 1.5
    assert evidence["breakout_gap"] == pytest.approx(
        latest_observation["close"] - latest_observation["previous_high5"]
    )
    assert latest["points"][-1]["values"]["breakoutGap"] == evidence["breakout_gap"]
    assert historical["target_date"] == historical["result"]["latest"]["day"] == "2026-11-06"
    assert historical["result"]["observations"][-1]["day"] == historical["target_date"]
    assert all(
        point["day"] <= historical["target_date"]
        for episode in historical["result"]["episodes"]
        for point in episode["timeline"]
    )


def test阶段历史在翻页起点延续阶段并只标记当日终止():
    start = date(2026, 11, 9)
    result = SimpleNamespace(
        episodes=[
            SimpleNamespace(
                timeline=[
                    SimpleNamespace(day=start - timedelta(days=4), phase="PH0"),
                    SimpleNamespace(day=start + timedelta(days=1), phase="PH1"),
                    SimpleNamespace(day=start + timedelta(days=2), phase="PH0"),
                    SimpleNamespace(day=start + timedelta(days=3), phase="END"),
                ]
            )
        ]
    )
    rows = [
        SimpleNamespace(
            day=start + timedelta(days=i),
            close=100.0,
            low=None,
            breadth20=None,
            breadth_change5=None,
            new_low20=None,
            previous_high5=None,
            limit_down_ratio=None,
            diagnostics=None,
            gates={"drawdown": None if i == 5 else False},
        )
        for i in range(6)
    ]
    points = recovery_monitor._history_points(result, rows)
    assert [point.recovery_phase for point in points] == [
        "PH0",
        "PH1",
        "PH0",
        "END",
        "none",
        "unknown",
    ]


def test标的搜索限定类型并保留部分名录状态(monkeypatch):
    def search(keyword, scope):
        assert (keyword, scope) == ("浦发银杭", "stock")
        return MarketInstrumentSearchRead(
            status="partial",
            items=[
                {"kind": "stock", "symbol": "600000.SH", "name": "浦发银行"},
            ],
        )

    monkeypatch.setattr(market_monitor, "search_market_instruments", search)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        path = "/api/v1/market-monitor/instruments/search"
        response = client.get(path, params={"q": "浦发银杭", "scope": "stock"})
        assert client.get(path, params={"q": "浦发", "scope": "unsupported"}).status_code == 422
    assert response.status_code == 200
    assert response.json()["status"] == "partial"
    assert response.json()["items"][0]["symbol"] == "600000.SH"


def test教育实例接口独立读取固定案例并保留未知状态(monkeypatch):
    def forbidden():
        raise AssertionError("案例不应读取收盘快照")

    monkeypatch.setattr(market_monitor, "read_market_environment", forbidden)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/environment/examples")

    assert response.status_code == 200
    cases = response.json()
    assert [case["id"] for case in cases] == [
        "defensive_divergence",
        "technology_rebound",
        "communication_leadership",
    ]
    assert [case["hypothesis"] for case in cases] == [None, "M4", "M2"]
    assert all(case["market"] == "M0" for case in cases)
    assert all("opportunities" not in case and "focus" not in case for case in cases)
    assert "/api/v1/market-monitor/environment/simulation" not in app.openapi()["paths"]


def test市场环境分类从快照返回并在后台更新(monkeypatch):
    calls = []
    monkeypatch.setattr(
        market_monitor,
        "read_market_environment",
        lambda: (MarketEnvironmentRead(status="loading"), True),
    )
    monkeypatch.setattr(
        market_monitor, "refresh_market_environment", lambda: calls.append("refresh")
    )
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/environment")
    assert response.status_code == 200
    assert response.json() == {
        "status": "loading",
        "trade_date": None,
        "model_version": None,
        "engine_version": None,
        "state": None,
    }
    assert calls == ["refresh"]


def test量价背景只返回所选交易日之前的已收盘快照(monkeypatch):
    before = date(2026, 12, 1)
    source = SimpleNamespace(key="test")
    monkeypatch.setattr(market_environment_adapter, "_enabled_source", lambda: source)
    monkeypatch.setattr(market_environment_adapter, "market_data_cutoff", lambda: before)
    state = MarketEnvironmentStateRead.model_construct(
        market="M4",
        risk="normal",
        evidence=MarketEnvironmentEvidenceRead.model_construct(breadth20=0.62),
    )

    def cached(keys, schema):
        assert len(keys) == 7 and not any(key.endswith(str(before)) for key in keys)
        return {
            "same_day": MarketEnvironmentRead(status="ok", trade_date=before, state=state),
            "previous": MarketEnvironmentRead(
                status="ok",
                trade_date=before - timedelta(days=1),
                state=state,
            ),
        }

    monkeypatch.setattr(market_environment_adapter, "read_cache_batch", cached)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/market-monitor/volume-price-market-background", params={"before": str(before)}
        )
        rules = client.get("/api/v1/market-monitor/volume-price-context-rules").json()
    assert response.status_code == 200
    assert response.json() == {
        "trade_date": "2026-11-30",
        "market": "M4",
        "risk": "normal",
        "breadth20": 0.62,
    }
    assert {rule["label"] for rule in rules["combinations"]} == {
        "量增价涨",
        "量增价跌",
        "量增价平",
        "量缩价涨",
        "量缩价跌",
        "量缩价平",
    }


def test个股日线阶段规则经行情权限读取():
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/price-phase-rules")
    assert response.status_code == 200
    rules = {item["code"]: item for item in response.json()}
    assert set(rules) == {"base", "shakeout", "advance", "distribution"}
    assert "连续两根" in rules["base"]["confirmation"]
    assert "MA5＞MA10＞MA20＞MA60" in rules["advance"]["setup"]


def test市场风险异步刷新并单独返回快照(monkeypatch):
    calls = []
    monkeypatch.setattr(
        market_monitor,
        "read_market_risk",
        lambda: (MarketRiskRead(status="loading", rows=[]), True),
    )
    monkeypatch.setattr(market_monitor, "refresh_market_risk", lambda: calls.append("refresh"))
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/risk")
    assert response.status_code == 200
    assert response.json() == {
        "status": "loading",
        "target_date": None,
        "benchmark_symbol": "000985.CSI",
        "rules": None,
        "rows": [],
    }
    assert calls == ["refresh"]


def test市场情绪从快照读取并在后台补齐(monkeypatch):
    calls = []
    monkeypatch.setattr(
        market_monitor,
        "read_market_sentiment",
        lambda: (MarketSentimentRead(status="loading", trading_days=[], rows=[]), True),
    )
    monkeypatch.setattr(market_monitor, "refresh_market_sentiment", lambda: calls.append("refresh"))
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/sentiment")
    assert response.status_code == 200
    assert response.json()["rows"] == []
    assert calls == ["refresh"]


def test个股榜单接收指定交易日并限制分区参数(monkeypatch):
    day = date(2026, 11, 27)
    calls = []

    def read_board(section, requested):
        calls.append((section, requested))
        return MarketStockBoardRead(status="pending", trading_days=[day], trade_date=day)

    monkeypatch.setattr(market_monitor, "read_market_stock_board", read_board)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        path = "/api/v1/market-monitor/stock-board"
        response = client.get(path, params={"section": "disclosures", "trade_date": day})
        assert client.get(path, params={"section": "unknown"}).status_code == 422
    assert response.status_code == 200
    assert response.json()["status"] == "pending"
    assert response.json()["trading_days"] == [day.isoformat()]
    assert calls == [("disclosures", day)]


def test市场活跃度从快照返回并后台更新(monkeypatch):
    calls = []
    monkeypatch.setattr(
        market_monitor,
        "read_market_activity",
        lambda: (
            MarketActivityRead(
                status="loading", industry_status="loading", trading_days=[], rows=[]
            ),
            True,
        ),
    )
    monkeypatch.setattr(market_monitor, "refresh_market_activity", lambda: calls.append("refresh"))
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/activity")
    assert response.status_code == 200
    assert response.json()["industry_status"] == "loading"
    assert calls == ["refresh"]


def test板块结构保留独立排名分组并后台更新(monkeypatch, board_source):
    calls = []
    monkeypatch.setattr(
        market_monitor,
        "read_market_structure",
        lambda: (
            MarketStructureRead(
                status="loading",
                reference_returns={},
                rank_dates=[],
                industries=SectorGroupRead(top_k=5, rows=[]),
                themes=SectorGroupRead(top_k=2, rows=[]),
                styles=[],
            ),
            True,
        ),
    )
    monkeypatch.setattr(market_monitor, "refresh_market_structure", lambda: calls.append("refresh"))
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/structure")
    assert response.status_code == 200
    assert response.json()["industries"]["top_k"] == 5
    assert response.json()["themes"]["top_k"] == 2
    assert calls == ["refresh"]


def test市场广度返回已有状态并在后台补历史(monkeypatch):
    calls = []
    monkeypatch.setattr(
        market_monitor,
        "read_market_breadth",
        lambda: (MarketBreadthRead(status="loading", rows=[]), True),
    )
    monkeypatch.setattr(market_monitor, "refresh_market_breadth", lambda: calls.append("refresh"))
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/breadth")
    assert response.status_code == 200
    assert response.json()["status"] == "loading" and response.json()["rows"] == []
    assert calls == ["refresh"]


def test市场趋势支持异步刷新和空快照(monkeypatch):
    calls = []
    monkeypatch.setattr(
        market_monitor,
        "read_market_direction",
        lambda: (MarketDirectionRead(status="loading", rows=[], comparisons=[]), True),
    )
    monkeypatch.setattr(market_monitor, "refresh_market_direction", lambda: calls.append("refresh"))
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/direction")
    assert response.status_code == 200
    assert response.json()["comparisons"] == []
    assert calls == ["refresh"]


def test市场广度历史限定对照基准并保留空数据(monkeypatch):
    monkeypatch.setattr(
        market_monitor,
        "read_market_breadth_history",
        lambda symbol: (
            MarketBreadthHistoryRead(
                status="loading",
                target_date=None,
                benchmark_symbol=symbol,
                trading_days=[],
                rows=[],
                benchmark=[],
            ),
            False,
        ),
    )
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        url = "/api/v1/market-monitor/breadth/history"
        assert client.get(url, params={"symbol": "bad"}).status_code == 422
        response = client.get(url, params={"symbol": "000300.SH"})
    assert response.status_code == 200
    assert response.json()["benchmark_symbol"] == "000300.SH"
    assert response.json()["trading_days"] == []


def test_market_series_passes_a_bounded_range_to_the_provider(monkeypatch):
    def fake_series(symbol, kind, days):
        assert (symbol, kind, days) == ("510300.SH", "fund", 30)
        return MarketMonitorSeries(
            symbol=symbol, kind=kind, source="TuShare", status="empty", rows=[]
        )

    monkeypatch.setattr(market_monitor, "market_series", fake_series)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/series/fund/510300.SH?days=30")
        assert response.status_code == 200
        assert response.json()["status"] == "empty"
        assert (
            client.get("/api/v1/market-monitor/series/fund/510300.SH?days=366").status_code == 422
        )
        assert (
            client.get("/api/v1/market-monitor/series/stock/881001.WI?days=30").status_code == 422
        )


def test日线历史按排他游标请求且相邻页不重叠(monkeypatch):
    today = date(2026, 11, 28)
    requests = []

    def chart(
        symbol,
        kind,
        start,
        end,
        trend,
        *,
        include_analytics,
        period,
        adjustment,
        adjustment_anchor,
        live_day=False,
    ):
        assert adjustment == "raw" and adjustment_anchor is None and not live_day
        requests.append((symbol, kind, start, end, include_analytics))
        return MarketMonitorSeries(
            symbol=symbol,
            kind=kind,
            source="TuShare",
            status="ok",
            rows=[
                {
                    "trade_date": day,
                    "open": 11,
                    "high": 12,
                    "low": 11,
                    "close": 12,
                    "previous_close": 11,
                    "volume": 100,
                }
                for day in (start, end)
            ],
        )

    monkeypatch.setattr(
        market_monitor_adapter, "now_china", lambda: datetime.combine(today, datetime.min.time())
    )
    monkeypatch.setattr(market_monitor_adapter, "_chart_series", chart)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        path = "/api/v1/market-monitor/series/fund/510300.SH/history"
        assert client.get(path, params={"before": "错误日期"}).status_code == 422
        recent = client.get(path)
        assert recent.status_code == 200
        cursor = recent.json()["next_before"]
        assert cursor == (today - timedelta(days=183)).isoformat()
        older = client.get(path, params={"before": cursor})
        assert older.status_code == 200
        assert older.json()["rows"][-1]["trade_date"] < recent.json()["rows"][0]["trade_date"]
        assert client.get(path, params={"before": "1990-01-01"}).json()["next_before"] is None
    assert len(requests) == 2
    assert requests[0][:2] == requests[1][:2] == ("510300.SH", "fund")
    assert requests[1][3] == requests[0][2] - timedelta(days=1)
    assert requests[0][4] is True and requests[1][4] is False


def test季度历史对齐自然季度并按聚合后的收盘序列计算均线(monkeypatch):
    from app.schemas.market_trend import MarketTrendParameters

    today = date(2026, 5, 10)
    monkeypatch.setattr(
        market_monitor_adapter, "now_china", lambda: datetime.combine(today, datetime.min.time())
    )
    monkeypatch.setattr(market_monitor_adapter, "_enabled_source", lambda: None)

    def daily(symbol, kind, start, end, source):
        prices = [
            (date(2025, 6, 30), 8),
            (date(2025, 9, 30), 9),
            (date(2025, 12, 31), 10),
            (date(2026, 1, 5), 12),
            (date(2026, 3, 31), 14),
            (date(2026, 5, 8), 20),
        ]
        return MarketMonitorSeries(
            symbol=symbol,
            kind=kind,
            source="TuShare",
            status="ok",
            rows=[
                {
                    "trade_date": day,
                    "open": close - 1,
                    "high": close + 1,
                    "low": close - 2,
                    "close": close,
                    "previous_close": close - 1,
                    "volume": 100,
                    "amount": 1000,
                }
                for day, close in prices
                if start <= day <= end
            ],
        )

    monkeypatch.setattr(market_monitor_adapter, "_market_series", daily)
    trend = MarketTrendParameters((2, 3, 5), (2, 3, 5), (2, 3), 0.005, 0.0002)
    latest = market_monitor_adapter.market_history_page(
        "000300.SH", "index", None, trend=trend, period="quarter"
    )
    assert latest.next_before == date(2016, 7, 1)
    previous_quarter, current = latest.rows[-2:]
    assert (
        previous_quarter.trade_date,
        previous_quarter.open,
        previous_quarter.close,
        previous_quarter.volume,
    ) == (date(2026, 3, 31), 11, 14, 200)
    assert current.trend and current.trend.moving_averages[2] == 17
    assert current.turnover_averages is not None
    assert current.turnover_averages.volume == {5: 120, 10: None, 20: None}
    assert current.turnover_averages.amount == {5: 1200, 10: None, 20: None}


def test行情首根跨页沿用此前的形态上下文并返回量化规则(monkeypatch):
    today = date(2026, 11, 27)
    first_visible = today - timedelta(days=183)
    monkeypatch.setattr(
        market_monitor_adapter, "now_china", lambda: datetime.combine(today, datetime.min.time())
    )
    monkeypatch.setattr(market_monitor_adapter, "_enabled_source", lambda: None)
    prices = [(99, 102, 98, 101), (101, 104, 100, 103), (103, 106, 102, 105), (107, 114, 104, 105)]
    rows = [
        MarketMonitorBar(
            trade_date=first_visible + timedelta(days=index - 3),
            open=opening,
            high=high,
            low=low,
            close=close,
            previous_close=None,
            volume=100,
        )
        for index, (opening, high, low, close) in enumerate(prices)
    ]

    def daily(symbol, kind, start, end, source):
        return MarketMonitorSeries(
            symbol=symbol,
            kind=kind,
            source="TuShare",
            status="ok",
            rows=[row for row in rows if start <= row.trade_date <= end],
        )

    monkeypatch.setattr(market_monitor_adapter, "_market_series", daily)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        rules = client.get("/api/v1/market-monitor/candle-pattern-rules")
        assert rules.status_code == 200
        assert all(rule["description"] and rule["rule"] for rule in rules.json())
        first_bearish = next(rule for rule in rules.json() if rule["code"] == "first_bearish")
        assert "3 根" in first_bearish["rule"]
        page = client.get("/api/v1/market-monitor/series/stock/600000.SH/history")
        assert page.status_code == 200
        [visible] = page.json()["rows"]
        assert visible["trade_date"] == first_visible.isoformat()
        codes = {item["code"] for item in visible["candle_patterns"]}
        assert {"bearish", "long_upper_shadow", "shooting_star", "first_bearish"} <= codes


@pytest.mark.parametrize(("closing", "confirmed"), [(103, True), (115, False)])
def test后续K线收盘后回标或撤下跨页的流星线(monkeypatch, closing, confirmed):
    shape_day = date(2026, 11, 25)
    next_day = shape_day + timedelta(days=1)
    now = datetime.combine(shape_day, datetime.min.time()).replace(hour=18)
    monkeypatch.setattr(market_monitor_adapter, "now_china", lambda: now)
    monkeypatch.setattr(market_monitor_adapter, "_enabled_source", lambda: None)
    prices = [
        (99, 102, 98, 101),
        (101, 104, 100, 103),
        (103, 106, 102, 105),
        (107, 114, 104, 105),
        (105, max(115, closing), min(102, closing), closing),
    ]
    rows = [
        MarketMonitorBar(
            trade_date=shape_day + timedelta(days=index - 3),
            open=opening,
            high=high,
            low=low,
            close=close,
            previous_close=None,
            volume=100,
        )
        for index, (opening, high, low, close) in enumerate(prices)
    ]

    def daily(symbol, kind, start, end, source):
        return MarketMonitorSeries(
            symbol=symbol,
            kind=kind,
            source="TuShare",
            status="ok",
            rows=[row for row in rows if start <= row.trade_date <= min(end, now.date())],
        )

    monkeypatch.setattr(market_monitor_adapter, "_market_series", daily)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    base = "/api/v1/market-monitor"
    with TestClient(app) as client:
        rules = client.get(f"{base}/candle-pattern-rules").raise_for_status().json()
        rule = next(rule for rule in rules if rule["code"] == "shooting_star")
        assert "3 根已收盘 K 线" in rule["confirmation_rule"]
        path = f"{base}/series/stock/600000.SH/history"
        params = {"before": next_day.isoformat()}
        initial = client.get(path, params=params).raise_for_status().json()
        now = datetime.combine(next_day, datetime.min.time()).replace(hour=14)
        intraday = client.get(path, params=params).raise_for_status().json()
        now = now.replace(hour=18)
        refreshed = client.get(path, params=params).raise_for_status().json()

    for page in (initial, intraday, refreshed):
        assert page["rows"][-1]["trade_date"] == shape_day.isoformat()
        assert page["next_before"] == initial["next_before"]
        tags = {tag["code"]: tag for tag in page["rows"][-1]["candle_patterns"]}
        assert tags["long_upper_shadow"]["confirmed_on"] == shape_day.isoformat()
        if page is refreshed and not confirmed:
            assert "shooting_star" not in tags
        else:
            mark = tags["shooting_star"]
            expected = (
                ("confirmed", next_day.isoformat()) if page is refreshed else ("observing", None)
            )
            assert (mark["status"], mark["confirmed_on"]) == expected


def test后续行情确认跨页回调并刷新原有标签(monkeypatch):
    first = date(2026, 9, 1)
    closes = [*range(100, 113), 111, 110, 108.5, 109, 110, 112]
    days = [first + timedelta(days=index) for index in range(len(closes))]
    now = datetime.combine(days[15], datetime.min.time()).replace(hour=18)
    monkeypatch.setattr(market_monitor_adapter, "now_china", lambda: now)
    monkeypatch.setattr(market_monitor_adapter, "_enabled_source", lambda: None)

    def daily(symbol, kind, start, end, source):
        return MarketMonitorSeries(
            symbol=symbol,
            kind=kind,
            source="TuShare",
            status="ok",
            rows=[
                MarketMonitorBar(
                    trade_date=day,
                    open=close,
                    high=close,
                    low=close,
                    close=close,
                    previous_close=None,
                    volume=None,
                )
                for day, close in zip(days, closes, strict=True)
                if start <= day <= min(end, now.date())
            ],
        )

    monkeypatch.setattr(market_monitor_adapter, "_market_series", daily)
    app = create_app()
    rules_url = "/api/v1/market-monitor/trend-stage-rules"
    page_url = "/api/v1/market-monitor/series/stock/600000.SH/history"
    with TestClient(app) as client:
        assert client.get(rules_url).status_code == 401
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:market-viewer", frozenset({"viewer"})
        )
        catalog = client.get(rules_url).raise_for_status().json()
        categories = {rule["label"]: rule["category"] for rule in catalog}
        assert len(categories) == len(catalog) == 39
        assert {
            "主升浪",
            "主跌浪",
            "回调",
            "反弹",
            "反转",
            "下跌中继",
            "二波",
            "阴跌",
        } <= categories.keys()
        assert categories["上升趋势"] == "trend"
        assert categories["对称三角形"] == "consolidation"
        assert categories["假突破"] == "breakout"
        assert categories["头肩底"] == "reversal"
        scopes = {rule["label"]: rule["scope"] for rule in catalog}
        assert scopes["上升趋势"] == "standard"
        assert scopes["主升浪"] == "extended"
        assert scopes["二波"] == "extended"
        assert all(rule["description"] and rule["rule"] for rule in catalog)
        params = {"before": days[16].isoformat()}
        before = client.get(page_url, params=params).raise_for_status().json()
        now = datetime.combine(days[-1], datetime.min.time()).replace(hour=14)
        intraday = client.get(page_url, params=params).raise_for_status().json()
        now = now.replace(hour=18)
        refreshed = client.get(page_url, params=params).raise_for_status().json()

    for page in (before, intraday, refreshed):
        assert page["rows"][-1]["trade_date"] == days[15].isoformat()
        assert page["next_before"] == before["next_before"]
    for page, status, confirmed in (
        (before, "observing", None),
        (intraday, "observing", None),
        (refreshed, "confirmed", days[-1].isoformat()),
    ):
        tags = page["rows"][-3]["trend_stages"]
        mark = next(mark for mark in tags if mark["code"] == "pullback")
        assert (mark["status"], mark["started_on"], mark["confirmed_on"]) == (
            status,
            days[13].isoformat(),
            confirmed,
        )


def test均线金叉按所选周期用后续收盘回标历史页(monkeypatch):
    first = date(2026, 11, 16)
    prices = [10, 10, 10, 9, 9, 12, 12]
    days = [first + timedelta(days=index) for index in range(len(prices))]
    now = datetime.combine(days[-2], datetime.min.time()).replace(hour=18)
    monkeypatch.setattr(market_monitor_adapter, "now_china", lambda: now)
    monkeypatch.setattr(market_monitor_adapter, "_enabled_source", lambda: None)

    def daily(symbol, kind, start, end, source):
        return MarketMonitorSeries(
            symbol=symbol,
            kind=kind,
            source="TuShare",
            status="ok",
            rows=[
                MarketMonitorBar(
                    trade_date=day,
                    open=close,
                    high=close,
                    low=close,
                    close=close,
                    previous_close=None,
                    volume=None,
                )
                for day, close in zip(days, prices, strict=True)
                if start <= day <= min(end, now.date())
            ],
        )

    monkeypatch.setattr(market_monitor_adapter, "_market_series", daily)
    app = create_app()
    url = "/api/v1/market-monitor/moving-average-pattern-rules"
    path = "/api/v1/market-monitor/series/stock/600000.SH/history"
    params = {
        "before": days[-1].isoformat(),
        "trend_ma": "2,3,5,4",
        "trend_slopes": "2,3,5",
        "trend_acc": "2,3",
    }
    with TestClient(app) as client:
        assert client.get(url).status_code == 401
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:market-viewer", frozenset({"viewer"})
        )
        catalog = client.get(url).raise_for_status().json()
        assert len({rule["code"] for rule in catalog}) == 18
        assert next(rule for rule in catalog if rule["code"] == "golden_cross")["confirmation_rule"]
        observing = client.get(path, params=params).raise_for_status().json()
        now = datetime.combine(days[-1], datetime.min.time()).replace(hour=14)
        intraday = client.get(path, params=params).raise_for_status().json()
        now = now.replace(hour=18)
        confirmed = client.get(path, params=params).raise_for_status().json()

    for result, status, day in (
        (observing, "observing", None),
        (intraday, "observing", None),
        (confirmed, "confirmed", days[-1].isoformat()),
    ):
        last = result["rows"][-1]
        assert last["trade_date"] == days[-2].isoformat()
        assert last["trend"]["moving_averages"]["2"] == pytest.approx(10.5)
        tag = next(
            item
            for item in last["trend"]["ma_patterns"]
            if item["code"] == "golden_cross" and item["windows"] == [2, 3]
        )
        assert (tag["status"], tag["confirmed_on"]) == (status, day)


def test复权历史共用基准并在周期合成前调整价格(monkeypatch, board_source):
    from app.infrastructure.wealth_quant import market_chart_adjustment

    initial, older, before, after = (
        date(2026, 1, 5),
        date(2026, 5, 20),
        date(2026, 11, 26),
        date(2026, 11, 27),
    )
    prices = {initial: 100, older: 101, before: 104, after: 52}
    factors = dict.fromkeys(prices, 1.0)
    factors[after] = 2.0
    monkeypatch.setattr(
        market_monitor_adapter,
        "now_china",
        lambda: datetime.combine(after, datetime.min.time()),
    )
    monkeypatch.setattr(market_monitor_adapter, "_enabled_source", object)
    monkeypatch.setattr(market_monitor_adapter, "market_listing_date", lambda *_: initial)
    monkeypatch.setattr(
        market_chart_adjustment,
        "_factor_range",
        lambda source, kind, symbol, start, end: {
            day: factor for day, factor in factors.items() if start <= day <= end
        },
    )

    def daily(symbol, kind, start, end, source):
        return MarketMonitorSeries(
            symbol=symbol,
            kind=kind,
            source="TuShare",
            status="ok",
            rows=[
                dict(
                    trade_date=day,
                    open=close,
                    high=close + 2,
                    low=close - 2,
                    close=close,
                    previous_close=close,
                    volume=100,
                    amount=200,
                )
                for day, close in prices.items()
                if start <= day <= end
            ],
        )

    monkeypatch.setattr(market_monitor_adapter, "_market_series", daily)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        path = "/api/v1/market-monitor/series/stock/000001.SZ/history"
        recent = client.get(path, params={"adjustment": "forward_adjusted"}).json()
        assert [row["close"] for row in recent["rows"]] == [52, 52]
        assert recent["adjustment_anchor"] == after.isoformat()
        assert recent["adjustment_basis"] == 2
        history = client.get(
            path,
            params={
                "adjustment": "forward_adjusted",
                "before": recent["next_before"],
                "adjustment_anchor": recent["adjustment_anchor"],
            },
        ).json()
        assert history["rows"][-1]["close"] == 50.5
        assert history["adjustment_anchor"] == recent["adjustment_anchor"]
        week = client.get(path, params={"adjustment": "forward_adjusted", "period": "week"}).json()
        assert week["rows"][-1]["open"] == 52 and week["rows"][-1]["high"] == 54
        assert week["rows"][-1]["volume"] == 200 and week["rows"][-1]["amount"] == 400
        assert {item["code"] for item in week["rows"][-1]["candle_patterns"]} >= {"doji"}
        raw_week = client.get(path, params={"period": "week"}).json()
        raw_week_codes = {item["code"] for item in raw_week["rows"][-1]["candle_patterns"]}
        assert "bearish" in raw_week_codes and "large_bearish" not in raw_week_codes
        backward = client.get(path, params={"adjustment": "backward_adjusted"}).json()
        assert [row["close"] for row in backward["rows"]] == [104, 104]
        assert backward["adjustment_anchor"] == initial.isoformat()
        assert client.get(path).json()["rows"][-2]["close"] == 104
        assert (
            client.get(
                "/api/v1/market-monitor/series/index/000300.SH/history",
                params={"adjustment": "forward_adjusted"},
            ).status_code
            == 422
        )
        factors.pop(after)
        missing = client.get(path, params={"adjustment": "forward_adjusted"}).json()
        assert missing["adjustment_status"] == "missing" and missing["rows"] == []


def test详情接口只允许已声明的数据分区(monkeypatch, board_source):
    def detail(symbol, kind, section):
        assert (symbol, kind, section) == ("000300.SH", "index", "reports")
        return InstrumentMarketDetailRead(status="empty")

    monkeypatch.setattr(market_monitor, "market_instrument_detail", detail)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        base = "/api/v1/market-monitor/details"
        assert client.get(f"{base}/index/000300.SH/reports").json()["status"] == "empty"
        assert client.get(f"{base}/index/000300.SH/other").status_code == 422
        assert client.get(f"{base}/fund/881001.WI/profile").status_code == 422


def test成分接口返回名称并按等权交易日区分数据口径(monkeypatch, board_source):
    def detail(symbol, kind, section):
        assert (symbol, kind, section) == ("801080.SI", "index", "reports")
        return InstrumentMarketDetailRead(
            status="ok",
            constituent_basis="industry_membership",
            constituent_count=1,
            constituents=[
                {
                    "symbol": "002241.SZ",
                    "name": "歌尔股份",
                    "weight": None,
                    "listing_board": "main",
                },
            ],
        )

    def equal(day):
        assert day == date(2026, 11, 27)
        return InstrumentMarketDetailRead(
            status="ok",
            observation_date=day,
            constituent_basis="equal_weight_sample",
            constituent_count=1,
            constituents=[
                {"symbol": "600000.SH", "name": "浦发银行", "weight": 1, "listing_board": "main"},
            ],
        )

    monkeypatch.setattr(market_monitor, "market_instrument_detail", detail)
    monkeypatch.setattr(market_monitor, "market_equal_weight_constituents", equal)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        base = "/api/v1/market-monitor/constituents"
        assert client.get(f"{base}/801080.SI").json()["constituents"] == [
            {"symbol": "002241.SZ", "name": "歌尔股份", "weight": None, "listing_board": "main"},
        ]
        assert client.get(f"{base}/CN-A-EW?trade_date=2026-11-27").json()["constituents"] == [
            {"symbol": "600000.SH", "name": "浦发银行", "weight": 1, "listing_board": "main"},
        ]
        assert client.get(f"{base}/CN-A-EW?trade_date=invalid").status_code == 422


def test标的资料缺少数据源时仍返回已确认的上市板别(monkeypatch):
    monkeypatch.setattr(market_monitor_adapter, "_enabled_source", lambda: None)
    assert (
        market_monitor_adapter.market_instrument_detail(
            "688001.SH", "stock", "profile"
        ).listing_board
        == "star"
    )
    assert (
        market_monitor_adapter.market_instrument_detail(
            "920001.BJ", "stock", "profile"
        ).listing_board
        == "beijing"
    )
    assert (
        market_monitor_adapter.market_instrument_detail(
            "510300.SH", "fund", "profile"
        ).listing_board
        is None
    )


def test_风险缓存不再借用旧版本且孤立新鲜标记不能阻断重建(monkeypatch):
    from app.infrastructure.wealth_quant import market_risk as risk

    source = SimpleNamespace(key="test")
    day = date(2026, 12, 18)
    key = f"{risk._CACHE_PREFIX}:{source.key}"
    fresh = f"{key}:fresh:{day}"
    checked = []
    writes = {}
    cache = SimpleNamespace(exists=lambda k: k == fresh)
    lock = SimpleNamespace(acquire=lambda: True, release=lambda: None)

    def read(k, schema):
        checked.append(k)
        return None if k == key else risk.MarketRiskRead(status="ok", rows=[])

    monkeypatch.setattr(risk, "_cache", lambda: cache)
    monkeypatch.setattr(risk, "_read_cache", read)
    monkeypatch.setattr(risk, "_write_cache", lambda k, value, ttl: writes.update({k: value}))
    monkeypatch.setattr(risk, "Lock", lambda *a, **kw: lock)
    monkeypatch.setattr(risk, "_enabled_source", lambda: source)
    monkeypatch.setattr(risk, "market_data_cutoff", lambda: day)
    snapshot = risk.MarketRiskRead(status="ok", rows=[])
    monkeypatch.setattr(risk, "_load_snapshot", lambda *_: (snapshot, False, False))
    state, refresh = risk.read_market_risk_for_source(source, day)
    assert state.status == "loading" and refresh
    risk.refresh_market_risk()
    assert set(checked) == {key}
    assert writes == {key: snapshot.model_dump_json(), fresh: "1"}


def test_指数对比限制权限品种和截止日(board_source, monkeypatch):
    app = create_app()
    path = "/api/v1/market-monitor/index-comparison/"
    params = {"start": "2026-12-16", "end": "2026-12-18"}
    cutoff = date(2026, 12, 17)
    monkeypatch.setattr(market_monitor, "market_data_cutoff", lambda: cutoff)
    monkeypatch.setattr(market_monitor_adapter, "_enabled_source", lambda: None)
    with TestClient(app) as client:
        assert client.get(path + "000300.SH", params=params).status_code == 401
        roles: set[str] = {"auditor"}
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:market-viewer", frozenset(roles)
        )
        assert client.get(path + "000300.SH", params=params).status_code == 403
        roles.add("viewer")
        assert client.get(path + "600000.SH", params=params).status_code == 422
        assert client.get(path + "000300.SH", params=params).json()["status"] == "unconfigured"
        assert client.get(
            path + "000300.SH", params={**params, "start": "2026-12-19"}
        ).status_code == 422

        def daily(symbol, kind, start, end, source):
            assert kind == "index" and end == cutoff and start.isoformat() == params["start"]
            return MarketMonitorSeries(
                symbol=symbol, kind=kind, source="TuShare", status="delayed",
                rows=[MarketMonitorBar(
                    trade_date=start, previous_close=100, open=100, high=105, low=99,
                    close=105, volume=None,
                )],
            )

        monkeypatch.setattr(market_monitor_adapter, "_market_series", daily)
        for symbol in ("000001.SH", "000300.SH", "000852.SH", "000688.SH", "399006.SZ"):
            result = client.get(path + symbol, params=params)
            assert result.json() == {
                "symbol": symbol, "source": "TuShare", "status": "delayed",
                "used_previous_close": True, "values": {"2026-12-16": 1.05},
            }
