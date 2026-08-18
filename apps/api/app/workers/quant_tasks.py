from datetime import timedelta

from billiard.exceptions import SoftTimeLimitExceeded

from app.application.jobs import (
    execute_quant_job_use_case,
    mark_quant_job_timeout_use_case,
    recover_stale_quant_jobs_use_case,
)
from app.core.config import get_settings
from app.core.time import now_china
from app.db.session import SessionLocal
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.workers.celery_app import celery_app
from app.workers.dispatcher import CeleryJobDispatcher


@celery_app.task(
    bind=True,
    name="wealth_os.quant.execute",
    autoretry_for=(),
    acks_late=True,
)  # type: ignore[untyped-decorator]
def execute_quant_job_task(_task: object, job_id: str) -> None:
    """执行 WealthQuant 原生长任务；不接受 Python 源码或旧研究任务类型。"""

    try:
        with SessionLocal() as db:
            execute_quant_job_use_case(
                db,
                job_id=job_id,
                quant_gateway=get_quant_gateway(),
            )
    except SoftTimeLimitExceeded:
        with SessionLocal() as db:
            mark_quant_job_timeout_use_case(db, job_id=job_id)
        raise


@celery_app.task(
    name="wealth_os.quant.recover_stale",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def recover_stale_quant_jobs_task() -> None:
    settings = get_settings()
    stale_before = now_china() - timedelta(seconds=settings.research_job_stale_after_seconds)
    with SessionLocal() as db:
        recover_stale_quant_jobs_use_case(
            db,
            stale_before=stale_before,
            dispatcher=CeleryJobDispatcher(),
        )
