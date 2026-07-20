from typing import Protocol

from app.jobs.types import JobType
from app.workers.celery_app import celery_app


class JobDispatcher(Protocol):
    def dispatch(self, job_id: str, job_type: JobType) -> str: ...

    def cancel(self, celery_task_id: str) -> None: ...


class CeleryJobDispatcher:
    def dispatch(self, job_id: str, job_type: JobType) -> str:
        if job_type not in {
            JobType.PYTHON_BACKTEST,
            JobType.PYTHON_PARAMETER_SCAN,
            JobType.PYTHON_VECTORIZED_SCAN,
            JobType.PYTHON_STRATEGY_VALIDATION,
            JobType.QLIB_WORKFLOW,
        }:
            raise ValueError(f"暂不支持任务类型：{job_type.value}")
        result = celery_app.send_task(
            "wealth_quant.research.execute",
            args=[job_id],
        )
        return str(result.id)

    def cancel(self, celery_task_id: str) -> None:
        celery_app.control.revoke(celery_task_id, terminate=True, signal="SIGTERM")


def get_job_dispatcher() -> JobDispatcher:
    return CeleryJobDispatcher()
