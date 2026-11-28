from datetime import date, timedelta
from math import log, log1p
from types import SimpleNamespace

import pytest
from wealth_quant.features.market_environment import (
    BenchmarkState,
    EnvironmentEvidence,
    classify_market_environment,
)
from wealth_quant.features.market_regime_v5 import evaluate_regime_v5

from app.infrastructure.wealth_quant import market_environment, market_regime_v5
from app.schemas.market_environment import (
    MarketEnvironmentEvidenceRead,
    MarketEnvironmentRead,
    MarketEnvironmentStateRead,
    MarketResearchRouteRead,
    MarketTransitionRead,
)
from app.schemas.market_monitor import MarketMonitorBar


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
        route=MarketResearchRouteRead(mode="research", candidates=("C",), allowed=("C",)),
        evidence=evidence,
        risk_triggers=(),
    )
    return MarketEnvironmentRead(status="ok", trade_date=target, state=state)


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
    m = result.measurements
    assert m.trend_rate20 == 0.01 and m.r2_20 == 0.6
    assert m.log_slope20 == log1p(0.01)
    assert m.benchmark_overnight_return + m.benchmark_intraday_return == pytest.approx(log(1.10))
    assert m.drawdown_percentile is None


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
    assert observed == [previous, day]
    assert market_regime_v5.read_local_regime("000001.SZ", day).state is None


def test_日内快照待刷新时保留分类并暂停路由(monkeypatch):
    snapshot = _snapshot()
    assert snapshot.state is not None
    state = snapshot.state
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
    assert response.state.route.mode == "pending"
    assert response.state.route.allowed == ()
    assert state.route.allowed == ("C",)
    assert any(key.endswith(f"{target}:fresh") for key in keys)


def test_缓存尚有效时同日新风险也直接否决研究路由(monkeypatch):
    snapshot = _snapshot()
    state = snapshot.state
    assert state is not None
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
        update={"state": state.model_copy(update={"transition": transition})}
    )
    monkeypatch.setattr(market_environment, "_enabled_source", lambda: SimpleNamespace(key="test"))
    monkeypatch.setattr(market_environment, "market_data_cutoff", lambda: snapshot.trade_date)
    monkeypatch.setattr(market_environment, "_read_cache", lambda key, schema: snapshot)
    monkeypatch.setattr(
        market_environment,
        "_cache",
        lambda: SimpleNamespace(exists=lambda key: key.endswith(":fresh")),
    )
    veto = SimpleNamespace(status="veto", triggers=("limit_down",))
    monkeypatch.setattr(market_environment, "_risk_point", lambda *_: (veto, False))

    response, refresh = market_environment.read_market_environment()

    assert refresh is False
    assert response.state is not None and response.state.market == "M4"
    assert response.state.route.mode == "blocked" and response.state.route.allowed == ()
    assert response.state.risk_triggers == ("limit_down",)
    assert response.state.transition is not None and response.state.transition.risk_override
    assert response.state.transition.candidate_days == 1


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


def test_收盘评分收紧策略许可且风险更新不改写分数(monkeypatch):
    from wealth_quant.features.market_opportunity import simulate_market_opportunities

    snapshot = _snapshot()
    assert snapshot.state is not None
    initial = snapshot.state.model_copy(
        update={
            "market": "M2",
            "route": MarketResearchRouteRead(
                mode="research",
                candidates=("A", "B", "E"),
                allowed=("A", "B", "E"),
            ),
        }
    )
    metrics = simulate_market_opportunities("M2", "ferment", "normal", "missing").metrics
    scored = market_environment._score_opportunities(initial, metrics)
    assert scored.opportunities is not None and scored.opportunities.source == "close"
    assert scored.route.allowed == ("A", "B")
    assert scored.opportunities.rows[-1].missing_core == ("event_surprise",)

    point = SimpleNamespace(status="veto", triggers=("limit_down",))
    monkeypatch.setattr(market_environment, "_risk_point", lambda *_: (point, False))
    result = market_environment._apply_live_risk(
        snapshot.model_copy(update={"state": scored}),
        SimpleNamespace(key="test"),
        date(2026, 11, 27),
    )
    assert result.state is not None and result.state.opportunities is not None
    assert result.state.route.allowed == ()
    assert result.state.route.directives == ("OBSERVE_ONLY",)
    assert all(row.status == "veto" for row in result.state.opportunities.rows)
    assert [row.score for row in result.state.opportunities.rows] == [
        row.score for row in scored.opportunities.rows
    ]
