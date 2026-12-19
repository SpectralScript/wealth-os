from contextlib import nullcontext
from datetime import date, datetime, time, timedelta
from math import log
from types import SimpleNamespace

from fastapi.testclient import TestClient
from wealth_quant.data.market.equity_session import EquityMarketSession
from wealth_quant.features.market_box_breakout import measure_box_breakout
from wealth_quant.features.market_rebound import measure_downtrend_rebound

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.v1.auth import get_current_user
from app.application.source_control_contracts import CatalogPrincipal
from app.core.time import CHINA_TZ
from app.infrastructure.wealth_quant import market_anomalies as market
from app.infrastructure.wealth_quant import market_uptrend_evaluation as evaluation
from app.main import create_app
from app.schemas.market_anomalies import MarketAnomalyRead


def test_评估需要市场读取权限且未启用来源时不读取缓存(monkeypatch):
    monkeypatch.setattr(evaluation, "enabled_tushare_source", lambda: None)

    def read_cache(*_args):
        raise AssertionError("数据源未启用时不应读取评估缓存")

    monkeypatch.setattr(evaluation, "_read_cache", read_cache)
    app = create_app()
    url = "/api/v1/market-monitor/anomalies/uptrend-evaluation"
    with TestClient(app) as client:
        assert client.get(url).status_code == 401
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:guest", frozenset({"guest"})
        )
        assert client.get(url).status_code == 403
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:viewer", frozenset({"viewer"})
        )
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id="viewer")
        response = client.get(url)
        assert response.status_code == 200
        assert response.json()["status"] == "unconfigured"


def test_仅统计按时归档的信号并在同日行情补齐后更新评估(monkeypatch):
    start = date(2026, 9, 1)
    days = tuple(
        day for offset in range(75) if (day := start + timedelta(days=offset)).weekday() < 5
    )

    def at(day, hour):
        return datetime.combine(day, time(hour), CHINA_TZ)

    source = SimpleNamespace(key="uptrend-source")
    monkeypatch.setattr(evaluation, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(evaluation, "now_china", lambda: at(days[-1], 18))
    monkeypatch.setattr(evaluation, "read_market_calendar", lambda *_: days)
    monkeypatch.setattr(evaluation, "refresh_lock", lambda *_args, **_kwargs: nullcontext(True))
    sessions = {day: EquityMarketSession(day, {"600000.SH": 0.003}, 0) for day in days}
    missing = sessions.pop(days[0])
    monkeypatch.setattr(
        evaluation,
        "read_cached_equity_sessions",
        lambda _source, query: {day: sessions[day] for day in query if day in sessions},
    )
    stock = MarketAnomalyRead(
        symbol="600000.SH",
        name="稳涨样本",
        scope="stock",
        target="stock",
        code="sustained_uptrend",
        window=21,
        move=0.08,
        uptrend_stage="confirmed",
    )
    early = stock.model_copy(update={"code": "early_steady_uptrend", "window": 14})
    previous_early = early.model_copy(update={"symbol": "600001.SH"})
    box = measure_box_breakout([log(100)] * 60 + [log(101)])
    assert box is not None
    breakout = stock.model_copy(
        update={
            "code": "range_turn_up",
            "window": 1,
            "box_breakout": box,
            "breakout_date": days[-1],
        }
    )
    previous_breakout = breakout.model_copy(update={"breakout_date": days[-2]})
    decline = [-0.004 * index for index in range(65)]
    recovery = measure_downtrend_rebound(decline + [decline[-1] + 0.03])
    assert recovery is not None
    rebound = stock.model_copy(
        update={
            "code": "downtrend_rebound",
            "rebound": recovery,
            "rebound_date": days[-1],
            "rebound_low_date": days[-2],
        }
    )
    archives = {
        market._state_key(source, day, version): market._Scan(
            trade_date=day,
            updated_at=last_update,
            stock_scanned_at=published,
            stock_done=True,
            sh_sz_stocks=True,
            items=items,
        )
        for day, version, published, last_update, items in (
            (
                days[0],
                evaluation.STEADY_UPTREND_RULE_VERSION,
                at(days[0], 17),
                at(days[1], 16),
                [stock],
            ),
            (days[1], evaluation.RULE_VERSION, at(days[2], 15), at(days[2], 15), [stock, early]),
            (days[-2], 17, at(days[-2], 17), at(days[-2], 17), [previous_early, previous_breakout]),
            (
                days[-1],
                evaluation.RULE_VERSION,
                at(days[-1], 17),
                at(days[-1], 17),
                [stock, early, breakout, rebound],
            ),
        )
    }
    report_key = evaluation._report_key(source)
    cache = archives.copy()
    writes = []

    def save(key, content, _seconds):
        assert key == report_key
        report = evaluation._REPORT.validate_json(content)
        cache[key] = report
        writes.append(report)

    monkeypatch.setattr(evaluation, "_read_cache", lambda key, _schema: cache.get(key))
    monkeypatch.setattr(
        evaluation,
        "read_cache_batch",
        lambda keys, _schema: {key: archives[key] for key in keys if key in archives},
    )
    monkeypatch.setattr(evaluation, "_write_cache", save)

    evaluation.refresh_market_uptrend_evaluation()
    report = evaluation.read_market_uptrend_evaluation()
    assert report.status == "ready"
    assert report.as_of == days[-1]
    assert report.available_sessions == len(days) - 1
    assert report.archived_sessions == 3
    first = report.recorded[0]
    assert (first.events, first.mature, first.observed) == (2, 1, 1)
    assert report.early is not None and report.early.archived_sessions == 2
    assert (report.early.recorded[0].events, report.early.recorded[0].mature) == (2, 0)
    assert report.breakout is not None and report.breakout.archived_sessions == 1
    assert (report.breakout.recorded[0].events, report.breakout.recorded[0].mature) == (1, 0)
    assert report.rebound is not None and report.rebound.archived_sessions == 1
    assert report.rebound.rule_version == evaluation.REBOUND_RULE_VERSION
    assert report.rebound.recent_window_from == days[0]
    assert {row.horizon for row in report.rebound.recent_replay} == {5, 10, 20}
    assert (report.rebound.recorded[0].events, report.rebound.recorded[0].mature) == (1, 0)

    evaluation.refresh_market_uptrend_evaluation()
    assert len(writes) == 1
    sessions[missing.trade_date] = missing
    evaluation.refresh_market_uptrend_evaluation()
    assert len(writes) == 2
    assert writes[-1].available_sessions == len(days)
    evaluation.refresh_market_uptrend_evaluation()
    assert len(writes) == 2
