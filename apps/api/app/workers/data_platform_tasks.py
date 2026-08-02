"""新数据平台的 Celery Scheduler 与执行恢复任务。"""

from __future__ import annotations

import logging

from app.observability import data_platform_metrics, log_data_event
from app.workers.data.composition import (
    automation_evaluator,
    outbox_publisher,
    source_health_service,
    task_dispatcher,
    task_execution_coordinator,
)
from app.workers.data_celery_app import data_celery_app

logger = logging.getLogger(__name__)


@data_celery_app.task(
    name="wealth_quant.data_platform.execute_tasks",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def execute_data_platform_tasks(
    *,
    limit: int = 100,
    trigger_run_id: str | None = None,
) -> int:
    del trigger_run_id
    executed = task_dispatcher().drain(limit=limit)
    log_data_event(
        logger,
        "data_tasks_drained",
        component="data-worker",
        count=executed,
    )
    return executed


@data_celery_app.task(
    name="wealth_quant.data_platform.publish_outbox",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def publish_data_platform_outbox() -> int:
    result = outbox_publisher().publish_available(limit=100)
    if result.retried or result.dead_lettered:
        data_platform_metrics.projection_drift.labels("outbox").inc(
            result.retried + result.dead_lettered
        )
    log_data_event(
        logger,
        "data_outbox_published",
        component="data-worker",
        count=result.published,
        result=(
            "dead_lettered"
            if result.dead_lettered
            else ("retried" if result.retried else "published")
        ),
    )
    return result.published


@data_celery_app.task(
    name="wealth_quant.data_platform.evaluate_automations",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def evaluate_data_platform_automations() -> int:
    results = automation_evaluator().evaluate_due(limit=100)
    created = sum(len(item.runs) for item in results)
    log_data_event(
        logger,
        "data_automations_evaluated",
        component="data-worker",
        count=created,
    )
    return created


@data_celery_app.task(
    name="wealth_quant.data_platform.check_source_health",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def check_data_platform_source_health() -> int:
    checked = source_health_service().probe_due(limit=100)
    log_data_event(
        logger,
        "data_source_health_checked",
        component="data-worker",
        count=checked,
    )
    return checked


@data_celery_app.task(
    name="wealth_quant.data_platform.release_retries",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def release_data_platform_retries() -> int:
    released = task_execution_coordinator().release_due_retries(limit=100)
    log_data_event(
        logger,
        "data_task_retries_released",
        component="data-worker",
        count=released,
    )
    return released


@data_celery_app.task(
    name="wealth_quant.data_platform.reclaim_expired_attempts",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def reclaim_data_platform_expired_attempts() -> int:
    result = task_execution_coordinator().reclaim_expired(limit=100)
    log_data_event(
        logger,
        "data_attempt_leases_reclaimed",
        component="data-worker",
        count=result.retried + result.failed,
        result="failed" if result.failed else "retried",
    )
    return result.retried + result.failed
