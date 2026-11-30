from datetime import date, timedelta
from math import exp, log, log1p
from types import SimpleNamespace

import pytest
from wealth_quant.features.market_environment import (
    BenchmarkState,
    EnvironmentEvidence,
    classify_market_environment,
)
from wealth_quant.features.market_regime_v5 import evaluate_regime_v5

from app.domain.strategy_routing import market_blocker
from app.infrastructure.wealth_quant import (
    market_environment,
    market_regime_v5,
    recovery_context,
    strategy_history_context,
)
from app.infrastructure.wealth_quant.research_market import routing_market_facts
from app.schemas.market_environment import (
    MarketEnvironmentEvidenceRead,
    MarketEnvironmentRead,
    MarketEnvironmentStateRead,
    MarketTransitionRead,
)
from app.schemas.market_monitor import MarketMonitorBar
from app.schemas.market_regime_v5 import ScopedRegimeRead


def _snapshot() -> MarketEnvironmentRead:
    target = date(2026, 11, 27)
    evidence = MarketEnvironmentEvidenceRead(
        return60=None,
        return120=None,
        return250=None,
        slope5=None,
        slope20=None,
        slope60=None,
        r2_20=None,
        er20=None,
        breadth20=None,
        breadth60=None,
        advance_ratio5=None,
        breadth_change5=None,
        high_low_balance20=None,
        vr20=None,
        rising_industry_ratio=None,
        covered_industries=0,
        leaders=(),
    )
    state = MarketEnvironmentStateRead(
        market="M4",
        long_term="down",
        swing="rebound",
        sentiment="repair",
        risk="normal",
        reason="confirmed",
        missing=(),
        matches=("M4",),
        evidence=evidence,
        risk_triggers=(),
    )
    return MarketEnvironmentRead(status="ok", trade_date=target, state=state)


def test_修复适配用同日大盘和行业证据且只读所选行业残差(monkeypatch):
    snapshot = _snapshot()
    day = snapshot.trade_date
    assert day
    evidence = EnvironmentEvidence(benchmark=BenchmarkState(slope60=0.002))
    native, _ = evaluate_regime_v5(
        evidence,
        classify_market_environment(evidence),
        trade_date=day,
        previous_trade_date=None,
        previous=None,
    )
    regime = market_regime_v5.project_regime(native, evidence, None, None, {}, (day,))
    sector = ScopedRegimeRead(
        symbol="801080.SI",
        name="电子",
        labels=("M4",),
        trend_rate20=-0.01,
        absolute_return20=-0.11,
        relative_log_return20=-0.04,
    )
    assert regime.dimensions
    regime = regime.model_copy(
        update={
            "market": "M2",
            "transition": "stable",
            "sectors": (sector,),
            "dimensions": regime.dimensions.model_copy(update={"risk": "normal"}),
            "measurements": regime.measurements.model_copy(update={"drawdown60": -0.02}),
        }
    )
    snapshot = snapshot.model_copy(update={"regime_v5": regime})
    calls = []

    def residual(symbol, target):
        calls.append((symbol, target))
        return 0.013

    monkeypatch.setattr(recovery_context, "_industry_residual", residual)
    result = recovery_context.project_recovery_context(snapshot)
    assert result.market.scenario == "bull_trend"
    assert result.industries[0].decision.d2 == "priority"
    assert result.industries[0].decision.scenario == "isolated_selloff"
    assert calls == []
    detail = recovery_context.project_recovery_context(snapshot, sector.symbol)
    assert detail.industries[0].residual10 == 0.013 and calls == [(sector.symbol, day)]
    loading = recovery_context.project_recovery_context(
        snapshot.model_copy(update={"status": "loading"})
    )
    assert loading.market.scenario == "unclassified"


def test_V5同日快照映射真实指标且缺少历史时保持留空():
    day = date(2026, 11, 27)
    previous = day - timedelta(days=1)
    evidence = EnvironmentEvidence(benchmark=BenchmarkState(slope20=0.01, r2_20=0.6))
    regime, _ = evaluate_regime_v5(
        evidence,
        classify_market_environment(evidence),
        trade_date=day,
        previous_trade_date=previous,
        previous=None,
    )
    bars = {
        previous: MarketMonitorBar(
            trade_date=previous,
            open=98,
            high=101,
            low=98,
            close=100,
            previous_close=98,
            volume=None,
        ),
        day: MarketMonitorBar(
            trade_date=day, open=105, high=112, low=104, close=110, previous_close=100, volume=None
        ),
    }
    result = market_regime_v5.project_regime(regime, evidence, None, None, bars, (previous, day))
    assert result.market == "M0"
    assert result.dimensions is not None
    assert result.dimensions.direction == result.dimensions.risk == "unknown"
    assert result.rotation.expected_industries == 31
    assert result.indicator_readings is not None
    assert result.indicator_readings.trend20 == "steady_up"
    assert result.indicator_readings.trend60 == "unknown"
    m = result.measurements
    assert m.trend_rate20 == 0.01 and m.r2_20 == 0.6
    assert m.log_slope20 == log1p(0.01)
    assert m.benchmark_overnight_return + m.benchmark_intraday_return == pytest.approx(log(1.10))
    assert m.benchmark_close_return == pytest.approx(log(1.10))
    assert m.benchmark_close_return20 is None
    assert m.drawdown_percentile is None
    assert result.rules["M1"]["trend20"].passed is True
    assert result.rules["M1"]["trend60"].observed is None
    assert result.rules["M6"]["risk_veto"].passed is None


