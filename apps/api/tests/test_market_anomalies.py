from datetime import date, datetime, timedelta
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.v1.auth import get_current_user
from app.application.source_control_contracts import CatalogPrincipal
from app.core.time import CHINA_TZ
from app.infrastructure.wealth_quant import market_anomalies as market
from app.main import create_app
from app.schemas.market_anomalies import MarketAnomalyCoverage, MarketAnomalyRead

_DAY = date(2026, 12, 2)


def test_异动需要登录且仅列出当前用户的自定义板块(monkeypatch):
    app = create_app()
    source = SimpleNamespace(key="source:1")
    monkeypatch.setattr(market, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(market, "beijing_only_boards", lambda *_: {"930123.CSI"})

    def list_watchlists(_db, user_id):
        assert user_id == "owner"
        return []

    monkeypatch.setattr(market, "list_watchlists", list_watchlists)
    key = market._state_key(source, _DAY)
    public = MarketAnomalyRead(
        symbol="600000.SH",
        name="股票样本",
        scope="stock",
        target="stock",
        code="selloff",
        window=3,
        move=-0.08,
    )
    own = MarketAnomalyRead(
        symbol="group-one",
        name="本人板块",
        scope="custom",
        target="stock-group",
        code="surge",
        window=3,
        move=0.06,
    )
    other = own.model_copy(update={"symbol": "group-two", "name": "他人板块"})
    broad = MarketAnomalyRead(
        symbol="000300.SH",
        name="沪深 300",
        scope="market",
        target="index",
        code="surge",
        window=1,
        move=0.03,
    )
    beijing_stock = public.model_copy(update={"symbol": "920001.BJ", "name": "北交所样本"})
    beijing_index = broad.model_copy(update={"symbol": "899050.BJ", "name": "北证 50"})
    pure_theme = broad.model_copy(
        update={"symbol": "930123.CSI", "name": "北交所题材", "scope": "theme", "target": "theme"}
    )
    values = {
        f"{market._key(source)}:days": [_DAY],
        key: market._Scan(
            trade_date=_DAY,
            updated_at=datetime(2026, 12, 2, 18, tzinfo=CHINA_TZ),
            sh_sz_stocks=True,
            equity_done=True,
            stock_done=True,
            limits_done=True,
            catalog_complete=True,
            custom_done=True,
            limit_days=61,
            items=[public, beijing_stock, broad, beijing_index, pure_theme],
        ),
        f"{key}:user:owner": market._Custom(
            coverage=MarketAnomalyCoverage(eligible=1, analyzed=1),
            items=[own],
        ),
        f"{key}:user:another": market._Custom(
            coverage=MarketAnomalyCoverage(eligible=1, analyzed=1),
            items=[other],
        ),
    }
    monkeypatch.setattr(market, "_read_cache", lambda name, _: values.get(name))
    with TestClient(app) as client:
        url = "/api/v1/market-monitor/anomalies"
        assert client.get(url).status_code == 401
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:owner", frozenset({"viewer"})
        )
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id="owner")
        response = client.get(url, params={"limit": 1})
        assert response.status_code == 200
        assert response.json()["total"] == 3
        assert len(response.json()["items"]) == 1
        response = client.get(url, params={"scope": "index"})
        assert {row["scope"] for row in response.json()["items"]} == {"market", "custom"}
        assert {row["name"] for row in response.json()["items"]} == {
            "沪深 300",
            "本人板块",
        }
        assert client.get(url, params={"scope": "stock", "q": "920001.BJ"}).json()["total"] == 0
        response = client.get(url, params={"scope": "custom", "code": "surge"})
        assert [row["name"] for row in response.json()["items"]] == ["本人板块"]
        assert client.get(url, params={"q": "他人板块"}).json()["total"] == 0
        assert (
            client.get(url, params={"trade_date": "2026-11-30"}).json()["status"] == "unavailable"
        )
        values[key] = values[key].model_copy(update={"sh_sz_stocks": False})
        assert client.get(url, params={"scope": "stock"}).json()["total"] == 0
        assert client.get(url, params={"scope": "index", "q": "899050.BJ"}).json()["total"] == 0
        assert client.get(url, params={"scope": "index", "q": "000300.SH"}).json()["total"] == 1


