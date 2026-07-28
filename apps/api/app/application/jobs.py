import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.jobs.types import TERMINAL_JOB_STATUSES, JobStatus, JobType
from app.models import DataJob, DataOutboxEvent, DataPipelineRun
from app.models.job import JobRun
from app.sandbox.executor import SandboxExecutionError, cancel_gateway_execution
from app.schemas.job import JobRunRead
from app.services.jobs import (
    cancel_job,
    fail_job,
    get_job_for_user,
    list_jobs_for_user,
    mark_job_dispatched,
    recover_stale_jobs,
)
from app.services.research_jobs import execute_research_job
from app.workers.dispatcher import JobDispatcher

logger = logging.getLogger(__name__)

RESEARCH_GATEWAY_JOB_TYPES = {
    JobType.PYTHON_BACKTEST.value,
    JobType.PYTHON_PARAMETER_SCAN.value,
    JobType.PYTHON_VECTORIZED_SCAN.value,
    JobType.PYTHON_STRATEGY_VALIDATION.value,
    JobType.QLIB_WORKFLOW.value,
}


class JobRunNotFoundError(LookupError):
    """异步任务不存在或不属于当前用户。"""


def query_job_runs(
    db: Session,
    *,
    user_id: str,
    job_type: JobType | None,
    job_status: JobStatus | None,
    limit: int,
    offset: int,
) -> list[JobRunRead]:
    jobs = list_jobs_for_user(
        db,
        owner_user_id=user_id,
        job_type=job_type.value if job_type is not None else None,
        status=job_status.value if job_status is not None else None,
        limit=limit,
        offset=offset,
    )
    return [JobRunRead.model_validate(job) for job in jobs]


def query_job_run(db: Session, *, user_id: str, job_id: str) -> JobRunRead:
    job = get_job_for_user(db, job_id, user_id)
    if job is None:
        raise JobRunNotFoundError(job_id)
    return JobRunRead.model_validate(job)


def cancel_job_run_use_case(
    db: Session,
    *,
    user_id: str,
    job_id: str,
    dispatcher: JobDispatcher,
) -> JobRunRead:
    job = get_job_for_user(db, job_id, user_id)
    if job is None:
        raise JobRunNotFoundError(job_id)

    should_revoke = JobStatus(job.status) not in TERMINAL_JOB_STATUSES
    celery_task_id = job.celery_task_id
    cancel_job(db, job)
    if job.job_type == JobType.DATA_SYNC.value and job.domain_run_id is not None:
        pipeline_run = db.get(DataPipelineRun, job.domain_run_id)
        data_job = db.scalar(
            select(DataJob).where(DataJob.pipeline_run_id == job.domain_run_id)
        )
        if data_job is None:
            data_job = db.get(DataJob, job.domain_run_id)
        if data_job is not None and data_job.status in {"pending", "queued", "running"}:
            data_job.status = "cancelled"
            data_job.finished_at = job.finished_at
        if pipeline_run is not None and pipeline_run.status in {"queued", "running"}:
            pipeline_run.status = JobStatus.CANCELLED.value
            pipeline_run.finished_at = job.finished_at
            outbox_event = db.scalar(
                select(DataOutboxEvent).where(
                    DataOutboxEvent.aggregate_id == pipeline_run.id,
                    DataOutboxEvent.event_type == "data.pipeline.requested",
                    DataOutboxEvent.status == "pending",
                )
            )
            if outbox_event is not None:
                outbox_event.status = "cancelled"
    db.commit()
    db.refresh(job)

    settings = get_settings()
    if (
        should_revoke
        and settings.research_sandbox_backend == "gateway"
        and settings.research_sandbox_gateway_url
        and settings.research_sandbox_gateway_token
        and job.job_type in RESEARCH_GATEWAY_JOB_TYPES
    ):
        try:
            cancel_gateway_execution(
                execution_id=job.id,
                gateway_url=settings.research_sandbox_gateway_url,
                gateway_token=settings.research_sandbox_gateway_token,
            )
        except SandboxExecutionError:
            logger.warning(
                "任务已标记取消，但强隔离容器终止命令发送失败。",
                extra={"job_id": job.id},
                exc_info=True,
            )
    if should_revoke and celery_task_id:
        try:
            dispatcher.cancel(celery_task_id)
        except Exception:
            logger.warning(
                "任务已标记取消，但队列撤销命令发送失败。",
                extra={"job_id": job.id, "celery_task_id": celery_task_id},
                exc_info=True,
            )
    return JobRunRead.model_validate(job)


def execute_research_job_use_case(db: Session, *, job_id: str) -> None:
    execute_research_job(db, job_id)


def mark_research_job_timeout_use_case(db: Session, *, job_id: str) -> None:
    job = db.get(JobRun, job_id)
    if job is None:
        return
    fail_job(
        db,
        job,
        error_code="research_timeout",
        error_message="研究任务超过允许的执行时间，已终止。",
        status=JobStatus.TIMED_OUT,
    )
    db.commit()


def recover_stale_research_jobs_use_case(
    db: Session,
    *,
    stale_before: datetime,
    dispatcher: JobDispatcher,
) -> None:
    recover_stale_jobs(db, stale_before=stale_before)
    db.commit()
    jobs = db.scalars(
        select(JobRun)
        .where(
            JobRun.status == JobStatus.QUEUED.value,
            JobRun.celery_task_id.is_(None),
            JobRun.job_type.in_(sorted(RESEARCH_GATEWAY_JOB_TYPES)),
        )
        .order_by(JobRun.queued_at)
        .limit(100)
    )
    for job in jobs:
        task_id = dispatcher.dispatch(job.id, JobType(job.job_type))
        mark_job_dispatched(db, job, task_id)
    db.commit()