def test_证券只读取同日已核验复权收益并保留未知(monkeypatch):
    day = date(2026, 11, 27)
    previous = day - timedelta(days=1)
    monkeypatch.setattr(market_regime_v5, "_enabled_source", lambda: SimpleNamespace(key="test"))
    monkeypatch.setattr(
        market_regime_v5, "read_equal_history", lambda _: SimpleNamespace(dates=(previous, day))
    )
    observed = []

    def read(_source, days):
        observed.extend(days)
        return {day: SimpleNamespace(returns={"600000.SH": 0.03})}

    monkeypatch.setattr(market_regime_v5, "read_cached_equity_sessions", read)
    local = market_regime_v5.read_local_regime("600000.SH", day)
    assert local.trade_date == day and local.state is not None and local.state.labels == ("M0",)
    assert local.state.rules["M2"]["trend20"].passed is None
    assert observed == [previous, day]
    assert market_regime_v5.read_local_regime("000001.SZ", day).state is None


def test_场内基金按当日参考昨收判定且缺少末日行情时留空(monkeypatch):
    days = tuple(date(2025, 1, 1) + timedelta(days=i) for i in range(82))
    target = days[-1]
    source = SimpleNamespace(key="sample")
    monkeypatch.setattr(market_regime_v5, "_enabled_source", lambda: source)
    monkeypatch.setattr(
        market_regime_v5, "read_equal_history", lambda _: SimpleNamespace(dates=days)
    )
    rows = [SimpleNamespace(trade_date=day, close=10.01, previous_close=10.0) for day in days]

    def read(symbol, kind, start, end, data_source):
        assert (symbol, kind, start, end, data_source) == (
            "510300.SH",
            "fund",
            days[0],
            target,
            source,
        )
        return SimpleNamespace(rows=rows, status="ok")

    monkeypatch.setattr(market_regime_v5, "_market_series", read)
    result = market_regime_v5.read_local_regime("510300.SH", target, kind="fund")
    assert result.kind == "fund" and result.status == "ok"
    assert result.state is not None and result.state.labels == ("M2",)
    assert result.state.rules["M2"]["trend60"].observed == pytest.approx(0.001)
    rows.pop()
    missing = market_regime_v5.read_local_regime("510300.SH", target, kind="fund")
    assert missing.status == "empty" and missing.state is None


def test_市场历史图表覆盖同一窗口的拟合优度和收益分解(monkeypatch):
    days = tuple(date(2025, 1, 1) + timedelta(days=i) for i in range(66))
    target = days[-1]
    rows = [
        SimpleNamespace(
            trade_date=day,
            open=99 * exp(i * 0.002),
            close=100 * exp(i * 0.002),
            previous_close=100 * exp((i - 1) * 0.002),
            high=102 * exp(i * 0.002),
            low=98 * exp(i * 0.002),
        )
        for i, day in enumerate(days)
    ]
    samples = [SimpleNamespace(trade_date=day, return_ratio=exp(-0.003) - 1) for day in days]
    context = strategy_history_context
    monkeypatch.setattr(context, "read_market_breadth", lambda: (SimpleNamespace(rows=[]), False))
    monkeypatch.setattr(context, "read_equal_history", lambda _: SimpleNamespace(samples=samples))
    monkeypatch.setattr(context, "_market_series", lambda *_: SimpleNamespace(rows=rows))
    monkeypatch.setattr(context, "read_cached_equity_sessions", lambda *_: {})
    monkeypatch.setattr(context, "read_cached_sentiment_sessions", lambda *_: {})
    monkeypatch.setattr(context, "market_risk_series", lambda *_, **__: ())

    [point] = context._market_context(SimpleNamespace(key="sample"), days, target, target)
    assert point.date == target
    assert point.values["r2_60"] == pytest.approx(1)
    assert point.values["closeReturn"] == pytest.approx(0.002)
    assert point.values["closeReturn20"] == pytest.approx(0.04)
    assert point.values["overnight20"] + point.values["intraday20"] == pytest.approx(0.04)


