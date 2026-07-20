from datetime import timedelta

from billiard.exceptions import SoftTimeLimitExceeded
from sqlalchemy import select

from app.core.config import get_settings
from app.core.time import now_china
from app.db.session import SessionLocal
from app.jobs.types import JobStatus, JobType
from app.models.job import JobRun
from app.services.jobs import fail_job, mark_job_dispatched, recover_stale_jobs
from app.services.research_jobs import execute_research_job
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
            execute_research_job(db, job_id)
    except SoftTimeLimitExceeded:
        with SessionLocal() as db:
            job = db.get(JobRun, job_id)
            if job is not None:
                fail_job(
                    db,
                    job,
                    error_code="research_timeout",
                    error_message="研究任务超过允许的执行时间，已终止。",
                    status=JobStatus.TIMED_OUT,
                )
                db.commit()
        raise


@celery_app.task(
    name="wealth_quant.research.recover_stale",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def recover_stale_research_jobs_task() -> None:
    settings = get_settings()
    stale_before = now_china() - timedelta(seconds=settings.research_job_stale_after_seconds)
    with SessionLocal() as db:
        recover_stale_jobs(db, stale_before=stale_before)
        db.commit()

    dispatcher = CeleryJobDispatcher()
    with SessionLocal() as db:
        undispatched = list(
            db.scalars(
                select(JobRun)
                .where(
                    JobRun.status == JobStatus.QUEUED.value,
                    JobRun.celery_task_id.is_(None),
                    JobRun.job_type.in_(
                        [
                            JobType.PYTHON_BACKTEST.value,
                            JobType.PYTHON_PARAMETER_SCAN.value,
                            JobType.PYTHON_VECTORIZED_SCAN.value,
                            JobType.PYTHON_STRATEGY_VALIDATION.value,
                            JobType.QLIB_WORKFLOW.value,
                        ]
                    ),
                )
                .order_by(JobRun.queued_at)
                .limit(100)
            )
        )
        for job in undispatched:
            task_id = dispatcher.dispatch(job.id, JobType(job.job_type))
            mark_job_dispatched(db, job, task_id)
        db.commit()
