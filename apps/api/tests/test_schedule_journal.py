"""计划时点与单户真实执行回执相互独立。"""

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1 import resonance
from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models import ResonanceRun, User
from app.services import signal_journal
from app.workers import market_monitor_tasks as tasks
from app.workers.celery_app import celery_app

pytest_plugins = ["tests.test_program_run_execution"]


def test_分发延迟和失败保留原时点且只读本人实盘(database, monkeypatch):
    def stamp(clock):
        return datetime.fromisoformat("2026-12-18T" + clock + "+08:00")

    now = stamp("09:14:03")
    factory = sessionmaker(bind=database)
    monkeypatch.setattr("app.db.session.SessionLocal", factory)
    for module in ("app.core.time", "app.services.signal_journal", "app.api.v1.resonance"):
        monkeypatch.setattr(module + ".now_china", lambda: now)
    with factory() as db:
        db.add(
            ResonanceRun(
                id="run",
                owner="alice",
                mode="live",
                strategy="DIV-G4-C",
                created_at=stamp("09:10:01"),
                state={
                    "due": "2026-12-18",
                    "days": [{"auction_recorded": stamp("09:12:30").isoformat()}],
                },
            )
        )
        db.commit()
    task = celery_app.conf.beat_schedule["dividend-auction-check-9"]
    slot = task["kwargs"]["slot"]()
    with (
        patch.object(tasks, "_live_ids", return_value=["run"]),
        patch.object(tasks.update_resonance, "apply_async") as send,
    ):
        tasks.dispatch_resonance.run(dividend_only=True, slot=slot)
        args = send.call_args.kwargs["kwargs"]
    now = stamp("09:15:04")
    with patch(
        "app.services.strategy_runtime.tracking.advance",
        return_value=("skipped", "已核验，无需重试"),
    ):
        tasks.update_resonance.run(**args)
    tasks.signal_revoked(
        request=SimpleNamespace(
            task=tasks.update_resonance.name,
            kwargs=dict(identity="run", slot=task["kwargs"]["slot"]()),
        ),
        expired=True,
        terminated=False,
    )
    now = stamp("09:16:01")
    with patch(
        "app.services.strategy_runtime.tracking.advance", return_value=("success", "检查完成")
    ):
        tasks.update_resonance.run(identity="run", slot=task["kwargs"]["slot"]())
    app = FastAPI()
    app.include_router(resonance.router)

    def session():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = session
    app.dependency_overrides[get_current_user] = lambda: User(id="alice")
    now = stamp("09:26:00")
    with TestClient(app) as client:
        url = "/resonance/schedule?identity=run&day=2026-12-18"
        rows = client.get(url).json()["events"]
        events = {e["at"][11:16]: e for e in rows if "at" in e}
        assert events["09:14"]["started"] == stamp("09:15:04").isoformat()
        assert events["09:14"]["status"] == "skipped"
        assert events["09:15"]["status"] == "failed" and "有效期" in events["09:15"]["result"]
        assert events["09:16"]["status"] == "success"
        # 生效记录缺失时不得把新配置反套到更早的日期。
        assert "09:12" not in events and "09:10" not in events
        assert any(r["status"] == "snapshot" for r in rows)
        assert events["09:25"]["status"] == "cutoff"
        assert "17:10" not in events
        app.dependency_overrides[get_current_user] = lambda: User(id="bob")
        assert client.get(url).status_code == 404
    with Session(database) as db:
        assert db.get(ResonanceRun, "run").version == 1


def test_审计写入故障不干扰策略():
    with patch("app.db.session.SessionLocal", side_effect=RuntimeError("不可用")):
        with signal_journal.execution({"kind": "weekly"}, "run") as result:
            result.update(status="success", result="已核验")
        assert result["status"] == "success"


def test_按生效版本回放并区分未调度和入队后超时(database, monkeypatch):
    from app.workers.celery_app import freeze_signal_calendar, signal_enqueued

    def stamp(clock):
        return datetime.fromisoformat("2026-12-18T" + clock + "+08:00")

    now = stamp("08:35:00")
    factory = sessionmaker(bind=database)
    monkeypatch.setattr("app.db.session.SessionLocal", factory)
    for module in ("app.core.time", "app.services.signal_journal"):
        monkeypatch.setattr(module + ".now_china", lambda: now)

    def switch(*minutes):
        item = SimpleNamespace(
            schedule=SimpleNamespace(hour={8}, minute=set(minutes)), options={"expires": 90}
        )
        freeze_signal_calendar(
            sender=SimpleNamespace(
                app=celery_app, scheduler=SimpleNamespace(schedule={"dividend-auction-check": item})
            )
        )

    switch(40, 45, 55)
    now = stamp("08:42:00")
    switch(41, 50)
    now = stamp("08:50:00")
    slot = {"kind": "auction", "at": now.isoformat(), "sent": now.isoformat()}
    signal_enqueued(
        "wealth_os.resonance.close",
        ([], {"identity": "run", "slot": slot}, {}),
        {"id": "test", "expires": stamp("08:51:30").isoformat()},
    )
    r = ResonanceRun(id="run", strategy="DIV-G4-C", created_at=stamp("08:00:00"), state={})
    with factory() as db:

        def events():
            return {e["at"][11:16]: e for e in signal_journal.history(db, r, now.date())["events"]}

        assert set(events()) == {"08:40", "08:50"}
        assert events()["08:50"]["status"] == "queued"
        now = stamp("09:01:00")
        items = events()
        assert set(items) == {"08:40", "08:50"}
        assert "未收到入队" in items["08:40"]["result"]
        assert "已入队" in items["08:50"]["result"]
        assert items["08:50"]["status"] == "unconfirmed"
        with signal_journal.execution(slot, "run") as result:
            result.update(status="success", result="延迟完成")
        assert events()["08:50"]["status"] == "success"