def test_没有启用来源时不读取监测缓存(monkeypatch):
    monkeypatch.setattr(market, "enabled_tushare_source", lambda: None)

    def read_cache(*_args):
        raise AssertionError("数据源未启用时不应读取分析缓存")

    monkeypatch.setattr(market, "_read_cache", read_cache)
    result = market.read_market_anomalies(None, None, None, None, 0, 30, "user")
    assert result.status == "unconfigured"
    assert len(result.rules) == 25
    assert {rule.family for rule in result.rules} == {
        "limit",
        "price",
        "structure",
        "session",
        "liquidity",
        "relative",
        "volatility",
    }


def test_成交额监测覆盖与价格数据历史长短分别计算(monkeypatch):
    from wealth_quant.data.market.equity_session import EquityMarketSession

    days = tuple(_DAY - timedelta(days=i) for i in reversed(range(92)))
    equity = {
        day: EquityMarketSession(
            day,
            {"600000.SH": 0.005, "920001.BJ": 0.012},
            0,
            amounts_cny={
                code: 400.0 if day == _DAY else 100.0 for code in ("600000.SH", "920001.BJ")
            },
        )
        for day in days[-24:]
    }
    monkeypatch.setattr(market, "_read_dataset", lambda *_: SimpleNamespace(status="ok", rows={}))
    state = market._Scan(trade_date=_DAY, updated_at=datetime(2026, 12, 2, 18, tzinfo=CHINA_TZ))
    market._scan_stock_prices(
        state,
        SimpleNamespace(key="test"),
        days,
        equity,
        lambda symbol: market._Target(symbol=symbol, name="样本", scope="stock", target="stock"),
    )
    assert state.stock_done
    assert (
        state.stock_analyzed
        == state.stock_volatility_analyzed
        == state.stock_rounding_analyzed
        == 0
    )
    assert state.stock_amount_analyzed == 1
    assert [(row.code, row.amount_ratio) for row in state.items] == [("amount_spike", 4.0)]


def test_限价覆盖按沪深股票核验且复用全市场缓存():
    day = _DAY
    neutral = SimpleNamespace(sealed=False, limit_down=False)
    beijing = SimpleNamespace(sealed=True, limit_down=False)
    current = SimpleNamespace(
        quotes={"600000.SH": neutral, "920001.BJ": beijing},
        unknown={"000001.SZ", "920002.BJ"},
    )
    state = market._Scan(trade_date=day, updated_at=datetime(2026, 12, 2, 18, tzinfo=CHINA_TZ))
    market._limit_rows(state, (day,), {}, current, lambda _: None)
    assert (state.limit_eligible, state.limit_analyzed) == (2, 1)
    assert not state.items


def test_发布的行业和市场指数共用相对规则(monkeypatch):
    days = tuple(_DAY - timedelta(days=i) for i in reversed(range(92)))
    series = SimpleNamespace(
        rows=[
            SimpleNamespace(
                trade_date=day,
                open=100,
                high=100,
                low=100,
                close=100,
                previous_close=100,
                amount=None,
            )
            for day in days
        ]
    )
    monkeypatch.setattr(market, "_market_series", lambda *_: series)
    board = market._Target(symbol="801780.SI", name="银行", scope="industry", target="industry")
    broad = market._Target(symbol="000300.SH", name="沪深 300", scope="market", target="index")
    benchmark = tuple([0.0] * 86 + [-0.0042] * 5)
    for target in (board, broad):
        ready, events = market._published_board(
            SimpleNamespace(), target, days, benchmark=benchmark
        )
        assert ready
        assert [(row.code, row.scope, row.window) for row in events] == [
            ("board_relative_strength", target.scope, 5)
        ]


def test_全市场等权指数作为板块基准无需与自身比较():
    from wealth_quant.data.market.equity_session import EquityMarketSession

    days = tuple(_DAY - timedelta(days=i) for i in reversed(range(92)))
    equity = {day: EquityMarketSession(day, {"600000.SH": 0.0}, 0) for day in days[1:]}
    target = market._Target(
        symbol="CN-A-EW", name="全市场等权指数", scope="market", target="equal-weight"
    )
    benchmark = tuple([0.0] * 86 + [-0.0042] * 5)
    assert market._calculated_board(target, days, equity, None, benchmark=benchmark) == (True, [])
