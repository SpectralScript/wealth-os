"""数据平台 transactional outbox 到 Celery 的投递适配器。"""

from __future__ import annotations

from typing import Protocol

from app.application.data import OutboxDeliveryError
from app.domain.data import DataOutboxEvent, OutboxEventType


class CeleryTaskSender(Protocol):
    def send_task(
        self,
        name: str,
        *,
        kwargs: dict[str, object],
        queue: str,
    ) -> object: ...


class CeleryDataRunQueuedDelivery:
    """把 `data_run.queued` 事件转换为幂等的队列扫描信号。"""

    def __init__(
        self,
        sender: CeleryTaskSender,
        *,
        queue_name: str,
        drain_limit: int = 100,
    ) -> None:
        if not isinstance(queue_name, str) or not queue_name.strip():
            raise ValueError("queue_name 不能为空。")
        if isinstance(drain_limit, bool) or not 1 <= drain_limit <= 1000:
            raise ValueError("drain_limit 必须在 1 到 1000 之间。")
        self._sender = sender
        self._queue_name = queue_name
        self._drain_limit = drain_limit

    def deliver(self, event: DataOutboxEvent) -> None:
        if event.event_type is not OutboxEventType.DATA_RUN_QUEUED:
            raise OutboxDeliveryError(
                f"不支持的 outbox event_type：{event.event_type.value}。"
            )
        run_id = event.payload.get("run_id")
        if run_id != event.aggregate_id:
            raise OutboxDeliveryError("outbox payload 的 run_id 与 aggregate_id 不一致。")
        self._sender.send_task(
            "wealth_quant.data_platform.execute_tasks",
            kwargs={
                "limit": self._drain_limit,
                "trigger_run_id": event.aggregate_id,
            },
            queue=self._queue_name,
        )


__all__ = ("CeleryDataRunQueuedDelivery", "CeleryTaskSender")
