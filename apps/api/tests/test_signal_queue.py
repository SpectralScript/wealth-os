"""实盘按账户调度，历史回放和因子计算不得占用实盘进程。"""

from unittest.mock import call, patch

from app.domain.strategy_kernel import FeedError
from app.workers import market_monitor_tasks as tasks
from app.workers.celery_app import SIGNAL_QUEUE, celery_app, settings


def test_实盘定时任务与单户任务独占队列():
    assert SIGNAL_QUEUE != settings.celery_research_queue
    assert SIGNAL_QUEUE != settings.celery_data_queue
    live = {"dividend-auction-check", "update-resonance"}
    for family in ("dividend",):
        name = f"{family}-auction-check"
        live.add(name + "-9")
        slots = {
            (h, m)
            for key in (name, name + "-9")
            for spec in [celery_app.conf.beat_schedule[key]["schedule"]]
            for h in spec.hour
            for m in spec.minute
        }
        assert slots == {
            (8, 40),
            (8, 50),
            (9, 0),
            (9, 2),
            (9, 5),
            (9, 10),
            (9, 12),
            (9, 14),
            (9, 15),
            (9, 16),
            (9, 18),
            (9, 20),
            (9, 22),
            (9, 23),
        }
    inputs = {"dividend-weekly", "recover-resonance"}
    specs = celery_app.conf.beat_schedule
    assert inputs <= specs.keys()
    assert {k for k in specs if k.endswith("-history")} == {"update-dividend-history"}
    assert not any("ddr" in k for k in specs)
    assert {k for k, s in specs.items() if s["task"] == tasks.dispatch_resonance.name} == live
    for key, spec in specs.items():
        options = dict(spec.get("options", {}))
        queue = celery_app.amqp.router.route(options, spec["task"])["queue"].name
        assert (queue == SIGNAL_QUEUE) == (key in live | inputs)
    for task in (
        tasks.dispatch_resonance,
        tasks.update_resonance,
        tasks.update_dividend_weekly,
        tasks.recover_resonance,
    ):
        assert celery_app.amqp.router.route({}, task.name)["queue"].name == SIGNAL_QUEUE
    assert (
        celery_app.amqp.router.route({}, tasks.update_history.name)["queue"].name
        == settings.celery_research_queue
    )


def test_盘前按运行标识分别发布且不延长有效期():
    expires = "2026-12-18T09:14:30+08:00"
    with (
        patch.object(tasks, "_live_ids", return_value=["first", "second"]) as ids,
        patch.object(tasks.update_resonance, "apply_async") as send,
    ):
        # 本地 apply 不传 broker 的到期头，模拟消费者收到的任务上下文。
        tasks.dispatch_resonance.push_request(expires=expires)
        try:
            tasks.dispatch_resonance.run(dividend_only=True)
        finally:
            tasks.dispatch_resonance.pop_request()
    ids.assert_called_once_with(True, False)
    assert send.call_args_list == [
        call(
            kwargs={"identity": identity, "ddr_only": False, "dividend_only": True}, expires=expires
        )
        for identity in ("first", "second")
    ]


def test_单个运行失败不阻断其余独立任务():
    with (
        patch.object(tasks, "_live_ids") as ids,
        patch(
            "app.services.strategy_runtime.tracking.advance",
            side_effect=[RuntimeError("异常账户"), None],
        ) as advance,
    ):
        failed = tasks.update_resonance.apply(kwargs={"identity": "first"}, throw=False)
        assert failed.failed()
        tasks.update_resonance.apply(kwargs={"identity": "second"}, throw=True)
    ids.assert_not_called()
    assert advance.call_args_list == [
        call("first", scheduled_auction=False),
        call("second", scheduled_auction=False),
    ]


def test_收盘检查和盘前重试与页面预告一致():
    from datetime import datetime, timedelta

    from app.core.signal_schedule import next_signal_check

    specs = celery_app.conf.beat_schedule
    slots = []
    for key in (
        "dividend-auction-check",
        "dividend-auction-check-9",
        "dividend-weekly",
        "update-resonance",
    ):
        spec = specs[key]["schedule"]
        assert spec.day_of_week == {1, 2, 3, 4, 5}
        for hour in spec.hour:
            for minute in spec.minute:
                slots.append((hour, minute))
    assert sorted(t for t in slots if t[0] >= 15) == [(h, 10) for h in range(17, 22)]
    now = datetime.fromisoformat("2026-12-18T08:00:00+08:00")
    for hour, minute in sorted(slots):
        now, kind = next_signal_check(now, True)
        assert (now.hour, now.minute) == (hour, minute)
        assert kind == ("auction" if hour < 10 else "close")
        if kind == "auction":
            assert now + timedelta(
                seconds=specs["dividend-auction-check-9"]["options"]["expires"]
            ) < now.replace(hour=9, minute=25)
    assert next_signal_check(now, True)[0].isoformat() == "2026-12-21T08:40:00+08:00"


