from datetime import timedelta

from billiard.exceptions import SoftTimeLimitExceeded

from app.application.jobs import (
    execute_research_job_use_case,
    mark_research_job_timeout_use_case,
    recover_stale_research_jobs_use_case,
)
from app.core.config import get_settings
from app.core.time import now_china
from app.db.session import SessionLocal
from app.workers.celery_app import celery_app
from app.workers.dispatcher import CeleryJobDispatcher


@celery_app.task(
    bind=True,
    name="wealth_quant.research.execute",
    autoretry_for=(),
    acks_late=True,
)  # type: ignore[untyped-decorator]
def execute_research_job_task(_task: object, job_id: str) -> None:
    try:
        with SessionLocal() as db:
            execute_research_job_use_case(db, job_id=job_id)
    except SoftTimeLimitExceeded:
        with SessionLocal() as db:
            mark_research_job_timeout_use_case(db, job_id=job_id)
        raise


@celery_app.task(
    name="wealth_quant.research.recover_stale",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def recover_stale_research_jobs_task() -> None:
    settings = get_settings()
    stale_before = now_china() - timedelta(seconds=settings.research_job_stale_after_seconds)
    with SessionLocal() as db:
        recover_stale_research_jobs_use_case(
            db,
            stale_before=stale_before,
            dispatcher=CeleryJobDispatcher(),
        )
