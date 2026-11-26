from typing import Protocol

from app.jobs.types import NATIVE_QUANT_JOB_TYPES, JobType
from app.workers.celery_app import celery_app


class JobDispatcher(Protocol):
    def dispatch(self, job_id: str, job_type: JobType) -> str: ...

    def cancel(self, celery_task_id: str) -> None: ...


class CeleryJobDispatcher:
    def dispatch_program_run(self, run_id: str, queue: str) -> None:
        celery_app.send_task(
            "wealth_os.program_run.execute", args=[run_id], queue=queue, task_id=run_id
        )

    def dispatch(self, job_id: str, job_type: JobType) -> str:
        if job_type not in NATIVE_QUANT_JOB_TYPES:
            raise ValueError(f"暂不支持任务类型：{job_type.value}")
        from app.application.jobs import QUANT_JOB_CAPABILITIES
        from app.application.quant_authority import require_quant_authority
        from app.core.config import get_settings
        from app.infrastructure.wealth_quant.dependencies import get_quant_gateway

        require_quant_authority(
            get_settings(), get_quant_gateway(), QUANT_JOB_CAPABILITIES[job_type]
        )
        result = celery_app.send_task(
            "wealth_os.quant.execute",
            args=[job_id],
        )
        return str(result.id)

    def cancel(self, celery_task_id: str) -> None:
        celery_app.control.revoke(celery_task_id, terminate=True, signal="SIGTERM")


def get_job_dispatcher() -> JobDispatcher:
    return CeleryJobDispatcher()
