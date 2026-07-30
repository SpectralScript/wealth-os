"""带低基数指标和安全结构化日志的 Task dispatcher。"""

from __future__ import annotations

import logging
from datetime import datetime

from app.application.data import (
    DataPlatformUnitOfWorkFactory,
    DataTaskDispatcher,
    TaskDispatchResult,
)
from app.domain.data import (
    DataTaskKind,
    RunPartitionStatus,
    RunStatus,
)
from app.observability import data_platform_metrics, log_data_event

logger = logging.getLogger(__name__)
_TERMINAL_RUNS = {
    RunStatus.SUCCEEDED,
    RunStatus.FAILED,
    RunStatus.CANCELLED,
    RunStatus.QUALITY_BLOCKED,
}
_TERMINAL_PARTITIONS = {
    RunPartitionStatus.SUCCEEDED,
    RunPartitionStatus.FAILED,
    RunPartitionStatus.CANCELLED,
    RunPartitionStatus.SKIPPED,
    RunPartitionStatus.QUALITY_BLOCKED,
}


class ObservedDataTaskDispatcher(DataTaskDispatcher):
    def __init__(
        self,
        *args: object,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        **kwargs: object,
    ) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self._observed_factory = unit_of_work_factory

    def run_once(self) -> TaskDispatchResult:
        dispatched = super().run_once()
        if dispatched.result is None:
            return dispatched
        result = dispatched.result
        task = result.task
        run = result.run
        partition_hash: str | None = None
        asset_label = "unknown"
        partition_status: RunPartitionStatus | None = None
        with self._observed_factory() as unit_of_work:
            asset = unit_of_work.data_assets.get(run.data_asset_id)
            if asset is not None:
                asset_label = asset.asset_key.value
            if task.run_partition_id is not None:
                partition = unit_of_work.run_partitions.get(task.run_partition_id)
                if partition is not None:
                    partition_hash = str(partition.partition_key_hash)
                    partition_status = partition.status
        log_data_event(
            logger,
            "data_task_finished",
            component="data-worker",
            asset=asset_label,
            attempt_number=result.attempt.attempt_number,
            error_code=(
                None if task.error_code is None else task.error_code.value
            ),
            partition_key_hash=partition_hash,
            status=task.status.value,
            task_kind=task.task_kind.value,
        )
        if (
            partition_status in _TERMINAL_PARTITIONS
            and task.task_kind
            in {
                DataTaskKind.COMMIT_RAW,
                DataTaskKind.COMMIT_CANONICAL,
            }
        ):
            data_platform_metrics.partition_count.labels(
                partition_status.value
            ).inc()
        if run.status in _TERMINAL_RUNS and run.finished_at is not None:
            data_platform_metrics.run_duration.labels(
                asset_label,
                run.selection_mode.value,
                run.status.value,
            ).observe(max((run.finished_at - run.created_at).total_seconds(), 0))
        if task.task_kind is DataTaskKind.PLAN_PARTITIONS:
            scheduled = run.trigger_context.get("scheduled_for")
            if isinstance(scheduled, str):
                try:
                    scheduled_at = datetime.fromisoformat(
                        scheduled.replace("Z", "+00:00")
                    )
                except ValueError:
                    scheduled_at = None
                if scheduled_at is not None:
                    data_platform_metrics.plan_fire_delay.observe(
                        max(
                            (
                                result.attempt.created_at - scheduled_at
                            ).total_seconds(),
                            0,
                        )
                    )
        if task.error_code is not None:
            projection = {
                "worker_lease_expired": "worker_lease",
                "canonical_commit_failed": "object_hash",
                "release_conflict": "release_head",
            }.get(task.error_code.value)
            if (
                projection is None
                and task.task_kind is DataTaskKind.ADVANCE_WATERMARK
            ):
                projection = "watermark"
            if projection is not None:
                data_platform_metrics.projection_drift.labels(projection).inc()
        return dispatched


__all__ = ("ObservedDataTaskDispatcher",)