def test_周目标成功发布后立即刷新实盘并通知历史回放():
    from datetime import datetime

    import pytest

    expires = "2026-12-18T17:30:00+08:00"
    with (
        patch("app.db.session.SessionLocal"),
        patch.object(tasks, "refresh_lock"),
        patch.object(tasks, "now_china", return_value=datetime(2026, 12, 18, 17, 32)),
        patch(
            "app.services.strategy_runtime.dividend.publication.publish",
            side_effect=[1, 0, RuntimeError("行情未齐")],
        ),
        patch.object(tasks.dispatch_resonance, "apply_async") as live,
        patch.object(tasks.update_history, "apply_async") as history,
    ):
        tasks.update_dividend_weekly.push_request(expires=expires)
        try:
            assert tasks.update_dividend_weekly.run() == 1
            live.assert_called_once_with(expires=1200)
            history.assert_called_once_with(kwargs={"kind": "dividend"}, expires=3300)
            assert tasks.update_dividend_weekly.run() == 0
            assert live.call_count == 2
            with pytest.raises(RuntimeError, match="行情未齐"):
                tasks.update_dividend_weekly.run()
            assert live.call_count == 2 and history.call_count == 1
        finally:
            tasks.update_dividend_weekly.pop_request()


def test_回放补齐后通知检查但不重复生成周目标():
    with (
        patch("app.db.session.SessionLocal"),
        patch("app.services.strategy_runtime.daily.publish", side_effect=[1, 0, 2]),
        patch.object(tasks, "recovery_window", return_value=True),
        patch.object(tasks.recover_resonance, "apply_async") as send,
    ):
        assert tasks.update_history.run("dividend") == 1
        assert tasks.update_history.run("dividend") == 0
        assert tasks.update_history.run("auction") == 0
        send.assert_called_once_with(expires=120)


def test_周目标缺失先补发布且竞价和日间不触发补漏():
    from datetime import datetime

    with (
        patch("app.db.session.SessionLocal"),
        patch("app.services.signal_recovery.pending_runs", return_value=None) as pending,
        patch.object(tasks, "now_china") as clock,
        patch.object(tasks.update_dividend_weekly, "apply_async") as publish,
        patch.object(tasks.update_resonance, "apply_async") as advance,
    ):
        for hour, minute in [(9, 15), (10, 0), (17, 5)]:
            clock.return_value = datetime(2026, 12, 18, hour, minute)
            tasks.recover_resonance.run()
        pending.assert_not_called()
        clock.return_value = datetime(2026, 12, 19, 7, 33)
        tasks.recover_resonance.run()
        publish.assert_called_once_with(expires=120)
        advance.assert_not_called()


def test_补漏检查覆盖周末且早于常规定时刷新时优先预告():
    from datetime import datetime

    from app.core.signal_schedule import next_signal_check

    schedule = celery_app.conf.beat_schedule["recover-resonance"]["schedule"]
    assert schedule.minute == set(range(3, 60, 5))
    for now, expected in (
        ("2026-12-18T17:18", "2026-12-18T17:23"),
        ("2026-12-18T18:09", "2026-12-18T18:10"),
        ("2026-12-19T23:59", "2026-12-20T00:03"),
    ):
        moment, kind = next_signal_check(datetime.fromisoformat(now), True, recover=True)
        assert moment.isoformat() == expected + ":00+08:00"
        assert kind == "close"


def test_收盘行情缺失时不缓存不完整数据(monkeypatch):
    from datetime import date
    from hashlib import sha256
    from types import SimpleNamespace

    import pytest

    from app.infrastructure.wealth_quant.series import market as feed
    from app.infrastructure.wealth_quant.series import statements

    current = date.today()
    instance = object.__new__(feed.CloseFeed)
    instance.source = SimpleNamespace(key="test")
    instance.proof = sha256()

    def projection(operation, inputs, schema, read, *, ttl):
        assert ttl == 120
        return read()

    monkeypatch.setattr(statements, "cached_projection", projection)
    monkeypatch.setattr(feed, "cached_projection", projection)
    for endpoint, read in (
        ("daily", instance.rows),
        ("daily_basic", lambda key, **kw: statements.read(instance, key, **kw)),
    ):

        def fetch(key, *, fields, trade_date, **kw):
            row = dict.fromkeys(fields.split(","), 1)
            row.update(ts_code="600000.SH", trade_date=trade_date)
            return SimpleNamespace(batches=[SimpleNamespace(to_pylist=lambda: [row])])

        instance.provider = SimpleNamespace(fetch_native=fetch)
        with pytest.raises(FeedError, match="覆盖不足|缺失"):
            read(endpoint, trade_date=feed.stamp(current))


