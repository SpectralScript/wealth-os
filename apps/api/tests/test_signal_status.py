from unittest.mock import patch

import pytest
from redis.exceptions import RedisError

from app.core.time import now_china
from app.services import signal_status as service
from app.services.strategy_runtime.production import PENDING_REPORT_ERROR


@pytest.mark.parametrize(
    "error",
    [
        "等待最新周度五基准目标，暂停出单",
        "等待最新周度五基准因子，暂停出单",
        "红利周目标已更新，等待重新计算",
        "账本已变动，等待按最新账户重算",
        "行情、财报或交易日历暂不可用，请检查数据授权后重试",
        "行情暂不可用",
    ],
)
def test_automatic_recovery(error: str) -> None:
    view = dict(active=True, error=error)
    waiting = service.signal_status(view, None)
    assert waiting and waiting["kind"] == "waiting" and "action" not in waiting
    started = now_china().isoformat()
    running = service.signal_status(view, started)
    assert running and running["kind"] == "calculating" and running["started_at"] == started
    assert not service.signal_status(dict(view, paused=True), started)
    assert not service.signal_status(dict(view, active=False), started)


def test_review_requires_unresolved_action() -> None:
    view = dict(active=True, error=PENDING_REPORT_ERROR, actual=dict(pending_id="batch"))
    review = service.signal_status(view, now_china().isoformat())
    assert review and review["kind"] == "review" and review["action"] == "ledger"
    resolved = service.signal_status(dict(view, actual=dict(pending_report=False)), None)
    assert resolved and resolved["kind"] == "waiting"
    source = service.signal_status(
        dict(active=True, error="行情来源未启用，等待最新周度选股及防御数据"), None
    )
    assert source and source["action"] == "source"


def test_pending_check_preserves_verified_orders() -> None:
    view = dict(active=True, days=[dict(warning_pending=True)], signals=[dict(side="卖出")])
    status = service.signal_status(view, None)
    assert status and status["partial"] and "风险警示" in status["reason"]
    assert not service.signal_status(dict(view, expired=True), None)


def test_progress_scoped_to_task_and_version() -> None:
    with patch.object(service, "_progress") as client:
        cache = client.return_value
        pipe = cache.pipeline.return_value.__enter__.return_value
        with pytest.raises(RuntimeError), service.calculating("run", 3):
            key, entry = pipe.zadd.call_args.args
            pipe.expire.assert_called_once_with(key, 180)
            cache.zrevrange.return_value = list(entry.items())
            assert service.started_at("run", 3)
            cache.zrevrange.assert_called_with(key, 0, 0, withscores=True)
            assert service._key("run", 4) != key
            raise RuntimeError("任务中断")
        cache.zrem.assert_called_once_with(key, next(iter(entry)))
        cache.zrevrange.return_value = [(b"old", now_china().timestamp() - 181)]
        assert service.started_at("run", 3) is None
        client.side_effect = RedisError()
        with service.calculating("run", 3):
            assert service.started_at("run", 3) is None
