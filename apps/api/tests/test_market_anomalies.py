from contextlib import nullcontext
from dataclasses import replace
from datetime import date, datetime, timedelta
from itertools import pairwise
from math import exp
from types import SimpleNamespace

from fastapi.testclient import TestClient
from pytest import approx, mark
from wealth_quant.data.market.equity_session import EquityMarketSession
from wealth_quant.features.market_volume import VolumePriceRange
from wealth_quant.providers.tushare.market_sentiment import verified_sentiment_session

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.v1 import market_monitor
from app.api.v1.auth import get_current_user
from app.application.source_control_contracts import CatalogPrincipal
from app.core.time import CHINA_TZ
from app.infrastructure.wealth_quant import market_anomalies as market
from app.main import create_app
from app.schemas.market_anomalies import (
    MarketAnomalyCoverage,
    MarketAnomalyRead,
    MarketUptrendEvaluationRead,
    MarketVolumeIndustryRead,
    MarketVolumeIndustryScanRead,
    MarketVolumeStockRead,
)
from app.schemas.market_industry_directory import (
    IndustryLevelTwoRead,
    MarketIndustryDirectoryRead,
    StockIndustryDirectoryRow,
)

_DAY = date(2026, 12, 2)


def test_成交量突增按快照版本展示判据():
    assert set(range(30, 48)) <= set(market._READ_RULE_VERSIONS)
    code = "volume_spike_ma5"
    archived = next(rule for rule in market._rules_for_version(30) if rule.code == code)
    previous = next(rule for rule in market._rules_for_version(31) if rule.code == code)
    rising = next(rule for rule in market._rules_for_version(32) if rule.code == code)
    same_day = next(rule for rule in market._rules_for_version(33) if rule.code == code)
    prior_window = next(rule for rule in market._rules_for_version(34) if rule.code == code)
    broad_volume = next(rule for rule in market._rules_for_version(35) if rule.code == code)
    old_leader = next(rule for rule in market._rules_for_version(36) if rule.code == code)
    first_only = next(rule for rule in market._rules_for_version(37) if rule.code == code)
    previous_all = next(rule for rule in market._rules_for_version(38) if rule.code == code)
    price_filter = next(rule for rule in market._rules_for_version(39) if rule.code == code)
    previous_display = next(rule for rule in market._rules_for_version(40) if rule.code == code)
    previous_threshold = next(rule for rule in market._rules_for_version(41) if rule.code == code)
    without_cap = next(rule for rule in market._rules_for_version(42) if rule.code == code)
    before_repeat_filter = next(rule for rule in market._rules_for_version(43) if rule.code == code)
    before_candle_filter = next(rule for rule in market._rules_for_version(44) if rule.code == code)
    prior_multiple = next(rule for rule in market._rules_for_version(45) if rule.code == code)
    prior_industry = next(rule for rule in market._rules_for_version(46) if rule.code == code)
    current = next(
        rule for rule in market._rules_for_version(market.RULE_VERSION) if rule.code == code
    )
    assert "严格超过此前 5 个交易日平均成交股数的 1.5 倍" in archived.description
    assert "达到此前 5 个交易日平均成交股数的 1.8 倍及以上。" in previous.description
    assert "除权收盘价" not in previous.description
    assert "达到此前 5 个交易日平均成交股数的 1.8 倍及以上" in prior_window.description
    assert "达到此前 5 个交易日平均成交股数的 1.5 倍及以上" in broad_volume.description
    assert "行业" not in broad_volume.description
    assert "达到此前 5 个交易日平均成交股数的 2.5 倍及以上" in previous_threshold.description
    assert "达到此前 5 个交易日平均成交股数的 2 倍及以上" in prior_multiple.description
    old = next(rule for rule in market._rules_for_version(47) if rule.code == code)
    assert "达到此前 5 个交易日平均成交股数的 1.8 倍及以上" in old.description
    assert "申万二级行业" in old.description
    assert "达到此前 20 个交易日平均成交股数的 1.8 倍及以上" in current.description
    assert "严格大于 1.15 倍" in old_leader.description
    assert "全市场量比第一" in first_only.description
    assert "严格大于 1.00 倍" in first_only.description
    assert "筛选行业量比严格大于 1.00 倍的申万一级行业内的股票" in prior_industry.description
    assert "筛选行业量比严格大于 1.00 倍的申万二级行业内的股票" in current.description
    assert "当日除权收盘价高于上一交易日" in rising.description
    assert "涨停价" not in rising.description
    assert "且未以当日涨停价收盘" in same_day.description
    assert "此前 5 个交易日和信号日均须未收盘涨停" in current.description
    assert "前复权收盘价区间" not in previous_all.description
    assert "近 10 年" in price_filter.description and "严格低于 40%" in price_filter.description
    assert "严格低于 30% 时标记低位" in before_repeat_filter.description
    assert "严格低于 30% 时标记低位" in current.description
    assert "价格位置仅供观察" in current.description
    assert "ST" not in previous_display.description
    assert "排除信号日处于 ST 或 *ST 状态的股票" in current.description
    assert "信号日流通市值须达到 30 亿元" in current.description
    assert "流通市值" not in without_cap.description
    assert "20 个交易日均须未触发" in current.description
    assert "20 个交易日均须未触发" not in before_repeat_filter.description
    assert "20 个交易日均须未触发" in before_candle_filter.description
    assert "未复权收盘价须严格高于当日开盘价" not in before_candle_filter.description
    assert "未复权收盘价须严格高于当日开盘价" in current.description


def test_周线回踩从6周向前选最短达标窗口并保留旧快照判据():
    old = market.WEEKLY_PULLBACK_RULE_VERSION
    assert old in market._READ_RULE_VERSIONS
    archived = next(
        rule for rule in market._rules_for_version(old) if rule.code == "weekly_uptrend_pullback"
    )
    previous = next(
        rule for rule in market._rules_for_version(22) if rule.code == archived.code
    )
    strict = next(rule for rule in market._rules_for_version(23) if rule.code == archived.code)
    prior_threshold = next(
        rule for rule in market._rules_for_version(24) if rule.code == archived.code
    )
    prior_window = next(
        rule for rule in market._rules_for_version(25) if rule.code == archived.code
    )
    prior_slope = next(
        rule for rule in market._rules_for_version(26) if rule.code == archived.code
    )
    prior_valuation = next(
        rule for rule in market._rules_for_version(27) if rule.code == archived.code
    )
    prior_trend = next(
        rule for rule in market._rules_for_version(28) if rule.code == archived.code
    )
    prior_fixed_six = next(
        rule for rule in market._rules_for_version(29) if rule.code == archived.code
    )
    current = next(
        rule
        for rule in market._rules_for_version(market.RULE_VERSION)
        if rule.code == archived.code
    )
    assert "12 根周 K 跨越 11 周" in archived.description
    assert "21 根周 K 跨越 20 周，至少 15 周上涨" in previous.description
    assert "11 根周 K 跨越 10 周，至少 8 周上涨" in prior_threshold.description
    assert "11 根周 K 跨越 10 周，至少 6 周上涨，累计涨幅至少 8%" in prior_trend.description
    assert (
        "7 根周 K 跨越 6 周，至少 4 周上涨，累计涨幅至少 5%" in prior_fixed_six.description
    )
    assert "从最新周收盘向前检查 6 至 48 周，采用最短达标的窗口" in current.description
    assert "10 周上涨 8% 的等效周增速" in current.description
    assert {23, 24, 25, 26, 27, 28, 29} <= set(market._READ_RULE_VERSIONS)
    assert "近 30 周累计涨幅须为正，且后 15 周收盘中位价高于前 15 周" in strict.description
    assert "近 30 周累计跌幅不超过 10%" in prior_window.description
    assert "后 15 周收盘中位价较前 15 周的跌幅也不超过 10%" in prior_window.description
    assert "最近 50 周须整体上升或震荡" in prior_slope.description
    assert "期末较期初的累计跌幅不超过 10%" in prior_trend.description
    assert "最近 48 周须整体上升或震荡" in current.description
    assert "期末较期初的累计跌幅不超过 5%" in current.description
    assert "累计涨跌及中位价变化均在 ±10%" in current.description
    assert (
        "日线 MA20 须高于 5 个交易日前，且近 5 个交易日内至少 3 日较前一日抬升"
        in current.description
    )
    assert "MA60 回踩也须满足此条件" in current.description
    assert "滚动市盈率" not in prior_valuation.description
    assert prior_trend.description.startswith(prior_valuation.description)
    assert "滚动市盈率（TTM）须大于 0 且小于 30 倍" in current.description


