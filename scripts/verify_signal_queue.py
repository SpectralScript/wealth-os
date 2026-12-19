"""在独立进程中阻塞研究队列，用内存消息和模拟账户验证实盘调度。"""

import os
from contextlib import nullcontext
from datetime import datetime
from threading import Event
from time import monotonic
from unittest.mock import patch

from celery.beat import BeatLazyFunc
from celery.contrib.testing.worker import start_worker


def main():
    os.environ.update(
        APP_ENV="test", REDIS_URL="memory://", CELERY_RESEARCH_QUEUE="isolated"
    )
    from app.services.strategy_runtime import tracking as resonance
    from app.workers import market_monitor_tasks as tasks
    from app.workers.celery_app import SIGNAL_QUEUE, celery_app

    if celery_app.conf.broker_url != "memory://":
        raise RuntimeError("必须使用隔离消息队列")
    celery_app.conf.broker_transport_options = {"polling_interval": 0.05}
    occupied, release, finished = Event(), Event(), Event()
    seen = []

    @celery_app.task(name="probe.research")
    def busy():
        occupied.set()
        release.wait(20)

    def record(identity, *, scheduled_auction=False, recovery_version=None):
        if scheduled_auction != (identity == "红利"):
            raise RuntimeError("核验任务类型错误")
        if not tasks.update_resonance.request.expires:
            raise RuntimeError("单账户任务缺少排队截止时间")
        if recovery_version != (7 if identity == "补漏" else None):
            raise RuntimeError("补漏项目版本未传递")
        seen.append(identity)
        if len(seen) == 4:
            finished.set()

    def ids(dividend_only, ddr_only):
        return ["红利" if dividend_only else "盘后"]

    options = dict(perform_ping_check=False, shutdown_timeout=10)
    with (
        patch.object(tasks, "_live_ids", ids),
        patch.object(tasks, "execution", lambda *args, **kwargs: nullcontext({})),
        patch.object(tasks, "record"),
        patch.object(tasks, "now_china", return_value=datetime(2026, 12, 18, 17, 23)),
        patch("app.db.session.SessionLocal"),
        patch("app.services.signal_recovery.pending_runs", return_value=[("补漏", 7)]),
        patch.object(resonance, "advance", record),
        start_worker(
            celery_app, queues=["isolated"], hostname="research@test", **options
        ),
        start_worker(
            celery_app, queues=[SIGNAL_QUEUE], hostname="signals@test", **options
        ),
    ):
        try:
            busy.delay()
            if not occupied.wait(5):
                raise RuntimeError("研究任务未启动")
            start = monotonic()
            for name in (
                "dividend-auction-check",
                "dividend-auction-check-9",
                "update-resonance",
                "recover-resonance",
            ):
                spec = celery_app.conf.beat_schedule[name]
                # 直接送入内存队列时，需像 Celery Beat 一样先求出本次计划时点。
                kwargs = {
                    key: value() if isinstance(value, BeatLazyFunc) else value
                    for key, value in spec.get("kwargs", {}).items()
                }
                celery_app.send_task(spec["task"], kwargs=kwargs, **spec["options"])
            if not finished.wait(10) or sorted(seen) != sorted(
                ["红利", "红利", "盘后", "补漏"]
            ):
                raise RuntimeError(f"研究队列阻塞时实盘未独立完成，收到 {seen}")
            print(
                f"研究进程仍在等待，两轮红利盘前检查、盘后调度和漏刷恢复已完成，用时 {monotonic() - start:.3f} 秒。"
            )
        finally:
            release.set()


if __name__ == "__main__":
    main()
