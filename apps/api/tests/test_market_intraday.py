from datetime import datetime
from types import SimpleNamespace

from app.core.time import CHINA_TZ
from app.infrastructure.wealth_quant import market_intraday


def test_只在当前采集分钟投递盘中任务且保留错过时点(monkeypatch):
    now = datetime(2026, 11, 27, 11, 30, 10, tzinfo=CHINA_TZ)
    monkeypatch.setattr(market_intraday, "now_china", lambda: now)
    monkeypatch.setattr(market_intraday, "_enabled_source", lambda: SimpleNamespace(key="test"))
    monkeypatch.setattr(market_intraday, "_calendar", lambda *_: (now.date(),))
    monkeypatch.setattr(market_intraday, "_cache", lambda: SimpleNamespace(exists=lambda _: False))
    monkeypatch.setattr(market_intraday, "_read_cache", lambda *_: None)

    result, capture = market_intraday.read_market_intraday()

    assert capture
    assert result.status == "ready"
    assert [(row.slot, row.status) for row in result.checkpoints] == [
        ("10:00", "missing"),
        ("11:30", "awaiting"),
        ("14:30", "awaiting"),
    ]
    assert all(row.point is None for row in result.checkpoints)


def test_休市日不会采集或返回昨日的临时观测(monkeypatch):
    now = datetime(2026, 11, 28, 10, 0, tzinfo=CHINA_TZ)
    monkeypatch.setattr(market_intraday, "now_china", lambda: now)
    monkeypatch.setattr(market_intraday, "_enabled_source", lambda: SimpleNamespace(key="test"))
    monkeypatch.setattr(market_intraday, "_calendar", lambda *_: (now.date().replace(day=27),))

    result, capture = market_intraday.read_market_intraday()

    assert not capture
    assert result.trade_date == now.date()
    assert result.status == "closed"
    assert all(row.status == "closed" and row.point is None for row in result.checkpoints)


def test_三次盘中采集沿用研究队列的独立任务(monkeypatch):
    from app.workers import market_monitor_tasks
    from app.workers.celery_app import celery_app

    calls = []
    monkeypatch.setattr(
        market_monitor_tasks, "refresh_market_intraday", lambda: calls.append("intraday")
    )
    market_monitor_tasks.record_market_intraday.run()

    schedule = celery_app.conf.beat_schedule
    assert calls == ["intraday"]
    for slot in ("1000", "1130", "1430"):
        assert (
            schedule[f"record-market-intraday-{slot}"]["task"]
            == market_monitor_tasks.record_market_intraday.name
        )