@mark.parametrize("initial_status", ["empty", "unavailable", "permission"])
def test_估值未就绪只影响周线回踩并使用信号日估值恢复扫描(monkeypatch, initial_status):
    source = SimpleNamespace(key="source:1")
    now = datetime(2026, 12, 2, 18, tzinfo=CHINA_TZ)
    first = _DAY - timedelta(weeks=56, days=2)
    days = tuple(
        first + timedelta(days=weeks * 7 + weekday)
        for weeks in range(56) for weekday in range(5)
    ) + (_DAY - timedelta(days=2), _DAY - timedelta(days=1), _DAY)
    prices = [exp(0.003 * index) for index in range(280)]
    prices += [prices[-1] * factor for factor in (0.965, 0.977, 0.984)]
    indicators = {
        "600000.SH": {"pe_ttm": 12.5},
        "600001.SH": {"pe_ttm": 30.0},
        "600002.SH": {"pe_ttm": -1.0},
        "600003.SH": {"pe": 12.5},
    }
    quotes = {
        day: EquityMarketSession(day, {symbol: after / before - 1 for symbol in indicators}, 0)
        for day, (before, after) in zip(days[1:], pairwise(prices), strict=True)
    }
    existing = MarketAnomalyRead(
        symbol="600000.SH", name="浦发银行", scope="stock", target="stock",
        code="sustained_uptrend", window=21, move=0.1,
    )
    saved = market._Scan(
        trade_date=_DAY, updated_at=now, sh_sz_stocks=True, equity_done=True, stock_done=True,
        stock_uptrend_context_ready=True, limits_done=True, items=[existing],
    )
    key = market._state_key(source, _DAY)
    monkeypatch.setattr(market, "refresh_lock", lambda *a, **kw: nullcontext(True))
    monkeypatch.setattr(market, "read_market_listings", lambda _: [])
    monkeypatch.setattr(
        market, "_read_cache", lambda queried, _: saved if queried == key else [_DAY],
    )
    monkeypatch.setattr(
        market, "read_cached_equity_sessions",
        lambda _source, query: {day: quotes[day] for day in query if day in quotes},
    )

    def write_cache(queried, payload, _ttl):
        nonlocal saved
        if queried == key:
            saved = market._STATE.validate_json(payload)

    valuation_reads = iter([
        SimpleNamespace(status=initial_status, rows={}),
        SimpleNamespace(status="ok", rows=indicators),
    ])

    def read_valuations(selected_source, day, name, reader):
        assert selected_source is source
        assert day == _DAY and name == "daily-basic"
        assert reader is market.stock_session_indicators
        return next(valuation_reads)

    monkeypatch.setattr(market, "_write_cache", write_cache)
    monkeypatch.setattr(market, "_read_dataset", read_valuations)

    done = market._refresh_session(source, now, days, stocks_only=True)
    assert done is (initial_status == "permission")
    assert saved.stock_weekly_pullback_valuation_status == initial_status
    assert saved.items == [existing]
    if done:
        return

    assert market._refresh_session(source, now, days, stocks_only=True)
    assert saved.stock_weekly_pullback_valuation_status == "ok"
    assert saved.stock_weekly_pullback_analyzed == 3
    steady, weekly = saved.items
    assert steady == existing
    assert weekly.symbol == "600000.SH" and weekly.weekly_pullback is not None
    assert weekly.weekly_pullback.pe_ttm == 12.5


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
    recent_cross = public.model_copy(
        update={
            "symbol": "600001.SH",
            "code": "range_turn_up",
            "move": 0.04,
            "ma5_crossed_ma20": True,
        }
    )
    larger_gain = recent_cross.model_copy(
        update={
            "symbol": "600002.SH",
            "move": 0.08,
            "ma5_crossed_ma20": False,
        }
    )
    previous_day = _DAY - timedelta(days=1)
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
            items=[
                public,
                recent_cross,
                larger_gain,
                beijing_stock,
                broad,
                beijing_index,
                pure_theme,
            ],
        ),
        f"{key}:user:owner": market._Custom(
            coverage=MarketAnomalyCoverage(eligible=1, analyzed=1),
            items=[own],
        ),
        f"{key}:user:another": market._Custom(
            coverage=MarketAnomalyCoverage(eligible=1, analyzed=1),
            items=[other],
        ),
        f"{market._key(source, market._PREVIOUS_RULE_VERSION)}:days": [previous_day],
        market._state_key(source, previous_day, market._PREVIOUS_RULE_VERSION): market._Scan(
            trade_date=previous_day,
            updated_at=datetime(2026, 12, 1, 18, tzinfo=CHINA_TZ),
            sh_sz_stocks=True,
            stock_done=True,
            items=[public],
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
        assert response.json()["total"] == 5
        assert len(response.json()["items"]) == 1
        result = client.get(url, params={"family": "opportunity"}).json()
        assert result["opportunities_available"]
        assert result["trading_days"] == ["2026-12-02", "2026-12-01"]
        assert [row["symbol"] for row in result["items"]] == ["600001.SH", "600002.SH"]
        sorted_query = {"family": "opportunity", "sort_by": "move", "limit": 1}
        assert client.get(url, params=sorted_query).json()["items"][0]["symbol"] == "600002.SH"
        following = client.get(url, params=sorted_query | {"offset": 1}).json()
        assert following["items"][0]["symbol"] == "600001.SH"
        assert client.get(url, params=sorted_query | {"direction": "asc"}).json()["items"][0][
            "symbol"
        ] == "600001.SH"
        assert client.get(url, params=sorted_query | {"sort_by": "invalid"}).status_code == 422
        assert (
            client.get(url, params={"family": "opportunity", "scope": "index"}).json()["total"] == 0
        )
        result = client.get(url, params={"trade_date": previous_day}).json()
        assert not result["opportunities_available"]
        assert [row["code"] for row in result["items"]] == ["selloff"]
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


def test_机会信号按展示的预测值跨页排序且空值置后(monkeypatch):
    source = SimpleNamespace(key="test")
    row = MarketAnomalyRead(
        symbol="600000.SH", name="稳涨样本", scope="stock", target="stock",
        code="sustained_uptrend", window=21, uptrend_stage="confirmed", move=0.03,
    )
    rows = [
        row,
        row.model_copy(update={"symbol": "600001.SH", "move": 0.09}),
        row.model_copy(update={"symbol": "600002.SH", "move": 0.19}),
        row.model_copy(update={"symbol": "600003.SH"}),
    ]
    state = market._Scan(
        trade_date=_DAY, updated_at=datetime(2026, 12, 2, 18, tzinfo=CHINA_TZ),
        items=rows, sh_sz_stocks=True, stock_done=True,
    )
    key = market._state_key(source, _DAY)
    values = {market._key(source) + ":days": [_DAY], key: state}
    monkeypatch.setattr(market, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(market, "beijing_only_boards", lambda *_: set())
    monkeypatch.setattr(market, "_read_cache", lambda name, _: values.get(name))

    def estimate(band, horizon, expected_return, probability):
        return {
            "stage": "confirmed", "band": band, "horizon": horizon, "basis": "stage",
            "observed": 50, "signal_days": 12, "steady_probability": probability,
            "expected_return": expected_return, "expected_excess": 0.0,
        }

    report = MarketUptrendEvaluationRead.model_validate({
        "status": "ready", "rule_version": 16, "as_of": _DAY,
        "forecasts": [
            estimate("slow", 5, 0.90, 0.99),
            estimate("slow", 10, -0.01, 0.7),
            estimate("moderate", 10, 0.0, 0.2),
        ],
    })
    monkeypatch.setattr(market_monitor, "read_market_uptrend_evaluation", lambda: report)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:owner", frozenset({"viewer"})
    )
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id="owner")
    with TestClient(app) as client:
        url = "/api/v1/market-monitor/anomalies"
        query = {
            "family": "opportunity", "code": row.code, "sort_by": "forecast_return", "limit": 2,
        }
        first = client.get(url, params=query).json()
        second = client.get(url, params=query | {"offset": 2}).json()
        assert first["total"] == second["total"] == 4
        assert [item["symbol"] for item in first["items"] + second["items"]] == [
            "600001.SH", "600000.SH", "600003.SH", "600002.SH",
        ]
        assert first["items"][0]["forecasts"][0]["expected_return"] == 0
        assert second["items"][1]["forecasts"] == []
        ascending = client.get(url, params=query | {"limit": 4, "direction": "asc"}).json()
        assert [item["symbol"] for item in ascending["items"]] == [
            "600000.SH", "600003.SH", "600001.SH", "600002.SH",
        ]
        by_probability = client.get(url, params=query | {"sort_by": "forecast_probability"}).json()
        assert [item["symbol"] for item in by_probability["items"]] == ["600000.SH", "600003.SH"]
        report = report.model_copy(update={"as_of": _DAY + timedelta(days=1)})
        historical = client.get(url, params=query | {"limit": 4}).json()
        assert all(not item["forecasts"] for item in historical["items"])