def test_日内快照待刷新时保留分类并暂停路由(monkeypatch):
    snapshot = _snapshot()
    assert snapshot.state is not None
    target = snapshot.trade_date
    keys = []
    monkeypatch.setattr(market_environment, "_enabled_source", lambda: SimpleNamespace(key="test"))
    monkeypatch.setattr(market_environment, "market_data_cutoff", lambda: target)
    monkeypatch.setattr(market_environment, "_read_cache", lambda key, schema: snapshot)
    monkeypatch.setattr(
        market_environment, "_cache", lambda: SimpleNamespace(exists=lambda key: keys.append(key))
    )

    monkeypatch.setattr(market_environment, "_risk_point", lambda *_: (None, False))
    response, refresh = market_environment.read_market_environment()

    assert refresh is True
    assert response.status == "loading"
    assert response.trade_date == target
    assert response.state is not None and response.state.market == "M4"
    assert market_blocker(routing_market_facts(response)) == "market_data"
    assert "route" not in response.state.model_dump()
    assert "opportunities" not in response.state.model_dump()
    assert any(key.endswith(f"{target}:fresh") for key in keys)


def test_缓存尚有效时同日新风险也直接否决研究路由(monkeypatch):
    snapshot = _snapshot()
    state = snapshot.state
    assert state is not None
    target = date(2026, 11, 27)
    evidence = EnvironmentEvidence(benchmark=BenchmarkState(), risk="normal")
    regime, _ = evaluate_regime_v5(
        evidence,
        classify_market_environment(evidence),
        trade_date=target,
        previous_trade_date=None,
        previous=None,
    )
    transition = MarketTransitionRead(
        version="test",
        daily="M1",
        previous="M4",
        candidate="M1",
        candidate_days=1,
        confirmation_days=3,
        broad_exit_breadth20=0.50,
        broad_entry_breadth20=0.60,
        reason="confirming",
        risk_override=False,
    )
    snapshot = snapshot.model_copy(
        update={
            "state": state.model_copy(update={"transition": transition}),
            "regime_v5": market_regime_v5.project_regime(
                regime, evidence, None, None, {}, (target,)
            ),
        }
    )
    monkeypatch.setattr(market_environment, "_enabled_source", lambda: SimpleNamespace(key="test"))
    monkeypatch.setattr(market_environment, "market_data_cutoff", lambda: snapshot.trade_date)
    monkeypatch.setattr(market_environment, "_read_cache", lambda key, schema: snapshot)
    monkeypatch.setattr(
        market_environment,
        "_cache",
        lambda: SimpleNamespace(exists=lambda key: key.endswith(":fresh")),
    )
    veto = SimpleNamespace(
        status="veto",
        triggers=("limit_down",),
        stocks=SimpleNamespace(limit_down_ratio=0.08, correlation20=0.7),
        index=SimpleNamespace(
            drawdowns={60: -0.18}, drawdown_percentile=0.92, volatility_percentile=0.88
        ),
    )
    monkeypatch.setattr(market_environment, "_risk_point", lambda *_: (veto, False))

    response, refresh = market_environment.read_market_environment()

    assert refresh is False
    assert response.state is not None and response.state.market == "M4"
    facts = routing_market_facts(response)
    assert facts.market == "M6"
    assert market_blocker(facts) == "market_risk"
    assert response.state.risk_triggers == ("limit_down",)
    assert response.state.transition is not None and response.state.transition.risk_override
    assert response.state.transition.candidate_days == 1
    assert response.regime_v5 and response.regime_v5.dimensions
    assert response.regime_v5.dimensions.risk == facts.risk == "veto"
    assert response.regime_v5.rules["M6"]["risk_veto"].passed is True
    assert response.regime_v5.measurements.limit_down_ratio == 0.08
    assert response.regime_v5.indicator_readings
    assert response.regime_v5.indicator_readings.stress == "both"


def test_盘后任务通过既有研究队列登记分类(monkeypatch):
    from app.workers import market_monitor_tasks
    from app.workers.celery_app import celery_app

    calls = []
    monkeypatch.setattr(
        market_monitor_tasks, "refresh_market_environment", lambda **options: calls.append(options)
    )
    market_monitor_tasks.record_market_close_state.run()

    schedule = celery_app.conf.beat_schedule["record-market-close-state"]
    assert schedule["task"] == market_monitor_tasks.record_market_close_state.name
    assert schedule["options"]["queue"] == celery_app.conf.task_default_queue
    assert calls == [{"scheduled": True}]


def test_宽基监测按各日以前的权重截面选择成分(monkeypatch):
    from app.infrastructure.wealth_quant import recovery_monitor

    previous, first, new, last = (
        date(2026, 10, 30),
        date(2026, 11, 2),
        date(2026, 11, 30),
        date(2026, 12, 1),
    )

    def snapshot(_source, code, day):
        assert code == "000905.SH"
        return (new, {"000002.SZ": 100.0}) if day >= new else (previous, {"000001.SZ": 100.0})

    monkeypatch.setattr(recovery_monitor, "theme_membership_snapshot", snapshot)
    memberships, as_of = recovery_monitor._memberships(None, (first, new, last), "000905.SH")
    assert memberships == {first: ("000001.SZ",), new: ("000002.SZ",), last: ("000002.SZ",)}
    assert as_of == new