def test_隔夜周目标延迟至竞价前补齐且不延长竞价截止():
    from datetime import datetime

    with (
        patch("app.db.session.SessionLocal"),
        patch("app.services.signal_recovery.pending_runs", side_effect=[None, [("run", 2)]]),
        patch.object(tasks, "now_china") as clock,
        patch.object(tasks.update_dividend_weekly, "apply_async") as publish,
        patch.object(tasks.update_resonance, "apply_async") as advance,
        patch.object(tasks, "refresh_lock"),
        patch("app.services.strategy_runtime.dividend.publication.publish", return_value=1),
        patch.object(tasks.dispatch_resonance, "apply_async") as dispatch,
        patch.object(tasks.update_history, "apply_async"),
    ):
        clock.return_value = datetime(2026, 12, 21, 9, 3)
        tasks.recover_resonance.run()
        publish.assert_called_once_with(expires=120)
        tasks.update_dividend_weekly.run()
        dispatch.assert_called_once_with(
            kwargs={"dividend_only": True}, expires=datetime(2026, 12, 21, 9, 25)
        )
        tasks.recover_resonance.run()
        advance.assert_not_called()
        clock.return_value = datetime(2026, 12, 21, 9, 25)
        tasks.update_dividend_weekly.run()
        assert dispatch.call_count == 1


def test_按收盘日周版本及确认账本定位落后项目():
    from datetime import date
    from types import SimpleNamespace
    from unittest.mock import Mock

    from app.services import signal_recovery as recovery

    friday = date(2026, 12, 18)
    feed = SimpleNamespace(days=[friday, date(2026, 12, 21)], source=SimpleNamespace(key="source"))
    base = dict(
        days=[{"day": str(friday)}],
        target_day=str(friday),
        target_version="v1",
        div_source="source",
        basis={"posting": "confirmed"},
    )
    changes = {
        "healthy": {},
        "lag": dict(days=[{"day": "2026-12-17"}]),
        "version": dict(target_version="v0"),
        "source": dict(div_source="stale"),
        "ledger": dict(basis={"posting": "old"}),
        "manual": dict(review_changes=True, error="等待人工核对"),
        "paused": dict(paused=True, error="暂停中"),
    }
    db = Mock()
    db.scalars.return_value = [
        SimpleNamespace(id=k, account_id=k, version=3, state=base | v) for k, v in changes.items()
    ]
    db.scalar.side_effect = [None, "v1"]
    with (
        patch.object(recovery, "market_data_cutoff", return_value=date(2026, 12, 20)),
        patch.object(recovery, "CloseFeed", return_value=feed),
        patch.object(recovery, "latest_posting", return_value=SimpleNamespace(id="confirmed")),
    ):
        assert recovery.pending_runs(db) is None
        assert recovery.pending_runs(db) == [(k, 3) for k in ("lag", "version", "source", "ledger")]


def test_日程按北京时间区分计划截止与后续检查():
    from datetime import datetime

    from app.core.signal_schedule import signal_schedule

    events = signal_schedule(
        datetime.fromisoformat("2026-12-18T01:18:00Z"),
        True,
        verified=True,
        due="2026-12-18",
    )
    assert [(at.strftime("%H:%M"), kind) for at, kind in events[:3]] == [
        ("09:25", "cutoff"),
        ("17:10", "weekly"),
        ("18:10", "close"),
    ]
    assert {at.day for at, _ in events} == {18, 21, 22}
    assert sum(kind == "cutoff" for _, kind in events) == 1
    assert any(at.day == 21 and kind == "auction" for at, kind in events)
    warning = signal_schedule(
        datetime(2026, 12, 18, 9, 1), True, verified=True, warning_review=True
    )
    assert warning[0][1] == "warning" and warning[0][0].minute == 20
    retry = signal_schedule(datetime(2026, 12, 19, 18, 11), False, recover=True)
    assert retry[0][1] == "recovery" and retry[0][0].minute == 13
    assert {kind for _, kind in retry} == {"recovery", "weekly", "close"}
