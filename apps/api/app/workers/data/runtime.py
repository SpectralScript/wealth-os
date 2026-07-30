"""数据 Worker 的薄控制面适配器，只委托 application command。"""

from __future__ import annotations

from datetime import datetime

from app.application.data import (
    ClaimTaskRequest,
    FinishTaskAttemptRequest,
    TaskAttemptResult,
    TaskClaim,
    TaskExecutionCoordinator,
)


class DataTaskWorkerRuntime:
    """不持有 Session/Repository；执行器只使用返回的冻结 Task/Attempt 上下文。"""

    def __init__(self, coordinator: TaskExecutionCoordinator) -> None:
        if not isinstance(coordinator, TaskExecutionCoordinator):
            raise TypeError("coordinator 必须是 TaskExecutionCoordinator。")
        self._coordinator = coordinator

    def claim(
        self,
        request: ClaimTaskRequest,
        *,
        observed_at: datetime | None = None,
    ) -> TaskClaim | None:
        return self._coordinator.claim_ready_task(
            request,
            observed_at=observed_at,
        )

    def start(
        self,
        attempt_id: str,
        lease_token: str,
        *,
        observed_at: datetime | None = None,
    ) -> TaskAttemptResult:
        return self._coordinator.start_attempt(
            attempt_id,
            lease_token,
            observed_at=observed_at,
        )

    def heartbeat(
        self,
        attempt_id: str,
        lease_token: str,
        *,
        lease_seconds: int = 300,
        observed_at: datetime | None = None,
    ) -> TaskAttemptResult:
        return self._coordinator.heartbeat_attempt(
            attempt_id,
            lease_token,
            lease_seconds=lease_seconds,
            observed_at=observed_at,
        )

    def finish(
        self,
        request: FinishTaskAttemptRequest,
        *,
        observed_at: datetime | None = None,
    ) -> TaskAttemptResult:
        return self._coordinator.finish_attempt(
            request,
            observed_at=observed_at,
        )
