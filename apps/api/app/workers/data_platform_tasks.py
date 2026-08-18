"""WealthOS 来源控制面的健康检查任务。

M6.12 后 L1—L4 构建、发布、重试与恢复只能由 Quant Worker 调用 WealthQuant；
Data Worker 仅维护外部来源配置对应的健康投影。
"""

from __future__ import annotations

import logging

from app.observability import log_data_event
from app.workers.data.composition import source_health_service
from app.workers.data_celery_app import data_celery_app

logger = logging.getLogger(__name__)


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