def test_持续稳步上涨合并初期并在分页前优先保留初期证据(monkeypatch):
    source = SimpleNamespace(key="test")
    sustained = MarketAnomalyRead(
        symbol="600000.SH", name="两阶段同时命中", scope="stock", target="stock",
        code="sustained_uptrend", window=21, uptrend_stage="confirmed", move=0.08,
    )
    early = sustained.model_copy(update={
        "code": "early_steady_uptrend", "window": 13, "move": 0.05,
        "uptrend_started_on": _DAY - timedelta(days=18),
    })
    later = sustained.model_copy(update={
        "symbol": "600001.SH", "name": "持续阶段样本", "move": 0.07,
    })
    other = sustained.model_copy(update={"code": "volume_spike_ma5", "window": 1})
    snapshot = market._Scan(
        trade_date=_DAY, updated_at=datetime(2026, 12, 2, 18, tzinfo=CHINA_TZ),
        items=[sustained, later, other, early], sh_sz_stocks=True, stock_done=True,
    )
    previous_day = _DAY - timedelta(days=1)
    archived = snapshot.model_copy(update={"trade_date": previous_day, "items": [later]})
    values = {
        f"{market._key(source)}:days": [_DAY],
        f"{market._key(source, 14)}:days": [previous_day],
        market._state_key(source, _DAY): snapshot,
        market._state_key(source, previous_day, 14): archived,
    }
    monkeypatch.setattr(market, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(market, "beijing_only_boards", lambda *_: set())
    monkeypatch.setattr(market, "_read_cache", lambda name, _: values.get(name))
    monkeypatch.setattr(
        market_monitor, "read_market_uptrend_evaluation",
        lambda: MarketUptrendEvaluationRead(status="waiting", rule_version=market.RULE_VERSION),
    )
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:owner", frozenset({"viewer"}),
    )
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id="owner")
    with TestClient(app) as client:
        url = "/api/v1/market-monitor/anomalies"
        params = {"family": "opportunity", "code": sustained.code, "sort_by": "move", "limit": 1}
        first = client.get(url, params=params).json()
        second = client.get(url, params=params | {"offset": 1}).json()
        assert first["total"] == second["total"] == 2
        assert first["items"][0]["symbol"] == later.symbol
        assert second["items"][0]["code"] == early.code
        assert second["items"][0]["uptrend_started_on"] == early.uptrend_started_on.isoformat()
        early_only = client.get(url, params=params | {"uptrend_phase": "early"}).json()
        assert early_only["total"] == 1 and early_only["items"][0]["window"] == 13
        established = client.get(url, params=params | {"uptrend_phase": "established"}).json()
        assert established["total"] == 1 and established["items"][0]["symbol"] == later.symbol
        assert client.get(url, params={"family": "opportunity"}).json()["total"] == 3
        assert client.get(url, params={"code": early.code}).json()["total"] == 1
        legacy = client.get(url, params=params | {"trade_date": previous_day.isoformat()}).json()
        assert legacy["total"] == 1 and legacy["items"][0]["symbol"] == later.symbol
        assert not any(rule["code"] == early.code for rule in legacy["rules"])
    assert snapshot.items == [sustained, later, other, early]


def test_没有启用来源时不读取监测缓存(monkeypatch):
    monkeypatch.setattr(market, "enabled_tushare_source", lambda: None)

    def read_cache(*_args):
        raise AssertionError("数据源未启用时不应读取分析缓存")

    monkeypatch.setattr(market, "_read_cache", read_cache)
    result = market.read_market_anomalies(None, None, None, None, 0, 30, "user")
    assert result.status == "unconfigured"
    assert any(rule.code == "early_steady_uptrend" for rule in result.rules)
    assert {rule.family for rule in result.rules} == {
        "limit",
        "price",
        "structure",
        "session",
        "liquidity",
        "relative",
        "volatility",
        "opportunity",
    }


def test_稳步上涨先按结构状态再按波动排序且前版快照保留旧判据(monkeypatch):
    source = SimpleNamespace(key="source:1")
    monkeypatch.setattr(market, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(market, "beijing_only_boards", lambda *_: set())
    older_day = _DAY - timedelta(days=1)
    stock = MarketAnomalyRead(
        symbol="600000.SH",
        name="平稳样本",
        scope="stock",
        target="stock",
        code="sustained_uptrend",
        window=21,
        trend_days=24,
        uptrend_daily_volatility=0.008,
        uptrend_max_drawdown=0.021,
        uptrend_close_to_ma20=0.005,
        uptrend_stage="confirmed",
    )
    longer = stock.model_copy(
        update={"symbol": "000001.SZ", "trend_days": 40, "uptrend_daily_volatility": 0.014}
    )
    pullback = stock.model_copy(
        update={
            "symbol": "601939.SH",
            "uptrend_daily_volatility": 0.007,
            "uptrend_close_to_ma20": -0.005,
            "uptrend_stage": "pullback",
        }
    )
    watch = stock.model_copy(
        update={
            "symbol": "000002.SZ",
            "uptrend_stage": "structure_watch",
            "uptrend_daily_volatility": 0.005,
        }
    )
    state = market._Scan(
        trade_date=_DAY,
        updated_at=datetime(2026, 12, 2, 18, tzinfo=CHINA_TZ),
        sh_sz_stocks=True,
        stock_done=True,
        items=[longer, stock, pullback, watch],
    )
    version = 13
    values = {
        f"{market._key(source)}:days": [_DAY],
        f"{market._key(source, version)}:days": [older_day],
        market._state_key(source, _DAY): state,
        market._state_key(source, older_day, version): state.model_copy(
            update={
                "trade_date": older_day,
                "items": [stock.model_copy(update={"uptrend_stage": None})],
            }
        ),
    }
    monkeypatch.setattr(market, "_read_cache", lambda key, _: values.get(key))
    result = market.read_market_anomalies(_DAY, None, "sustained_uptrend", None, 0, 10, "qa")
    assert [row.symbol for row in result.items] == [
        "600000.SH",
        "000001.SZ",
        "000002.SZ",
        "601939.SH",
    ]
    assert result.items[0].uptrend_max_drawdown == 0.021
    current_rule = next(rule.description for rule in result.rules if rule.code == stock.code)
    assert "近 21 日或近 30 日的任一窗口内不超过 40%" in current_rule
    assert "标记稳涨确认" in current_rule
    historical = market.read_market_anomalies(older_day, None, stock.code, None, 0, 10, "qa")
    assert historical.opportunities_available
    assert historical.items[0].uptrend_close_to_ma20 == 0.005
    assert historical.items[0].uptrend_stage is None
    historical_rule = next(rule.description for rule in historical.rules if rule.code == stock.code)
    assert "任一窗口内不超过 40%" in historical_rule
    assert "标记稳涨确认" not in historical_rule


def test_盘后扫描映射原箱体区间和首次出箱量比(monkeypatch):
    days = tuple(_DAY - timedelta(days=i) for i in reversed(range(70)))
    symbol = "600000.SH"
    closes = [100] * 8 + [100, 100, 106, 106, 100, 100, 96, 96, 100, 100] * 6 + [107, 108]
    equity = {
        day: EquityMarketSession(
            day,
            {symbol: after / before - 1},
            0,
            volumes_shares={symbol: 170.0 if day == days[-2] else 100.0},
        )
        for day, before, after in zip(days[1:], closes[:-1], closes[1:], strict=True)
    }
    monkeypatch.setattr(
        market,
        "_read_dataset",
        lambda *_a: SimpleNamespace(
            status="ok",
            rows={
                symbol: {"open": 106, "high": 109, "low": 106, "close": 108, "previous_close": 107}
            },
        ),
    )
    state = market._Scan(
        trade_date=_DAY, updated_at=datetime(2026, 12, 2, 18, tzinfo=CHINA_TZ), sh_sz_stocks=True
    )
    market._scan_stock_prices(
        state,
        SimpleNamespace(key="test"),
        days,
        equity,
        lambda code: market._Target(symbol=code, name="箱体样本", scope="stock", target="stock"),
    )

    row = next(row for row in state.items if row.code == "range_turn_up")
    box = row.box_breakout
    assert state.stock_box_breakout_analyzed == 1
    assert (row.box_from, row.box_to, row.breakout_date) == (days[-62], days[-3], days[-2])
    assert box is not None and box.stage == "confirmed"
    assert box.ma_confirmation is not None
    assert box.close_to_ma20 is not None and box.close_to_ma20 > 0
    assert box.box_top_price == approx(106)
    assert box.box_bottom_price == approx(96)
    assert box.breakout_volume_ratio == approx(1.7)
    monkeypatch.setattr(market, "enabled_tushare_source", lambda: SimpleNamespace(key="test"))
    monkeypatch.setattr(market, "beijing_only_boards", lambda *_args: set())
    monkeypatch.setattr(
        market,
        "_read_cache",
        lambda name, _schema: (
            state if name == market._state_key(SimpleNamespace(key="test"), _DAY) else None
        ),
    )
    observed = market.read_market_anomalies(
        _DAY,
        None,
        "range_turn_up",
        None,
        0,
        1,
        "viewer",
        breakout_stage="observation",
    )
    confirmed = market.read_market_anomalies(
        _DAY,
        None,
        "range_turn_up",
        None,
        0,
        1,
        "viewer",
        breakout_stage="confirmed",
    )
    assert observed.total == 0
    assert confirmed.total == 1 and confirmed.items[0].symbol == symbol
    legacy_rules = market._rules_for_version(market.EARLY_UPTREND_RULE_VERSION)
    assert "当日涨幅至少 3%" in next(
        r.description for r in legacy_rules if r.code == "range_turn_up"
    )


def test_当日行情晚到后恢复个股扫描(monkeypatch):
    from wealth_quant.data.market.equity_session import EquityMarketSession

    source = SimpleNamespace(key="source:1")
    now = datetime(2026, 12, 2, 18, tzinfo=CHINA_TZ)
    days = tuple(_DAY - timedelta(days=i) for i in reversed(range(45)))
    key = market._state_key(source, _DAY)
    saved = market._Scan(
        trade_date=_DAY,
        updated_at=now,
        sh_sz_stocks=True,
        equity_done=True,
        limits_done=True,
        stock_eligible=1,
    )
    sessions = {day: EquityMarketSession(day, {"600000.SH": 0.004}, 0) for day in days[:-1]}
    monkeypatch.setattr(market, "refresh_lock", lambda *a, **kw: nullcontext(True))
    monkeypatch.setattr(market, "read_market_listings", lambda _: [])
    monkeypatch.setattr(
        market,
        "read_cached_equity_sessions",
        lambda _source, query: {day: sessions[day] for day in query if day in sessions},
    )
    monkeypatch.setattr(market, "_read_dataset", lambda *a: SimpleNamespace(status="ok", rows={}))
    monkeypatch.setattr(market, "read_cached_sentiment_sessions", lambda *a: {})
    monkeypatch.setattr(market, "_fetch_days", lambda *a: True)
    monkeypatch.setattr(market, "_read_cache", lambda k, _: saved if k == key else [_DAY])

    def write_cache(k, value, _retention):
        nonlocal saved
        if k == key:
            saved = market._STATE.validate_json(value)

    monkeypatch.setattr(market, "_write_cache", write_cache)
    market._refresh_session(source, now, days, stocks_only=True)
    assert saved.stock_missing_session
    assert market._coverage(saved)["stock"].pending == 1
    assert not any(row.code == "sustained_uptrend" for row in saved.items)

    sessions[_DAY] = EquityMarketSession(_DAY, {"600000.SH": 0.004}, 0)
    assert market._refresh_session(source, now, days, stocks_only=True)
    assert not saved.stock_missing_session
    assert saved.stock_uptrend_analyzed == 1
    assert [row.uptrend_stage for row in saved.items if row.code == "sustained_uptrend"] == [
        "confirmed"
    ]


def test_刷新已完成快照时补充两类稳涨证据并保留信号时点(monkeypatch):
    source = SimpleNamespace(key="source:1")
    days = tuple(_DAY - timedelta(days=i) for i in reversed(range(70)))
    published = datetime(2026, 12, 2, 17, tzinfo=CHINA_TZ)
    now = published + timedelta(hours=2)
    early = MarketAnomalyRead(
        symbol="600000.SH",
        name="稳涨样本",
        scope="stock",
        target="stock",
        code="early_steady_uptrend",
        window=10,
        move=1.01**10 - 1,
    )
    steady = early.model_copy(
        update={
            "code": "sustained_uptrend",
            "window": 21,
            "move": 1.01**21 - 1,
        }
    )
    inconsistent = steady.model_copy(update={"symbol": "600001.SH", "move": 0.4})
    state = market._Scan(
        trade_date=_DAY,
        updated_at=published,
        stock_scanned_at=published,
        sh_sz_stocks=True,
        stock_done=True,
        stock_weekly_pullback_done=True,
        limits_done=True,
        stock_volume_scan=MarketVolumeIndustryScanRead(
            status="below_threshold", qualifying_industries=(),
        ),
        items=[early, steady, inconsistent],
    )
    reads = []
    writes = []

    def sessions(_source, query):
        reads.append(query)
        return {
            day: EquityMarketSession(day, {"600000.SH": 0.01, "600001.SH": 0, "920001.BJ": 0.1}, 0)
            for day in query
        }

    def save(_key, content, _retention):
        nonlocal state
        state = market._STATE.validate_json(content)
        writes.append(state)

    key = market._state_key(source, _DAY)
    monkeypatch.setattr(market, "refresh_lock", lambda *_a, **_kw: nullcontext(True))
    monkeypatch.setattr(
        market, "_read_cache", lambda name, _schema: state if name == key else [_DAY]
    )
    monkeypatch.setattr(market, "_write_cache", save)
    monkeypatch.setattr(market, "read_cached_equity_sessions", sessions)

    assert market._refresh_session(source, now, days, stocks_only=True)
    assert state.stock_scanned_at == published and state.updated_at == published
    for row in state.items[:2]:
        context = row.uptrend_context
        assert context is not None and context.low_date == days[-61]
        assert context.gain_since_low == approx(1.01**60 - 1)
        assert context.benchmark_return == approx(1.005**row.window - 1)
        assert context.excess_return == approx(1.01**row.window - 1.005**row.window)
    assert state.items[-1].uptrend_context is None
    assert market._refresh_session(source, now, days, stocks_only=True)
    assert len(writes) == len(reads) == 1


def test_成交额监测覆盖与价格数据历史长短分别计算(monkeypatch):

    days = tuple(_DAY - timedelta(days=i) for i in reversed(range(92)))
    equity = {
        day: EquityMarketSession(
            day,
            {"600000.SH": 0.005, "920001.BJ": 0.012},
            0,
            amounts_cny={
                code: 400.0 if day == _DAY else 100.0 for code in ("600000.SH", "920001.BJ")
            },
            volumes_shares={
                code: 1800.0 if day == _DAY else 1000.0 for code in ("600000.SH", "920001.BJ")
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
    assert state.stock_volume_analyzed == 0
    assert [(row.code, row.amount_ratio, row.volume_ratio) for row in state.items] == [
        ("amount_spike", 4.0, None),
    ]


def test_限价晚到后按分价排除收盘涨停并保留炸板上涨(monkeypatch):
    monkeypatch.setattr(market, "_write_cache", lambda *_: None)
    monkeypatch.setattr(market, "_read_prior_volume_triggers", lambda *_: [frozenset()] * 20)
    prices = {
        "600000.SH": (3.04, 3.34, 3.34, 2.74),
        "600001.SH": (3.04, 3.33, 3.34, 2.74),
        "300001.SZ": (3.02, 3.62, 3.62, 2.42),
        "600002.SH": (3.10, 3.26, 3.26, 2.95),
        "600003.SH": (3.04, 3.20, 3.34, 2.74),
        "600004.SH": (3.04, 3.20, 3.34, 2.74),
    }
    days = tuple(_DAY - timedelta(days=i) for i in reversed(range(22)))
    equity = {
        day: EquityMarketSession(
            day,
            {symbol: close / previous - 1 for symbol, (previous, close, _, _) in prices.items()},
            0,
            volumes_shares={symbol: 250 if day == _DAY else 100 for symbol in prices},
        )
        for day in days[1:]
    }
    candles = []
    limits = []
    for symbol, (previous, close, upper, lower) in prices.items():
        identity = {"ts_code": symbol, "trade_date": _DAY.strftime("%Y%m%d"), "pre_close": previous}
        candles.append(identity | {
            "open": previous, "high": upper, "low": previous, "close": close, "vol": 150,
        })
        if symbol != "600003.SH":
            limits.append(identity | {"up_limit": upper, "down_limit": lower})
    verified = verified_sentiment_session(equity[_DAY], candles, limits, {"600002.SH"})
    assert verified.unknown == {"600003.SH"}
    assert verified.quotes["600001.SH"].touched and not verified.quotes["600001.SH"].sealed
    assert {
        symbol for symbol, quote in verified.quotes.items() if quote.sealed
    } == {"600000.SH", "300001.SZ", "600002.SH"}

    cached = {}
    daily = {candle["ts_code"]: candle for candle in candles}
    valuation = dict.fromkeys(prices, {"circ_mv": 3e9})
    monkeypatch.setattr(
        market, "_read_dataset",
        lambda _source, _day, name, _fetch: SimpleNamespace(
            status="ok", rows=daily if name == "daily" else valuation,
        ),
    )
    monkeypatch.setattr(market, "read_cached_sentiment_sessions", lambda *_: cached)
    monkeypatch.setattr(market, "_fetch_days", lambda *_: len(cached) == 6)
    monkeypatch.setattr(market, "read_industry_directory", lambda *_: MarketIndustryDirectoryRead(
        status="ok", as_of=_DAY, level_one={"bank": "银行"},
        level_two={"city": IndustryLevelTwoRead(
            code="city", name="城商行", parent_code="bank", index_published=True,
        )},
        stocks={
            symbol: StockIndustryDirectoryRow(name=symbol, level_one="bank", level_two="city")
            for symbol in prices
        },
    ))
    state = market._Scan(
        trade_date=_DAY, updated_at=datetime(2026, 12, 2, 18, tzinfo=CHINA_TZ),
        equity_done=True, stock_weekly_pullback_done=True,
    )
    source = SimpleNamespace(key="test")
    market._stock_rows(state, source, days, (), equity)
    assert state.stock_done and not state.limits_done
    assert state.stock_volume_analyzed == 0
    assert not any(row.code == "volume_spike_ma5" for row in state.items)

    cached[_DAY] = verified
    market._stock_rows(state, source, days, (), equity)
    assert not state.limits_done and state.stock_volume_analyzed == 0
    assert not any(row.code == "volume_spike_ma5" for row in state.items)

    for day in days[-6:-1]:
        quotes = verified.quotes.copy()
        if day == days[-6]:
            quotes["600004.SH"] = verified.quotes["600000.SH"]
        cached[day] = replace(verified, trade_date=day, quotes=quotes)
    market._stock_rows(state, source, days, (), equity)
    assert state.limits_done and market._refresh_stock_volume(state, source, days, equity)
    assert state.stock_volume_analyzed == 4
    assert [
        (row.symbol, row.volume_ratio) for row in state.items if row.code == "volume_spike_ma5"
    ] == [("600001.SH", 2.5)]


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


def test_成交量突增检查所有过线行业且保留个股所属行业(monkeypatch):
    source = SimpleNamespace(key="source:1")
    now = datetime(2026, 12, 2, 18, tzinfo=CHINA_TZ)
    days = tuple(_DAY - timedelta(days=index) for index in reversed(range(21)))
    state = market._Scan(
        trade_date=_DAY, updated_at=now, sh_sz_stocks=True, stock_done=True,
        stock_weekly_pullback_done=True, stock_uptrend_context_ready=True, limits_done=True,
    )
    day_key = market._state_key(source, _DAY)
    values = {day_key: state, f"{market._key(source)}:days": [_DAY]}
    directory = MarketIndustryDirectoryRead(status="loading")
    monkeypatch.setattr(market, "refresh_lock", lambda *a, **kw: nullcontext(True))
    monkeypatch.setattr(market, "_read_cache", lambda key, _: values.get(key))

    def write_cache(key, data, _ttl):
        schema = (
            market._VOLUME_TRIGGER_SYMBOLS if key.endswith(":volume-triggers") else market._STATE
        )
        values[key] = schema.validate_json(data)

    monkeypatch.setattr(market, "_write_cache", write_cache)
    monkeypatch.setattr(market, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(market, "beijing_only_boards", lambda *_: set())
    monkeypatch.setattr(market, "read_industry_directory", lambda *_: directory)
    monkeypatch.setattr(market, "shenwan_catalog", lambda *_: {})
    monkeypatch.setattr(market, "refresh_industry_directories", lambda *_: (directory, directory))
    monkeypatch.setattr(market, "_project_volume_stocks", lambda rows, *_: rows)
    prior_triggers = [frozenset()] * 20
    monkeypatch.setattr(market, "_read_prior_volume_triggers", lambda *_: prior_triggers)
    monkeypatch.setattr(market, "read_market_calendar", lambda *_: days)
    monkeypatch.setattr(
        market, "cached_projection", lambda _code, _key, _schema, calculate, **_: calculate(),
    )
    volumes = {
        "600000.SH": (100, 320), "000001.SZ": (400, 400), "600004.SH": (100, 260),
        "600001.SH": (100, 350), "600002.SH": (100, 260), "920001.BJ": (1000, 3500),
        "600005.SH": (100, 250), "600006.SH": (400, 250),
        "600007.SH": (200, 600), "600008.SH": (0, 5000),
    }
    sessions = {
        day: EquityMarketSession(
            day, dict.fromkeys(volumes, 0.01), 0,
            volumes_shares={symbol: sample[day == _DAY] for symbol, sample in volumes.items()},
        )
        for day in days
    }
    limits = {
        day: SimpleNamespace(
            trade_date=day, warning_codes=set(),
            quotes={symbol: SimpleNamespace(sealed=False) for symbol in volumes},
        )
        for day in days
    }
    monkeypatch.setattr(
        market, "read_cached_equity_sessions",
        lambda _source, query: {day: sessions[day] for day in query},
    )
    monkeypatch.setattr(market, "read_cached_sentiment_sessions", lambda *_: limits)
    cap_rows = dict.fromkeys(volumes, {"circ_mv": 3e9})
    valuation_status = "ok"
    daily_rows = dict.fromkeys(volumes, {"open": 10.0, "close": 10.1})
    daily_status = "ok"

    def read_dataset(_source, _day, name, _fetch):
        if name == "daily":
            return SimpleNamespace(status=daily_status, rows=daily_rows)
        return SimpleNamespace(status=valuation_status, rows=cap_rows)

    monkeypatch.setattr(market, "_read_dataset", read_dataset)
    missing = set()
    positions = {"600000.SH": 0.3, "600004.SH": 0.25, "600001.SH": 0.65, "600002.SH": 0.35}

    def read_range(_source, symbol, _day):
        if symbol in missing:
            saved = values[day_key]
            assert len([row for row in saved.items if row.code == "volume_spike_ma5"]) == 4
            raise ValueError("价格历史暂缺")
        return VolumePriceRange(10, 20, positions[symbol])

    monkeypatch.setattr(market, "_read_volume_price_range", read_range)

    def read(*, offset=0, direction="desc"):
        return market.read_market_anomalies(
            _DAY, None, "volume_spike_ma5", None, offset, 1, "qa",
            sort_by="volume_ratio", direction=direction,
        )

    assert market._refresh_session(source, now, days, stocks_only=True)
    pending = read()
    assert pending.total == 0 and pending.volume_industry_scan.status == "pending"
    directory = MarketIndustryDirectoryRead(
        status="ok", as_of=_DAY, level_one={"bank": "银行", "power": "电力", "flat": "煤炭"},
        level_two={
            code: IndustryLevelTwoRead(
                code=code, name=name, parent_code=parent, index_published=True,
            )
            for code, name, parent in (
                ("city", "城商行", "bank"), ("large", "国有大型银行", "bank"),
                ("thermal", "火力发电", "power"), ("mining", "煤炭开采", "flat"),
            )
        },
        stocks={
            symbol: StockIndustryDirectoryRow(name=symbol, level_one=sector, level_two=child)
            for sector, child, members in (
                ("bank", "city", ("600000.SH", "600004.SH", "920001.BJ")),
                ("bank", "large", ("000001.SZ",)),
                ("power", "thermal", ("600001.SH", "600002.SH")),
                ("flat", "mining", ("600005.SH", "600006.SH")),
            )
            for symbol in members
        },
    )
    limits[_DAY].quotes["600001.SH"].sealed = True
    limits[_DAY].quotes["600002.SH"].sealed = True
    limits[days[-2]].warning_codes = {"600000.SH"}
    assert market._refresh_session(source, now, days, stocks_only=True)
    outside_leader = read()
    assert outside_leader.total == 2 and outside_leader.items[0].symbol == "600000.SH"
    assert outside_leader.items[0].volume_industry.name == "银行"
    assert outside_leader.items[0].volume_industry.volume_ratio == approx(980 / 600)
    assert outside_leader.items[0].volume_industry_level_two.name == "城商行"
    assert outside_leader.items[0].volume_industry_level_two.volume_ratio == approx(580 / 200)
    assert outside_leader.items[0].volume_ma20 == 100
    assert outside_leader.items[0].volume_ma5 is None
    assert outside_leader.volume_industry_scan.status == "ready"
    assert outside_leader.volume_industry_scan.leader.name == "火力发电"
    assert outside_leader.volume_industry_scan.market_volume_ratio == approx(2690 / 1500)
    saved_scan = values[day_key].stock_volume_scan
    assert saved_scan.market_volume_ratio is None
    assert [i.name for i in outside_leader.volume_industry_scan.qualifying_industries] == [
        "火力发电", "城商行",
    ]

    values[day_key].stock_volume_scan = None
    limits[_DAY].quotes["600001.SH"].sealed = False
    limits[_DAY].quotes["600002.SH"].sealed = False
    missing.add("600002.SH")
    assert market._refresh_session(source, now, days, stocks_only=True)
    first = read()
    assert first.total == 4 and first.items[0].symbol == "600001.SH"
    assert first.items[0].volume_price_range.position == 0.65
    assert first.volume_industry_scan.price_history_unavailable == 1
    missing_row = read(offset=2).items[0]
    assert missing_row.symbol == "600002.SH" and missing_row.volume_price_range is None
    missing.clear()
    limits.clear()
    assert market._refresh_session(source, now, days, stocks_only=True)
    first = read()
    assert first.total == 4 and first.items[0].symbol == "600001.SH"
    assert first.volume_industry_scan.price_history_unavailable == 0
    leader = first.volume_industry_scan.leader
    assert leader.level == 2 and leader.name == "火力发电"
    assert leader.volume_ratio == approx(610 / 200)
    assert first.volume_industry_scan.qualifying_industries[0] == leader
    next_row = read(offset=1).items[0]
    assert next_row.symbol == "600000.SH" and not next_row.volume_price_is_low
    assert read(offset=2).items[0].symbol == "600002.SH"
    assert read(offset=3).items[0].symbol == "600004.SH"
    assert read(direction="asc").items[0].symbol == "600002.SH"
    by_position = market.read_market_anomalies(
        _DAY, None, "volume_spike_ma5", None, 0, 1, "qa",
        sort_by="volume_price_position", direction="asc",
    )
    assert by_position.items[0].symbol == "600004.SH"
    assert by_position.items[0].model_dump()["volume_price_is_low"] is True
    saved = values[day_key]
    expected = saved.stock_volume_scan.qualifying_industries
    saved.stock_volume_scan.qualifying_industries = None
    original_rows = saved.items
    limits.clear()
    assert market._refresh_session(source, now, days, stocks_only=True)
    assert values[day_key].items == original_rows
    assert read().volume_industry_scan.qualifying_industries == expected

    values[day_key].stock_volume_scan = None
    values[day_key].items = []
    limits.update({
        day: SimpleNamespace(
            trade_date=day, warning_codes=None,
            quotes={symbol: SimpleNamespace(sealed=False) for symbol in volumes},
        )
        for day in days
    })
    recovered_codes = None
    monkeypatch.setattr(
        market, "read_sentiment_warning_codes", lambda _source, _session: recovered_codes,
    )
    assert market._refresh_session(source, now, days, stocks_only=True)
    assert read().total == 0 and read().volume_industry_scan.status == "pending"
    recovered_codes = {"600001.SH"}
    valuation_status = "unavailable"
    assert market._refresh_session(source, now, days, stocks_only=True)
    assert read().total == 0 and read().volume_industry_scan.status == "pending"
    valuation_status = "ok"
    cap_rows["600002.SH"] = {}
    cap_rows["600004.SH"] = {"circ_mv": 3e9 - 1}
    prior_triggers = None
    assert market._refresh_session(source, now, days, stocks_only=True)
    assert read().total == 0 and read().volume_industry_scan.status == "pending"
    trigger_key = market._volume_trigger_key(source, _DAY)
    assert values[trigger_key] == {"600000.SH"}
    prior_triggers = [frozenset({"600000.SH"}), *[frozenset()] * 19]
    assert market._refresh_session(source, now, days, stocks_only=True)
    assert read().total == 0 and read().volume_industry_scan.status == "ready"
    assert values[trigger_key] == {"600000.SH"}

    values[day_key].stock_volume_scan = None
    prior_triggers = [frozenset()] * 20
    assert market._refresh_session(source, now, days, stocks_only=True)
    updated = read()
    assert updated.total == 1 and updated.items[0].symbol == "600000.SH"
    assert updated.items[0].volume_stock.float_market_cap_cny == 3e9
    assert updated.volume_industry_scan.qualifying_industries == expected

    values[day_key].stock_volume_scan = None
    values[day_key].items = []
    daily_status = "unavailable"
    assert market._refresh_session(source, now, days, stocks_only=True)
    assert read().total == 0 and read().volume_industry_scan.status == "pending"
    daily_status = "ok"
    daily_rows["600000.SH"] = {"open": 10.2, "close": 10.1}
    assert market._refresh_session(source, now, days, stocks_only=True)
    assert read().total == 0 and read().volume_industry_scan.status == "ready"
    assert values[trigger_key] == frozenset()

    values[day_key].stock_volume_scan = None
    daily_rows["600000.SH"] = {"open": 10.0, "close": 10.1}
    sessions[_DAY].volumes_shares["000001.SZ"] = 1
    assert market._refresh_session(source, now, days, stocks_only=True)
    second_level_breakout, = read().items
    assert second_level_breakout.symbol == "600000.SH"
    assert second_level_breakout.volume_industry.volume_ratio < 1
    assert second_level_breakout.volume_industry_level_two.volume_ratio == approx(580 / 200)


def test_大盘量比按快照区分前二十日和前五日且缓存隔离(monkeypatch):
    source = SimpleNamespace(key="source:1")
    days = tuple(_DAY - timedelta(days=i) for i in reversed(range(21)))
    sessions = {
        day: SimpleNamespace(volumes_shares={"600000.SH": volume})
        for day, volume in zip(days, [80] * 15 + [160] * 5 + [180], strict=True)
    }
    cache = {}

    def project(name, key, _schema, calculate, **_):
        if (name, key) not in cache:
            cache[name, key] = calculate()
        return cache[name, key]

    monkeypatch.setattr(market, "cached_projection", project)
    monkeypatch.setattr(market, "read_market_calendar", lambda *_: days)
    monkeypatch.setattr(
        market, "read_cached_equity_sessions", lambda _, query: {d: sessions[d] for d in query},
    )
    assert market._read_market_volume_ratio(source, _DAY, 47) == 180 / 160
    assert market._read_market_volume_ratio(source, _DAY) == 1.8
    assert len(cache) == 2
    cache.clear()
    sessions[days[0]].volumes_shares.clear()
    assert market._read_market_volume_ratio(source, _DAY) is None


def test_首次放量回看二十次触发需要四十一日含信号日(monkeypatch):
    days = tuple(_DAY - timedelta(days=i) for i in reversed(range(41)))
    source = SimpleNamespace(key="source:1")
    calls = []

    def collect(state, _source, window, _equity, **_):
        assert window[-1] == state.trade_date and len(window) == 21
        calls.append(window)
        return True

    monkeypatch.setattr(market, "_collect_stock_volume", collect)
    monkeypatch.setattr(market, "_read_cache", lambda *_: None)
    monkeypatch.setattr(market, "_write_cache", lambda *_: None)
    equity = dict.fromkeys(days)
    assert market._read_prior_volume_triggers(source, days[1:], equity) is None
    assert market._read_prior_volume_triggers(source, days, equity) == [frozenset()] * 20
    assert calls == [days[i:i + 21] for i in range(20)]


def test_成交量突增单独回补的历史日期仅在本视图可用(monkeypatch):
    source = SimpleNamespace(key="test")
    old_day = date(2026, 11, 2)
    now = datetime(2026, 12, 2, 18, tzinfo=CHINA_TZ)
    history = market._Scan(
        trade_date=old_day, updated_at=now, sh_sz_stocks=True,
        stock_volume_scan=MarketVolumeIndustryScanRead(status="ready", qualifying_industries=()),
        items=[MarketAnomalyRead(
            symbol="600000.SH", name="样例股票", scope="stock", target="stock",
            code="volume_spike_ma5", window=1, volume_ratio=2.1,
        )],
    )
    live = market._Scan(trade_date=_DAY, updated_at=now, sh_sz_stocks=True, stock_done=True)
    history_key = market._volume_history_key(source)
    persisted = {
        f"{market._key(source)}:days": [_DAY],
        market._state_key(source, _DAY): live,
        f"{history_key}:days": [old_day],
        f"{history_key}:{old_day}": history,
    }
    monkeypatch.setattr(market, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(market, "beijing_only_boards", lambda *_: set())
    monkeypatch.setattr(market, "_read_cache", lambda key, _: persisted.get(key))
    monkeypatch.setattr(market, "_project_volume_stocks", lambda rows, *_: rows)
    monkeypatch.setattr(market, "_read_market_volume_ratio", lambda *_: 1.03)

    def read(day, code=None):
        return market.read_market_anomalies(day, None, code, None, 0, 30, "qa")

    latest = read(None, "volume_spike_ma5")
    assert latest.trade_date == _DAY and latest.trading_days == [_DAY, old_day]
    archived = read(old_day, "volume_spike_ma5")
    assert archived.opportunities_available and archived.total == 1
    assert archived.volume_industry_scan.market_volume_ratio == 1.03
    assert read(None).trading_days == [_DAY]
    assert read(old_day, "sustained_uptrend").status == "unavailable"


def test_成交量突增使用归档信号日指标且跨页排序时空值置后(monkeypatch):
    source = SimpleNamespace(key="test")
    day = date(2026, 12, 7)
    first_day = date(2026, 11, 30)
    days = (date(2026, 12, 1), _DAY, date(2026, 12, 3), date(2026, 12, 4), day)
    high, low, missing = "600000.SH", "600001.SH", "600002.SH"
    state = market._Scan(
        trade_date=day, updated_at=datetime(2026, 12, 7, 18, tzinfo=CHINA_TZ),
        stock_done=True, sh_sz_stocks=True,
        items=[
            MarketAnomalyRead(
                symbol=symbol, name=symbol, scope="stock", target="stock",
                code="volume_spike_ma5", window=1, volume_ratio=ratio, move=0.02,
                volume_stock=MarketVolumeStockRead(float_market_cap_cny=23e9)
                if symbol == high else None,
            )
            for symbol, ratio in ((low, 2.0), (missing, 1.9), (high, 1.5))
        ],
    )
    archive_version = market._READ_RULE_VERSIONS[1]
    values = {
        f"{market._key(source)}:days": [day + timedelta(days=1)],
        f"{market._key(source, archive_version)}:days": [day],
        market._state_key(source, day, archive_version): state,
    }
    monkeypatch.setattr(market, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(market, "beijing_only_boards", lambda *_: set())
    monkeypatch.setattr(market, "_read_cache", lambda key, _: values.get(key))

    def read_calendar(_source, _start, end):
        assert end == day
        return (first_day, *days)

    def read_sessions(_source, requested):
        assert requested == days
        return {
            date: EquityMarketSession(
                date, {high: 0.02, low: -0.01, **({missing: 0} if date != _DAY else {})}, 0,
            )
            for date in requested
        }

    def read_dataset(_source, requested, dataset, _fetch):
        if dataset == "daily":
            assert requested in (first_day, *days)
            high_opens = {first_day: 91, day: 90}
            low_opens = {_DAY: 110, day: 140}
            return SimpleNamespace(status="ok", rows={
                high: {"open": high_opens.get(requested, 102), "close": 100,
                       "low": 80, "high": 105, "previous_close": 100},
                low: {"open": low_opens.get(requested, 97), "close": 100,
                      "low": 95, "high": 145 if requested == day else 115, "previous_close": 100},
                **({missing: {"open": 99, "close": 100, "previous_close": 100}}
                   if requested != first_day else {}),
            })
        assert requested == day and dataset == "daily-basic"
        return SimpleNamespace(status="ok", rows={
            high: {"pe_ttm": 16, "circ_mv": 24e9, "dv_ttm": 0.056, "turnover_rate": 0.04},
            low: {"pe_ttm": -3, "circ_mv": 3e9, "dv_ttm": 0, "turnover_rate": 0.01},
        })

    monkeypatch.setattr(market, "read_market_calendar", read_calendar)
    monkeypatch.setattr(market, "read_cached_equity_sessions", read_sessions)
    monkeypatch.setattr(market, "_read_dataset", read_dataset)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:owner", frozenset({"viewer"}),
    )
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id="owner")
    with TestClient(app) as client:
        url = "/api/v1/market-monitor/anomalies"
        query = {"trade_date": day, "code": "volume_spike_ma5", "limit": 1}
        initial = client.get(url, params=query).json()["items"][0]
        assert initial["symbol"] == low
        assert initial["move"] == 0.02 and initial["volume_stock"]["dividend_yield_ttm"] == 0
        assert initial["volume_stock"]["return_5d"] == approx(0.99**5 - 1)
        assert initial["volume_stock"]["gain_from_low_5d"] == approx(100 / 97 - 1)
        assert initial["volume_stock"]["gain_from_high_5d"] == approx(100 / 110 - 1)
        for column in market._VOLUME_STOCK_SORTS:
            sorted_query = query | {"sort_by": column}
            first = client.get(url, params=sorted_query).json()
            assert first["total"] == 3 and first["items"][0]["symbol"] == high
            assert first["items"][0]["volume_stock"] == {
                "return_5d": approx(1.02**5 - 1), "pe_ttm": 16, "float_market_cap_cny": 23e9,
                "gain_from_low_5d": approx(100 / 91 - 1),
                "gain_from_high_5d": approx(100 / 102 - 1),
                "dividend_yield_ttm": 0.056, "turnover_rate": 0.04,
            }
            last = client.get(url, params=sorted_query | {"offset": 2}).json()["items"][0]
            assert last["symbol"] == missing and not any(last["volume_stock"].values())
            ascending = client.get(url, params=sorted_query | {"direction": "asc"}).json()
            assert ascending["items"][0]["symbol"] == low

        monkeypatch.setattr(market, "_read_dataset", lambda *_: SimpleNamespace(rows={}))
        projected = client.get(url, params=query).json()["items"][0]["volume_stock"]
        assert projected["return_5d"] == approx(0.99**5 - 1) and projected["pe_ttm"] is None
        assert projected["gain_from_low_5d"] is None
        assert projected["gain_from_high_5d"] is None
    assert [row.volume_stock for row in state.items] == [
        None, None, MarketVolumeStockRead(float_market_cap_cny=23e9),
    ]


def test_成交量突增按七项默认优先级排序后分页并保留手动排序(monkeypatch):
    source = SimpleNamespace(key="test")
    state = market._Scan(
        trade_date=_DAY, updated_at=datetime(2026, 12, 2, 18, tzinfo=CHINA_TZ),
        stock_done=True, sh_sz_stocks=True,
    )
    stocks = {}
    for suffix, changes in (
        (0, {"industry": None, "volume": 5.0}),
        (1, {"position": None, "return_5d": 0.9}),
        (2, {}),
        (3, {}),
        (4, {"dividend_yield_ttm": 0.06}),
        (5, {"float_market_cap_cny": 12e9, "dividend_yield_ttm": 0.01}),
        (6, {"move": 0.05, "float_market_cap_cny": 1e9}),
        (7, {"return_5d": 0.07, "move": 0.01}),
        (8, {"position": 0.05, "return_5d": 0.01}),
        (9, {"volume": 4.0, "position": 0.8}),
        (10, {"industry": 2.0, "volume": 2.5}),
    ):
        fields = {
            "industry": 1.8, "volume": 3.0, "position": 0.2, "return_5d": 0.03,
            "move": 0.02, "float_market_cap_cny": 9e9, "dividend_yield_ttm": 0.04,
        } | changes
        symbol = f"600{suffix:03}.SH"
        industry, position = fields["industry"], fields["position"]
        state.items.append(MarketAnomalyRead(
            symbol=symbol, name=symbol, scope="stock", target="stock", code="volume_spike_ma5",
            window=1, move=fields["move"], volume_ratio=fields["volume"],
            volume_industry=MarketVolumeIndustryRead(
                code="primary", name="一级行业", volume_ratio=2.5 if suffix == 0 else 1.1,
                breakout_ratio=0.1, breakout_members=1, analyzed_members=10, total_members=10,
            ),
            volume_industry_level_two=MarketVolumeIndustryRead(
                code=str(industry), name="二级行业", level=2,
                volume_ratio=industry, breakout_ratio=0.1,
                breakout_members=1, analyzed_members=10, total_members=10,
            ) if industry is not None else None,
            volume_price_range=VolumePriceRange(10, 20, position) if position is not None else None,
        ))
        stocks[symbol] = MarketVolumeStockRead(
            return_5d=fields["return_5d"], float_market_cap_cny=fields["float_market_cap_cny"],
            dividend_yield_ttm=fields["dividend_yield_ttm"],
        )
    state.stock_volume_scan = MarketVolumeIndustryScanRead(
        status="ready", leader=state.items[-1].volume_industry_level_two,
    )

    def project_stocks(rows, _source, _day):
        assert len(rows) == len(state.items)
        return [row.model_copy(update={"volume_stock": stocks[row.symbol]}) for row in rows]

    monkeypatch.setattr(market, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(market, "beijing_only_boards", lambda *_: set())
    monkeypatch.setattr(market, "_project_volume_stocks", project_stocks)
    monkeypatch.setattr(market, "_read_market_volume_ratio", lambda *_: 1.02)
    monkeypatch.setattr(market, "_read_cache", lambda key, _: (
        state if key == market._state_key(source, _DAY) else None
    ))

    def read(offset=0, *, sort_by=None):
        return market.read_market_anomalies(
            _DAY, None, "volume_spike_ma5", None, offset, 4, "qa", sort_by=sort_by,
        )

    expected = [10, 9, 8, 7, 6, 5, 4, 2, 3, 1, 0]
    assert [row.symbol for page in (0, 4, 8) for row in read(page).items] == [
        f"600{suffix:03}.SH" for suffix in expected
    ]
    assert [row.symbol for row in read(sort_by="volume_ratio").items] == [
        "600000.SH", "600009.SH", "600008.SH", "600007.SH",
    ]
    assert read(sort_by="industry_volume_ratio").items[0].symbol == "600000.SH"
    assert read(sort_by="industry_level_two_volume_ratio").items[0].symbol == "600010.SH"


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
